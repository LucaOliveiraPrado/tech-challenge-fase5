"""Passos dos cenários de tests/features/consumo.feature (contrato, wrapper e drift)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import gerar_base_sintetica
from pytest_bdd import given, parsers, scenarios, then, when
from sklearn.base import clone

from passos_magicos.features import carregar_config, montar_base_modelagem, separar_treino_teste
from passos_magicos.ligacao import montar_pares
from passos_magicos.monitor import alertas, avaliar_drift, carregar_limites, simular_drift
from passos_magicos.perfis_sinteticos import PERFIS
from passos_magicos.predict import AVISO, ModeloRiscoQuartzo
from passos_magicos.tracking import montar_metadados
from passos_magicos.train import modelos_base

scenarios("features/consumo.feature")

PERFIL = PERFIS["Intermediário"]
PROBLEMAS = {
    "campo obrigatório ausente": {"ida": None},
    "texto em campo numérico": {"ida": "abc"},
    "indicador fora da faixa 0 a 10": {"ida": 15},
    "fase inexistente": {"fase": 12},
    "Pedra inexistente": {"pedra": "Diamante"},
}


@pytest.fixture(scope="module")
def wrapper_treinado():
    """O mesmo wrapper pyfunc servido no endpoint, com um B2 treinado em dados sintéticos."""
    cfg = carregar_config()
    base, _ = montar_base_modelagem(montar_pares(gerar_base_sintetica()), cfg)
    treino, _ = separar_treino_teste(base, cfg)
    modelo = clone(modelos_base(cfg)["B2_logistica"]).fit(treino[cfg.colunas], treino[cfg.alvo])
    wrapper = ModeloRiscoQuartzo()
    wrapper.modelo = modelo
    wrapper.metadados = montar_metadados("B2_logistica", cfg.colunas, treino, cfg.alvo, 0.25, 1,
                                         cfg.versao)
    return wrapper


@pytest.fixture
def ctx() -> dict:
    return {}


def _enviar(wrapper, registros: list[dict]) -> pd.DataFrame:
    return wrapper.predict(None, pd.DataFrame(registros))


@given("um modelo B2 treinado em dados sintéticos com o wrapper do endpoint",
       target_fixture="wrapper")
def wrapper(wrapper_treinado):
    return wrapper_treinado


@when("eu enviar um perfil sintético válido")
def enviar_valido(wrapper, ctx):
    ctx["resposta"] = _enviar(wrapper, [PERFIL])


@then("a resposta traz probabilidade, faixa de risco, fatores principais e o aviso de uso "
      "responsável")
def resposta_completa(ctx):
    linha = ctx["resposta"].iloc[0]
    assert 0.0 <= linha["probabilidade_risco"] <= 1.0
    assert linha["faixa_risco"] in ("baixo", "medio", "alto")
    assert linha["principais_fatores"]
    assert linha["aviso"] == AVISO


@then("nenhum erro é devolvido")
def sem_erro(ctx):
    assert ctx["resposta"].iloc[0]["erro"] is None


@when(parsers.parse('eu enviar um perfil com "{problema}"'))
def enviar_invalido(wrapper, ctx, problema):
    ctx["resposta"] = _enviar(wrapper, [{**PERFIL, **PROBLEMAS[problema]}])


@then(parsers.parse('recebo um erro que indica o campo "{campo}" e o motivo'))
def erro_claro(ctx, campo):
    linha = ctx["resposta"].iloc[0]
    assert linha["probabilidade_risco"] is None
    assert linha["erro"].startswith(f"{campo}: ")
    assert len(linha["erro"]) > len(campo) + 5  # há um motivo depois do nome do campo


@then("nenhum stack trace aparece na resposta")
def sem_stack_trace(ctx):
    erro = ctx["resposta"].iloc[0]["erro"]
    assert "Traceback" not in erro and 'File "' not in erro


@when("eu enviar uma requisição sem registros")
def enviar_vazio(wrapper, ctx):
    try:
        _enviar(wrapper, [])
        ctx["excecao"] = None
    except ValueError as erro:
        ctx["excecao"] = erro


@then(parsers.parse('o wrapper recusa com a mensagem "{mensagem}"'))
def recusa_vazio(ctx, mensagem):
    assert str(ctx["excecao"]) == mensagem


@when("eu enviar um lote com 2 perfis válidos e 1 inválido")
def enviar_lote(wrapper, ctx):
    ctx["resposta"] = _enviar(wrapper, [PERFIL, {**PERFIL, "ida": 99}, PERFIL])


@then("os 2 válidos recebem previsão")
def validos_com_previsao(ctx):
    resposta = ctx["resposta"]
    assert resposta.loc[[0, 2], "erro"].isna().all()
    assert resposta.loc[[0, 2], "probabilidade_risco"].notna().all()


@then("o inválido recebe só o erro individual")
def invalido_isolado(ctx):
    linha = ctx["resposta"].iloc[1]
    assert linha["probabilidade_risco"] is None and "ida" in linha["erro"]


@then("o aviso diz que a previsão não é diagnóstico nem decisão")
def aviso_responsavel(ctx):
    aviso = ctx["resposta"].iloc[0]["aviso"].lower()
    assert "não é diagnóstico" in aviso and "decisão" in aviso


# Monitoramento ---------------------------------------------------------------

@given("lotes de referência e atual com a mesma distribuição", target_fixture="lotes")
def lotes():
    rng = np.random.default_rng(7)
    colunas = ("ida", "ieg", "ipv", "ips")
    ref = pd.DataFrame({c: rng.normal(7, 1, 800).clip(0, 10) for c in colunas})
    atual = pd.DataFrame({c: rng.normal(7, 1, 800).clip(0, 10) for c in colunas})
    return ref, atual


@when("eu aplicar o deslocamento simulado de config/monitoramento.yaml ao lote atual")
def aplicar_drift(lotes, ctx):
    ref, atual = lotes
    limites = carregar_limites()
    simulado = simular_drift(atual, limites["simulacao_drift"])
    ctx["deslocadas"] = set(limites["simulacao_drift"])
    ctx["tabela"] = avaliar_drift(ref, simulado, list(ref.columns), limites)


@then(parsers.parse('as features deslocadas ficam com status "{status}"'))
def deslocadas(ctx, status):
    tabela = ctx["tabela"].set_index("feature")
    assert ctx["deslocadas"] == {"ida", "ieg", "ipv"}
    assert (tabela.loc[sorted(ctx["deslocadas"]), "status"] == status).all()


@then(parsers.parse('a feature não deslocada continua com status "{status}"'))
def nao_deslocada(ctx, status):
    assert ctx["tabela"].set_index("feature").loc["ips", "status"] == status


@then("um alerta de drift é gerado")
def alerta_gerado(ctx):
    # previsões estáveis: o alerta precisa vir só do drift das features
    previsoes = {"status_psi": "ok", "psi_probabilidades": 0.0, "status_variacao": "ok",
                 "variacao_pp": 0.0}
    lista = alertas(ctx["tabela"], previsoes, "simulado")
    assert any(a["tipo"] == "drift_feature" for a in lista)
