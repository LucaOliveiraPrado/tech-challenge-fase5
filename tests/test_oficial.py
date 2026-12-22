"""Protocolo oficial completo com dados sintéticos (sem Spark e sem MLflow)."""

import json

import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import Pipeline

from passos_magicos.features import carregar_config, construir_preprocessador, montar_base_modelagem
from passos_magicos.gate import carregar_gate
from passos_magicos.ligacao import montar_pares
from passos_magicos.oficial import NOME_FRACO, gerar_graficos, protocolo_oficial
from passos_magicos.tracking import EXEMPLO_ENTRADA


@pytest.fixture(scope="module")
def saida():
    from conftest import gerar_base_sintetica

    cfg = carregar_config()
    base, _ = montar_base_modelagem(montar_pares(gerar_base_sintetica(n_alunos=150)), cfg)
    candidatos = {
        "C2_hgb_taxa0.1_nos7": Pipeline([
            ("prep", construir_preprocessador(cfg, "arvore")),
            ("modelo", HistGradientBoostingClassifier(max_iter=40, random_state=0)),
        ]),
    }
    return protocolo_oficial(base, cfg, carregar_gate(), EXEMPLO_ENTRADA.iloc[0].to_dict(),
                             candidatos=candidatos)


def test_relatorio_completo_e_serializavel(saida):
    rel = saida["relatorio"]
    for chave in ("cv", "teste", "estabilidade_A6", "contrato_A7", "metricas_gate",
                  "decisao_gate", "ablacao_sem_historico", "demonstracao_reprovacao",
                  "importancia_permutacao_treino"):
        assert chave in rel, chave
    json.dumps(rel, default=str)
    assert rel["versao_gate"] == 2
    assert "probabilidades" not in rel["teste"]["B2_logistica"]


def test_contrato_verificado_para_candidato_e_b2(saida):
    contrato = saida["relatorio"]["contrato_A7"]
    assert set(contrato) == {saida["candidato"], "B2_logistica"}
    assert all(c["aprovado"] for c in contrato.values())


def test_candidato_fraco_e_reprovado(saida):
    assert saida["fraco"]["metadados"]["nome"] == NOME_FRACO
    assert not saida["fraco"]["decisao"]["aprovado"]


def test_ablacao_compara_com_e_sem_historico(saida):
    ablacao = saida["relatorio"]["ablacao_sem_historico"]
    assert "B2_logistica" in ablacao
    item = ablacao["B2_logistica"]
    assert item["diferenca"] == pytest.approx(
        item["cv_pr_auc_media_com_historico"] - item["cv_pr_auc_media_sem_historico"])


def test_graficos_gerados(saida):
    figuras = gerar_graficos(saida)
    assert {"graficos/curvas_pr.png", "graficos/calibracao.png",
            "graficos/comparacao_modelos.png", "graficos/importancia.png"} <= set(figuras)
