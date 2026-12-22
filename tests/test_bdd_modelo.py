"""Passos dos cenários de tests/features/modelo.feature (vazamento e quality gate)."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import gerar_base_sintetica
from pytest_bdd import given, parsers, scenarios, then, when

from passos_magicos.features import (
    FeatureProibida,
    carregar_config,
    construir_preprocessador,
    montar_base_modelagem,
    separar_treino_teste,
    validar_features,
)
from passos_magicos.gate import carregar_gate, decidir_promocao
from passos_magicos.ligacao import montar_pares

scenarios("features/modelo.feature")

CONTROLE = ("ra_t", "ano_t", "transicao")


def metricas_boas(**ajustes) -> dict:
    """Métricas que atendem todos os critérios do gate v2 (valores fictícios de teste)."""
    return {
        "pr_auc_sobre_prevalencia": 3.5,
        "recall_threshold": 0.72,
        "precisao_sobre_prevalencia": 2.4,
        "brier_skill_score": 0.18,
        "menor_recall_segmento": 0.61,
        "desvio_pr_auc_repeticoes": 0.015,
        "contrato_aprovado": True,
        "ganho_pr_auc_sobre_melhor_baseline": 0.05,
        "ic_inferior_ganho_pr_auc_sobre_melhor_baseline": 0.01,
        **ajustes,
    }


@pytest.fixture
def ctx() -> dict:
    return {}


# Vazamento -----------------------------------------------------------------

@given("o contrato de features versionado em config/features.yaml", target_fixture="cfg")
def contrato_features():
    cfg = carregar_config()
    validar_features(cfg.colunas, cfg)  # o próprio contrato precisa passar
    return cfg


@when(parsers.parse('alguém tentar usar a coluna "{coluna}" como feature'))
def tentar_coluna(cfg, ctx, coluna):
    try:
        validar_features([*cfg.colunas, coluna], cfg)
        ctx["erro"] = None
    except FeatureProibida as erro:
        ctx["erro"] = erro


@then("o treino é barrado com erro de feature proibida")
def barrado(ctx):
    assert isinstance(ctx["erro"], FeatureProibida)


@given("uma base sintética com o esquema da tabela silver", target_fixture="base")
def base():
    return gerar_base_sintetica()


@when("a base de modelagem for montada pelos pares (t, t+1)")
def montar(base, ctx):
    ctx["cfg"] = carregar_config()
    ctx["pares"] = montar_pares(base)
    ctx["modelagem"], _ = montar_base_modelagem(ctx["pares"], ctx["cfg"])


@then("ela tem só as features do contrato, o alvo e as chaves de controle")
def so_contrato(ctx):
    cfg, modelagem = ctx["cfg"], ctx["modelagem"]
    restantes = [c for c in modelagem.columns
                 if c not in (*CONTROLE, cfg.alvo) and not c.startswith("auditoria_")]
    assert restantes == cfg.colunas


@then("o alvo é a Pedra Quartzo do ano seguinte")
def alvo_t1(ctx):
    cfg, modelagem, pares = ctx["cfg"], ctx["modelagem"], ctx["pares"]
    for _, linha in modelagem.head(20).iterrows():
        par = pares[(pares["ra_t"] == linha["ra_t"]) & (pares["ano_t"] == linha["ano_t"])].iloc[0]
        assert linha["inde"] == par["inde_t"]
        assert linha[cfg.alvo] == int(par["pedra_t1"] == "quartzo")


@when("o pré-processador for ajustado no treino")
def ajustar(ctx):
    cfg = ctx["cfg"]
    treino, _ = separar_treino_teste(ctx["modelagem"], cfg)
    ctx["treino"] = treino
    ctx["prep"] = construir_preprocessador(cfg, "linear").fit(treino[cfg.colunas])


@then("as medianas de imputação vêm só das transições de treino")
def medianas_do_treino(ctx):
    cfg, treino = ctx["cfg"], ctx["treino"]
    assert "2024->2025" not in set(treino["transicao"])
    imputador = ctx["prep"].named_transformers_["numericas"].named_steps["imputar"]
    medianas = treino[cfg.numericas].median().to_numpy()
    usadas = ~np.isnan(medianas)
    assert np.allclose(imputador.statistics_[usadas], medianas[usadas])


# Quality gate --------------------------------------------------------------

@given("o quality gate congelado em config/quality_gate.yaml", target_fixture="gate")
def gate_congelado():
    gate = carregar_gate()
    assert set(gate["criterios_absolutos"]) == {f"A{i}" for i in range(1, 8)}
    return gate


@when("o gate avaliar um candidato que atende A1 a A7 e S1")
def candidato_bom(gate, ctx):
    ctx["decisao"] = decidir_promocao(metricas_boas(), metricas_boas(), gate)


@when("o gate avaliar um candidato com recall 0,30 e PR-AUC 1,2 vezes a prevalência")
def candidato_fraco(gate, ctx):
    fraco = metricas_boas(recall_threshold=0.30, pr_auc_sobre_prevalencia=1.2)
    ctx["decisao"] = decidir_promocao(fraco, fraco, gate)


@when("o gate avaliar um candidato cujo IC do ganho de PR-AUC inclui zero")
def candidato_sem_ganho(gate, ctx):
    candidato = metricas_boas(ic_inferior_ganho_pr_auc_sobre_melhor_baseline=-0.01)
    ctx["decisao"] = decidir_promocao(candidato, metricas_boas(), gate)


@then("o relatório lista cada critério com valor medido, limite e resultado")
def relatorio_completo(ctx):
    criterios = ctx["decisao"]["candidato"]["criterios"]
    assert {c["id"] for c in criterios} >= {f"A{i}" for i in range(1, 8)} | {"S1"}
    for criterio in criterios:
        assert {"valor", "limite", "aprovado"} <= set(criterio), criterio


@then("a decisão é promover o candidato")
def promove_candidato(ctx):
    assert ctx["decisao"]["promovido"] == "candidato"
    assert ctx["decisao"]["candidato"]["reprovados"] == []


@then("nenhuma versão é promovida")
def nada_promovido(ctx):
    assert ctx["decisao"]["promovido"] is None


@then(parsers.parse('os critérios "{a}" e "{b}" aparecem como reprovados'))
def dois_reprovados(ctx, a, b):
    assert {a, b} <= set(ctx["decisao"]["candidato"]["reprovados"])


@then("a decisão é promover o baseline logístico")
def promove_logistico(ctx):
    assert ctx["decisao"]["promovido"] == "baseline_logistico"


@then(parsers.parse('o critério "{criterio}" aparece como reprovado'))
def um_reprovado(ctx, criterio):
    assert ctx["decisao"]["candidato"]["reprovados"] == [criterio]
