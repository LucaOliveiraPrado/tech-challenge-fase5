import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import Pipeline

from passos_magicos import evaluate as ev
from passos_magicos.features import carregar_config, construir_preprocessador, montar_base_modelagem
from passos_magicos.gate import carregar_gate
from passos_magicos.ligacao import montar_pares
from passos_magicos.train import RegraMenorInde, RegraPersistencia, treinar_e_avaliar


def test_threshold_por_custo_escolhe_menor_custo():
    y = np.array([1, 1, 0, 0, 0, 0])
    p = np.array([0.9, 0.4, 0.5, 0.2, 0.1, 0.05])
    # custo FN = 3: sinalizar a partir de 0,4 custa 1 FP; a partir de 0,9 custa 3 (1 FN)
    res = ev.threshold_por_custo(y, p, 3)
    assert res["threshold"] == pytest.approx(0.4)
    assert (res["fp"], res["fn"]) == (1, 0)
    # custo FN = 0,5: perder o positivo de 0,4 é mais barato que 1 FP
    assert ev.threshold_por_custo(y, p, 0.5)["threshold"] == pytest.approx(0.9)


def test_metricas_no_threshold_e_recall_em_k():
    y = np.array([1, 0, 1, 0])
    p = np.array([0.8, 0.7, 0.2, 0.1])
    m = ev.metricas_no_threshold(y, p, 0.5)
    assert (m["vp"], m["fp"], m["fn"], m["vn"]) == (1, 1, 1, 1)
    assert m["recall"] == 0.5
    k = ev.recall_em_k(y, p, ks=(1, 3))
    assert k["1"]["em_risco_no_top_k"] == 1
    assert k["3"]["recall"] == 1.0


def test_diferenca_pareada_de_modelos_iguais_e_zero():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 300)
    p = rng.random(300)
    d = ev.bootstrap_diferenca_pareada(y, p, p, n=200)
    assert d["diferenca"] == 0
    assert d["ic_inferior"] == 0 and d["ic_superior"] == 0


def test_segmento_com_poucos_positivos_fica_sem_numero():
    y = np.array([1] * 12 + [0] * 20 + [1] * 3 + [0] * 5)
    p = np.r_[np.full(12, 0.9), np.full(20, 0.1), np.full(3, 0.9), np.full(5, 0.1)]
    grupos = pd.Series(["a"] * 32 + ["b"] * 8)
    seg = ev.recall_por_segmento(y, p, 0.5, {"grupo": grupos})
    assert seg["grupo"]["a"]["recall"] == 1.0
    assert seg["grupo"]["b"]["amostra_insuficiente"]
    assert ev.menor_recall_segmentos(seg) == 1.0


def test_metricas_para_gate_cobrem_todos_os_criterios():
    gate = carregar_gate()
    teste = {
        "ordenacao": {"prevalencia": 0.1, "pr_auc": 0.4, "brier_skill_score": 0.2},
        "threshold": {"recall": 0.7, "precisao": 0.3},
        "menor_recall_segmento": 0.6,
    }
    m = ev.metricas_para_gate(teste, 0.03, True, {"diferenca": 0.05, "ic_inferior": 0.01})
    exigidas = {c["metrica"] for g in ("criterios_absolutos", "criterio_superioridade")
                for c in gate[g].values()}
    assert exigidas <= set(m)
    assert m["pr_auc_sobre_prevalencia"] == pytest.approx(4.0)


def test_regras_de_negocio():
    X = pd.DataFrame({"pedra_ord": [0, 1, 3], "inde": [5.0, 6.5, 9.0]})
    assert RegraPersistencia().fit(X).predict_proba(X)[:, 1].tolist() == [1.0, 0.0, 0.0]
    p = RegraMenorInde().fit(X).predict_proba(X)[:, 1]
    assert p[0] > p[1] > p[2]


def test_protocolo_completo_com_dados_sinteticos(base_sintetica):
    cfg = carregar_config()
    base, _ = montar_base_modelagem(montar_pares(base_sintetica), cfg)
    candidatos = {
        "C2_hgb_teste": Pipeline([
            ("prep", construir_preprocessador(cfg, "arvore")),
            ("modelo", HistGradientBoostingClassifier(max_iter=30, random_state=0)),
        ]),
    }
    res = treinar_e_avaliar(base, cfg, carregar_gate(), contrato_aprovado=True,
                            candidatos=candidatos)
    assert res["candidato"] == "C2_hgb_teste"
    assert set(res["avaliados"]) == {
        "B0_prevalencia", "B1a_persistencia", "B1b_menor_inde", "B2_logistica", "C2_hgb_teste",
    }
    # o threshold vem das previsões fora da amostra do treino, nunca do teste
    b2 = res["avaliados"]["B2_logistica"]
    y_treino = base.loc[base["transicao"] != cfg.transicao_teste, cfg.alvo].to_numpy()
    esperado = ev.threshold_por_custo(y_treino, b2["cv"].oof, 3)["threshold"]
    assert b2["threshold"]["threshold"] == esperado
    assert not np.isnan(b2["cv"].oof).any()
    assert res["decisao_gate"]["promovido"] in ("candidato", "baseline_logistico", None)
    # A6 (gate v2): 5 repetições da validação cruzada para candidato e B2
    for nome in ("C2_hgb_teste", "B2_logistica"):
        assert len(res["estabilidade"][nome]["pr_auc_media_por_repeticao"]) == 5
        assert res["metricas_gate"]["candidato" if nome != "B2_logistica"
                                    else "baseline_logistico"]["desvio_pr_auc_repeticoes"] >= 0
