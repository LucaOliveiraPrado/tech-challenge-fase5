import numpy as np
import pandas as pd
import pytest

from passos_magicos.log_inferencias import COLUNAS_LOG, linhas_de_log, montar_insert
from passos_magicos.monitor import (
    alertas,
    avaliar_drift,
    carregar_limites,
    drift_previsoes,
    metricas_operacionais,
    psi,
    simular_drift,
    status_psi,
)


@pytest.fixture
def limites():
    return carregar_limites()


def test_psi_baixo_para_mesma_distribuicao_e_alto_para_deslocada():
    rng = np.random.default_rng(0)
    ref = rng.normal(7, 1, 2000)
    assert psi(ref, rng.normal(7, 1, 2000)) < 0.05
    assert psi(ref, rng.normal(5.5, 1, 2000)) > 0.25


def test_psi_detecta_mudanca_na_taxa_de_ausencia():
    rng = np.random.default_rng(1)
    ref = rng.normal(7, 1, 1000)
    atual = ref.copy()
    atual[:400] = np.nan  # 40% ausentes onde antes não havia nenhum
    assert psi(ref, atual) > 0.25


def test_status_por_limite():
    assert status_psi(0.05, 0.10, 0.25) == "ok"
    assert status_psi(0.10, 0.10, 0.25) == "alerta"
    assert status_psi(0.30, 0.10, 0.25) == "acao"


def test_drift_simulado_dispara_acao_nas_features_deslocadas(limites):
    rng = np.random.default_rng(2)
    ref = pd.DataFrame({c: rng.normal(7, 1, 800).clip(0, 10) for c in ("ida", "ieg", "ips")})
    atual = pd.DataFrame({c: rng.normal(7, 1, 800).clip(0, 10) for c in ("ida", "ieg", "ips")})
    assert set(limites["simulacao_drift"]) == {"ida", "ieg", "ipv"}
    simulado = simular_drift(atual, {"ida": -2.0, "ieg": -1.5})
    tabela = avaliar_drift(ref, simulado, ["ida", "ieg", "ips"], limites).set_index("feature")
    assert tabela.loc["ida", "status"] == "acao"
    assert tabela.loc["ieg", "status"] == "acao"
    assert tabela.loc["ips", "status"] == "ok"
    assert simulado["ida"].min() >= 0


def test_drift_de_previsoes_e_alertas(limites):
    rng = np.random.default_rng(3)
    p_ref = rng.beta(1, 8, 1000)
    p_cur = np.clip(p_ref + 0.15, 0, 1)
    resumo = drift_previsoes(p_ref, p_cur, 0.22, limites)
    assert resumo["status_psi"] == "acao"
    assert resumo["variacao_pp"] > 10
    tabela = pd.DataFrame([{"feature": "ida", "psi": 0.4, "status": "acao"}])
    lista = alertas(tabela, resumo, "simulado")
    assert {a["tipo"] for a in lista} == {"drift_feature", "drift_previsoes"}


def test_log_de_chamada_valida_invalida_e_http_400():
    registros = [{"fase": 3}, {"fase": 3, "ida": 15}]
    resposta = {"predictions": [
        {"probabilidade_risco": 0.3, "faixa_risco": "alto", "modelo": "B2", "erro": None},
        {"probabilidade_risco": None, "faixa_risco": None, "modelo": "B2",
         "erro": "ida: 15 fora da faixa 0 a 10"},
    ]}
    linhas = linhas_de_log(registros, resposta, 200, 250.0, "teste", "radar")
    assert [set(lin) for lin in linhas] == [set(COLUNAS_LOG)] * 2
    assert linhas[0]["id_chamada"] == linhas[1]["id_chamada"]
    assert linhas[1]["erro"].startswith("ida")
    falha = linhas_de_log([{"ida": "abc"}], {"message": "Invalid input"}, 400, 180.0, "teste", "r")
    assert falha[0]["erro"] == "Invalid input" and falha[0]["status_http"] == 400


def test_insert_e_parametrizado():
    linhas = linhas_de_log([{"x": "'; DROP TABLE t; --"}], {"predictions": [{}]}, 200, 1.0,
                           "teste", "r")
    sql, parametros = montar_insert("cat.esq.log", linhas)
    assert "DROP TABLE" not in sql
    assert any("DROP TABLE" in (p["value"] or "") for p in parametros)
    assert sql.count("CAST(:p0_") == len(COLUNAS_LOG)


def test_metricas_operacionais(limites):
    log = pd.DataFrame([
        {"id_chamada": "a", "origem": "app", "status_http": 200, "latencia_ms": 250.0,
         "erro": None},
        {"id_chamada": "b", "origem": "cliente", "status_http": 400, "latencia_ms": 180.0,
         "erro": "Invalid"},
    ])
    m = metricas_operacionais(log, limites)
    assert m["chamadas"] == 2 and m["taxa_erro_http"] == 0.5
    assert m["status_erro_http"] == "alerta"
