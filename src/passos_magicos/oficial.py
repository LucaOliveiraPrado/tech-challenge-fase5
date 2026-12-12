"""Protocolo do run oficial (F5 a F10), sem dependência de Spark ou MLflow.

`protocolo_oficial` executa o protocolo, a ablação sem histórico, a demonstração
de reprovação e a importância global, e monta o relatório. O script
pipelines/05_treino_oficial.py só lê a tabela gold, chama esta função, registra
no MLflow e publica as versões.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from passos_magicos import evaluate as ev
from passos_magicos.features import (
    ConfigFeatures,
    construir_preprocessador,
    folds_agrupados,
    separar_treino_teste,
)
from passos_magicos.gate import avaliar_criterios
from passos_magicos.predict import verificar_contrato
from passos_magicos.tracking import montar_metadados
from passos_magicos.train import (
    avaliar_no_teste,
    estabilidade_repeticoes,
    grade_candidatos,
    modelos_base,
    treinar_e_avaliar,
    validar_cruzado,
)

HISTORICO = ["inde_ano_anterior", "pedra_ano_anterior_ord", "delta_inde", "tem_historico"]
NOME_FRACO = "D_fraco_idade_e_tempo"


def _sem_arrays(teste_m: dict) -> dict:
    return {k: v for k, v in teste_m.items() if k != "probabilidades"}


def protocolo_oficial(base: pd.DataFrame, cfg: ConfigFeatures, gate: dict, exemplo: dict,
                      candidatos: dict | None = None) -> dict:
    treino, teste = separar_treino_teste(base, cfg)
    y_tr, y_te = treino[cfg.alvo].to_numpy(), teste[cfg.alvo].to_numpy()
    custo = gate["politica_threshold"]["custo_fn_sobre_fp"]
    boot = gate["bootstrap"]
    sementes = gate["criterios_absolutos"]["A6"]["sementes"]

    contratos = []

    def checar_contrato(modelo, threshold, treino_df):
        meta = montar_metadados("verificacao", cfg.colunas, treino_df, cfg.alvo, threshold,
                                gate["versao"], cfg.versao)
        resultado = verificar_contrato(modelo, meta, exemplo)
        contratos.append(resultado)
        return resultado["aprovado"]

    res = treinar_e_avaliar(base, cfg, gate, candidatos=candidatos,
                            verificar_contrato=checar_contrato)
    candidato = res["candidato"]
    contrato_por_modelo = dict(zip((candidato, "B2_logistica"), contratos, strict=True))
    decisao = res["decisao_gate"]
    nome_champion = {"candidato": candidato,
                     "baseline_logistico": "B2_logistica"}.get(decisao["promovido"])

    # Robustez: estudantes do teste que não aparecem no treino.
    nao_vistos = ~teste["ra_t"].isin(set(treino["ra_t"])).to_numpy()
    for av in res["avaliados"].values():
        p = av["teste"]["probabilidades"]
        av["teste"]["nao_vistos"] = {
            "estudantes": int(nao_vistos.sum()), "positivos": int(y_te[nao_vistos].sum()),
            **(ev.metricas_ordenacao(y_te[nao_vistos], p[nao_vistos])
               if y_te[nao_vistos].sum() else {}),
        }

    # Ablação sem as features de histórico (D7), só na validação cruzada.
    cfg_sem_hist = dataclasses.replace(
        cfg, numericas=[c for c in cfg.numericas if c not in HISTORICO],
        binarias=[c for c in cfg.binarias if c not in HISTORICO],
    )
    grade_sem_hist = grade_candidatos(cfg_sem_hist)
    ablacao = {}
    for nome, modelo in ((candidato, grade_sem_hist.get(candidato)),
                         ("B2_logistica", modelos_base(cfg_sem_hist)["B2_logistica"])):
        if modelo is None:
            continue
        r = validar_cruzado(nome, modelo, treino, cfg_sem_hist,
                            folds_agrupados(treino, cfg_sem_hist))
        ablacao[nome] = {"cv_pr_auc_media_sem_historico": r.pr_auc_media,
                         "cv_pr_auc_media_com_historico": res["cv"][nome].pr_auc_media,
                         "diferenca": res["cv"][nome].pr_auc_media - r.pr_auc_media}

    # Demonstração do gate reprovando um candidato propositalmente fraco.
    cfg_fraco = dataclasses.replace(cfg, numericas=["idade", "anos_no_programa"], binarias=[])
    fraco = Pipeline([("prep", construir_preprocessador(cfg_fraco, "linear")),
                      ("modelo", LogisticRegression(max_iter=2000))])
    cv_fraco = validar_cruzado(NOME_FRACO, fraco, treino, cfg_fraco,
                               folds_agrupados(treino, cfg_fraco))
    limiar_fraco = ev.threshold_por_custo(y_tr, cv_fraco.oof, custo)
    fraco_ajustado = clone(fraco).fit(treino[cfg_fraco.colunas], y_tr)
    teste_fraco = avaliar_no_teste(fraco_ajustado, teste, cfg_fraco, limiar_fraco["threshold"])
    meta_fraco = montar_metadados(NOME_FRACO, cfg_fraco.colunas, treino, cfg.alvo,
                                  limiar_fraco["threshold"], gate["versao"], cfg.versao)
    ganho_fraco = ev.bootstrap_diferenca_pareada(
        y_te, teste_fraco["probabilidades"],
        res["avaliados"][res["melhor_referencia"]]["teste"]["probabilidades"],
        n=boot["reamostragens"], confianca=boot["confianca"], semente=boot["semente"])
    met_fraco = ev.metricas_para_gate(
        teste_fraco, estabilidade_repeticoes(fraco, treino, cfg_fraco, sementes)["desvio"],
        verificar_contrato(fraco_ajustado, meta_fraco, exemplo)["aprovado"], ganho_fraco)
    decisao_fraco = avaliar_criterios(met_fraco, gate, superioridade=True)

    # Importância global por permutação (no treino) do modelo promovido ou do candidato.
    nome_explicado = nome_champion or candidato
    imp = permutation_importance(res["avaliados"][nome_explicado]["modelo"], treino[cfg.colunas],
                                 y_tr, scoring="average_precision", n_repeats=10, random_state=42)
    importancia = dict(sorted(
        zip(cfg.colunas, [round(float(v), 4) for v in imp.importances_mean], strict=True),
        key=lambda kv: -kv[1]))

    relatorio = {
        "versao_gate": gate["versao"], "versao_features": cfg.versao,
        "conjuntos": {
            "treino": {"linhas": int(len(treino)), "positivos": int(y_tr.sum()),
                       "transicoes": sorted(treino["transicao"].unique().tolist())},
            "teste": {"linhas": int(len(teste)), "positivos": int(y_te.sum()),
                      "transicoes": sorted(teste["transicao"].unique().tolist())},
        },
        "cv": {n: {"pr_auc_media": r.pr_auc_media, "pr_auc_desvio_folds": r.pr_auc_desvio,
                   "pr_auc_folds": r.pr_auc_folds} for n, r in res["cv"].items()},
        "candidato": candidato,
        "melhor_referencia": res["melhor_referencia"],
        "ganho_sobre_referencia": res["ganho_sobre_referencia"],
        "teste": {n: {**_sem_arrays(av["teste"]), "threshold_escolhido": av["threshold"],
                      "sensibilidade_threshold": av["sensibilidade_threshold"]}
                  for n, av in res["avaliados"].items()},
        "estabilidade_A6": res["estabilidade"],
        "contrato_A7": contrato_por_modelo,
        "metricas_gate": res["metricas_gate"],
        "decisao_gate": decisao,
        "promovido": nome_champion,
        "ablacao_sem_historico": ablacao,
        "demonstracao_reprovacao": {
            "modelo": "regressão logística só com idade e anos no programa",
            "cv_pr_auc_media": cv_fraco.pr_auc_media,
            "teste_pr_auc": teste_fraco["ordenacao"]["pr_auc"],
            "metricas_gate": met_fraco, "decisao": decisao_fraco,
        },
        "importancia_permutacao_treino": {"modelo": nome_explicado, "queda_pr_auc": importancia},
    }
    return {
        "res": res, "relatorio": relatorio, "treino": treino, "teste": teste,
        "candidato": candidato, "nome_champion": nome_champion,
        "fraco": {"modelo": fraco_ajustado, "metadados": meta_fraco, "cv": cv_fraco,
                  "teste": teste_fraco, "decisao": decisao_fraco},
        "importancia": importancia, "nome_explicado": nome_explicado,
    }


def gerar_graficos(saida: dict) -> dict:
    """Figuras matplotlib (nome do arquivo -> figura) para registrar no MLflow."""
    from passos_magicos import graficos

    res, cfg_alvo = saida["res"], saida["teste"]
    y_te = cfg_alvo[[c for c in cfg_alvo.columns if c.startswith("alvo_")][0]].to_numpy()
    candidato, champion = saida["candidato"], saida["nome_champion"]
    probs = {n: res["avaliados"][n]["teste"]["probabilidades"]
             for n in ("B1b_menor_inde", "B2_logistica", candidato)}
    figuras = {
        "graficos/curvas_pr.png": graficos.curvas_pr(y_te, probs, float(y_te.mean())),
        "graficos/calibracao.png": graficos.calibracao(
            y_te, {n: probs[n] for n in ("B2_logistica", candidato)}),
        "graficos/comparacao_modelos.png": graficos.comparacao_cv(
            {n: (r.pr_auc_media, r.pr_auc_desvio) for n, r in res["cv"].items()},
            {n: av["teste"]["ordenacao"]["pr_auc"] for n, av in res["avaliados"].items()}),
        "graficos/importancia.png": graficos.importancia(
            list(saida["importancia"]), np.array(list(saida["importancia"].values())),
            np.zeros(len(saida["importancia"])),
            f"Importância por permutação (treino): {saida['nome_explicado']}"),
    }
    for n in {candidato, champion} - {None}:
        figuras[f"graficos/matriz_confusao_{n}.png"] = graficos.matriz_confusao(
            res["avaliados"][n]["teste"]["threshold"], f"{n}: teste no threshold")
    return figuras
