"""Treino e comparação de baselines e candidatos (F5, F6), sem dependência do MLflow.

Fluxo de `treinar_e_avaliar`:
1. validação cruzada agrupada por estudante no treino para todos os modelos;
2. candidato = maior PR-AUC média na validação (o teste não participa da escolha);
3. threshold pelo menor custo esperado nas previsões fora da amostra do treino;
4. ajuste no treino inteiro e uma única avaliação no teste fora do tempo;
5. métricas no formato do quality gate e decisão de promoção.
O registro no MLflow fica em `tracking.py`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline

from passos_magicos import evaluate as ev
from passos_magicos.features import (
    SEMENTE,
    ConfigFeatures,
    construir_preprocessador,
    folds_agrupados,
    separar_treino_teste,
)
from passos_magicos.gate import decidir_promocao


class RegraPersistencia(ClassifierMixin, BaseEstimator):
    """B1a: quem está em Quartzo (pedra_ord = 0) em t é sinalizado para t+1."""

    def fit(self, X, y=None):
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        s = (pd.DataFrame(X)["pedra_ord"].to_numpy() == 0).astype(float)
        return np.c_[1 - s, s]

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


class RegraMenorInde(ClassifierMixin, BaseEstimator):
    """B1b: prioriza menor INDE em t (score = (10 - INDE) / 10)."""

    def fit(self, X, y=None):
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        inde = pd.DataFrame(X)["inde"].to_numpy(dtype=float)
        s = np.clip((10.0 - inde) / 10.0, 0.0, 1.0)
        return np.c_[1 - s, s]

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def modelos_base(cfg: ConfigFeatures) -> dict[str, BaseEstimator]:
    return {
        "B0_prevalencia": DummyClassifier(strategy="prior"),
        "B1a_persistencia": RegraPersistencia(),
        "B1b_menor_inde": RegraMenorInde(),
        "B2_logistica": Pipeline([
            ("prep", construir_preprocessador(cfg, "linear")),
            # regularização L2 padrão (C = 1,0); sem passar C para funcionar em versões
            # antigas e novas do scikit-learn (1.10 renomeia o parâmetro)
            ("modelo", LogisticRegression(max_iter=2000)),
        ]),
    }


def grade_candidatos(cfg: ConfigFeatures) -> dict[str, BaseEstimator]:
    """Grade pequena de propósito: com 123 positivos, tuning grande sobreajusta a validação."""
    candidatos: dict[str, BaseEstimator] = {}
    for folhas in (5, 20):
        for profundidade in (None, 6):
            nome = f"C1_rf_folha{folhas}_prof{profundidade or 'livre'}"
            candidatos[nome] = Pipeline([
                ("prep", construir_preprocessador(cfg, "arvore")),
                ("modelo", RandomForestClassifier(
                    n_estimators=500, min_samples_leaf=folhas, max_depth=profundidade,
                    max_features="sqrt", n_jobs=-1, random_state=SEMENTE,
                )),
            ])
    for taxa in (0.03, 0.1):
        for nos in (7, 15):
            nome = f"C2_hgb_taxa{taxa}_nos{nos}"
            candidatos[nome] = Pipeline([
                ("prep", construir_preprocessador(cfg, "arvore")),
                ("modelo", HistGradientBoostingClassifier(
                    learning_rate=taxa, max_iter=300 if taxa < 0.1 else 120,
                    max_leaf_nodes=nos, min_samples_leaf=20, l2_regularization=1.0,
                    early_stopping=False, random_state=SEMENTE,
                )),
            ])
    return candidatos


@dataclass
class ResultadoCV:
    nome: str
    oof: np.ndarray
    pr_auc_folds: list[float]
    params: dict = field(default_factory=dict)

    @property
    def pr_auc_media(self) -> float:
        return float(np.mean(self.pr_auc_folds))

    @property
    def pr_auc_desvio(self) -> float:
        return float(np.std(self.pr_auc_folds, ddof=1)) if len(self.pr_auc_folds) > 1 else 0.0


def validar_cruzado(nome: str, modelo: BaseEstimator, treino: pd.DataFrame,
                    cfg: ConfigFeatures, folds) -> ResultadoCV:
    X, y = treino[cfg.colunas], treino[cfg.alvo].to_numpy()
    oof = np.full(len(treino), np.nan)
    por_fold = []
    for idx_tr, idx_va in folds:
        m = clone(modelo).fit(X.iloc[idx_tr], y[idx_tr])
        oof[idx_va] = m.predict_proba(X.iloc[idx_va])[:, 1]
        por_fold.append(float(average_precision_score(y[idx_va], oof[idx_va])))
    estimador = modelo.steps[-1][1] if isinstance(modelo, Pipeline) else modelo
    return ResultadoCV(nome=nome, oof=oof, pr_auc_folds=por_fold,
                       params={k: str(v) for k, v in estimador.get_params(deep=False).items()})


def estabilidade_repeticoes(modelo: BaseEstimator, treino: pd.DataFrame, cfg: ConfigFeatures,
                            sementes: list[int]) -> dict:
    """Critério A6 (gate v2): quanto a PR-AUC média da validação cruzada muda com o sorteio
    dos folds. Cada repetição re-treina o modelo em folds agrupados com outra semente."""
    medias = []
    for semente in sementes:
        r = validar_cruzado("repeticao", modelo, treino, cfg,
                            folds_agrupados(treino, cfg, semente=semente))
        medias.append(r.pr_auc_media)
    return {"sementes": list(sementes), "pr_auc_media_por_repeticao": medias,
            "desvio": float(np.std(medias, ddof=1))}


def avaliar_no_teste(modelo_ajustado, teste: pd.DataFrame, cfg: ConfigFeatures,
                     threshold: float) -> dict:
    y = teste[cfg.alvo].to_numpy()
    p = modelo_ajustado.predict_proba(teste[cfg.colunas])[:, 1]
    segmentos = {
        "auditoria_genero": teste["auditoria_genero"],
        "escola_publica": teste["escola_publica"].map({1.0: "publica", 0.0: "nao_publica"}),
        "faixa_fase": ev.faixa_fase(teste["fase_equiv"]),
    }
    por_segmento = ev.recall_por_segmento(y, p, threshold, segmentos)
    return {
        "probabilidades": p,
        "ordenacao": ev.metricas_ordenacao(y, p),
        "threshold": ev.metricas_no_threshold(y, p, threshold),
        "recall_em_k": ev.recall_em_k(y, p),
        "segmentos": por_segmento,
        "menor_recall_segmento": ev.menor_recall_segmentos(por_segmento),
        "calibracao": ev.calibracao_por_faixa(y, p),
    }


def treinar_e_avaliar(base: pd.DataFrame, cfg: ConfigFeatures, gate: dict,
                      contrato_aprovado: bool = True, candidatos: dict | None = None,
                      verificar_contrato=None) -> dict:
    """Executa o protocolo completo e devolve tudo que o registro e o gate precisam.

    `verificar_contrato(modelo_ajustado, threshold, treino) -> bool`, se informado,
    substitui `contrato_aprovado` e é chamado para o candidato e para o B2.
    """
    treino, teste = separar_treino_teste(base, cfg)
    folds = folds_agrupados(treino, cfg)
    y_treino = treino[cfg.alvo].to_numpy()
    custo = gate["politica_threshold"]["custo_fn_sobre_fp"]
    boot = gate["bootstrap"]

    bases = modelos_base(cfg)
    cands = candidatos if candidatos is not None else grade_candidatos(cfg)
    cv = {n: validar_cruzado(n, m, treino, cfg, folds) for n, m in {**bases, **cands}.items()}
    nome_candidato = max(cands, key=lambda n: cv[n].pr_auc_media)

    avaliados = {}
    for nome in [*bases, nome_candidato]:
        modelo = {**bases, **cands}[nome]
        limiar = ev.threshold_por_custo(y_treino, cv[nome].oof, custo)
        sensibilidade = {
            str(c): ev.threshold_por_custo(y_treino, cv[nome].oof, c)
            for c in gate["politica_threshold"]["sensibilidade"]
        }
        ajustado = clone(modelo).fit(treino[cfg.colunas], y_treino)
        teste_m = avaliar_no_teste(ajustado, teste, cfg, limiar["threshold"])
        teste_m["ic_pr_auc"] = ev.bootstrap_ic(
            teste[cfg.alvo], teste_m["probabilidades"], n=boot["reamostragens"],
            confianca=boot["confianca"], semente=boot["semente"],
        )
        avaliados[nome] = {"modelo": ajustado, "cv": cv[nome], "threshold": limiar,
                           "sensibilidade_threshold": sensibilidade, "teste": teste_m}

    referencias = ["B1b_menor_inde", "B2_logistica"]
    melhor_ref = max(referencias, key=lambda n: avaliados[n]["teste"]["ordenacao"]["pr_auc"])
    ganho = ev.bootstrap_diferenca_pareada(
        teste[cfg.alvo], avaliados[nome_candidato]["teste"]["probabilidades"],
        avaliados[melhor_ref]["teste"]["probabilidades"], n=boot["reamostragens"],
        confianca=boot["confianca"], semente=boot["semente"],
    )
    sementes = gate["criterios_absolutos"]["A6"].get("sementes", [0, 1, 2, 3, 4])
    todos = {**bases, **cands}
    estabilidade = {n: estabilidade_repeticoes(todos[n], treino, cfg, sementes)
                    for n in (nome_candidato, "B2_logistica")}
    contrato = {}
    for n in (nome_candidato, "B2_logistica"):
        if verificar_contrato is None:
            contrato[n] = contrato_aprovado
        else:
            contrato[n] = bool(verificar_contrato(avaliados[n]["modelo"],
                                                  avaliados[n]["threshold"]["threshold"], treino))
    met_candidato = ev.metricas_para_gate(avaliados[nome_candidato]["teste"],
                                          estabilidade[nome_candidato]["desvio"],
                                          contrato[nome_candidato], ganho)
    met_logistico = ev.metricas_para_gate(avaliados["B2_logistica"]["teste"],
                                          estabilidade["B2_logistica"]["desvio"],
                                          contrato["B2_logistica"])
    decisao = decidir_promocao(met_candidato, met_logistico, gate)
    return {
        "treino_linhas": int(len(treino)),
        "teste_linhas": int(len(teste)),
        "cv": cv,
        "candidato": nome_candidato,
        "melhor_referencia": melhor_ref,
        "ganho_sobre_referencia": ganho,
        "estabilidade": estabilidade,
        "contrato": contrato,
        "avaliados": avaliados,
        "metricas_gate": {"candidato": met_candidato, "baseline_logistico": met_logistico},
        "decisao_gate": decisao,
    }
