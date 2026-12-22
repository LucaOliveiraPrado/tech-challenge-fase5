"""Contrato do endpoint: entrada válida, entradas inválidas e lote misto (F11)."""

import numpy as np
import pandas as pd
import pytest
from conftest import gerar_base_sintetica
from sklearn.base import clone

from passos_magicos.features import (
    carregar_config,
    features_do_ano,
    montar_base_modelagem,
    separar_treino_teste,
)
from passos_magicos.ligacao import montar_pares
from passos_magicos.predict import (
    AVISO,
    COLUNAS_SAIDA,
    CONTRATO_ENTRADA,
    entrada_para_features,
    faixa_risco,
    prever,
    silver_para_contrato,
    validar_registro,
)
from passos_magicos.tracking import EXEMPLO_ENTRADA, assinatura, montar_metadados
from passos_magicos.train import modelos_base


@pytest.fixture(scope="module")
def modelo_e_metadados():
    cfg = carregar_config()
    base, _ = montar_base_modelagem(montar_pares(gerar_base_sintetica()), cfg)
    treino, _ = separar_treino_teste(base, cfg)
    modelo = clone(modelos_base(cfg)["B2_logistica"]).fit(treino[cfg.colunas], treino[cfg.alvo])
    meta = montar_metadados("B2_logistica", cfg.colunas, treino, cfg.alvo, 0.25, 1, cfg.versao)
    return modelo, meta


def registro_valido(**ajustes):
    return {**EXEMPLO_ENTRADA.iloc[0].to_dict(), **ajustes}


def test_exemplo_de_entrada_e_valido():
    assert validar_registro(registro_valido()) == []


@pytest.mark.parametrize(
    ("ajuste", "trecho_do_erro"),
    [
        ({"ida": None}, "ida: campo obrigatório ausente"),
        ({"ida": "abc"}, "ida: 'abc' não é numérico"),
        ({"ida": 15}, "ida: 15 fora da faixa 0 a 10"),
        ({"fase": 3.5}, "fase: deve ser inteiro"),
        ({"fase": 12}, "fase: 12 fora da faixa"),
        ({"pedra": "Diamante"}, "pedra: 'Diamante' não é uma Pedra válida"),
        ({"escola_publica": 2}, "escola_publica: deve ser 0 ou 1"),
    ],
)
def test_entrada_invalida_gera_erro_claro(ajuste, trecho_do_erro):
    erros = validar_registro(registro_valido(**ajuste))
    assert any(trecho_do_erro in e for e in erros), erros


def test_campos_opcionais_podem_faltar():
    registro = registro_valido()
    for nome, campo in CONTRATO_ENTRADA.items():
        if not campo.obrigatorio:
            registro.pop(nome)
    assert validar_registro(registro) == []


def test_previsao_valida_e_interpretavel(modelo_e_metadados):
    modelo, meta = modelo_e_metadados
    saida = prever(modelo, pd.DataFrame([registro_valido()]), meta)
    assert list(saida.columns) == COLUNAS_SAIDA
    linha = saida.iloc[0]
    assert 0 <= linha["probabilidade_risco"] <= 1
    assert linha["faixa_risco"] in ("baixo", "medio", "alto")
    assert isinstance(linha["acima_do_limiar"], bool)
    assert linha["principais_fatores"]
    assert linha["aviso"] == AVISO
    assert linha["erro"] is None


def test_lote_misto_nao_derruba_o_servico(modelo_e_metadados):
    modelo, meta = modelo_e_metadados
    lote = pd.DataFrame([registro_valido(), registro_valido(ida=99), registro_valido()])
    saida = prever(modelo, lote, meta)
    assert saida["erro"].isna().tolist() == [True, False, True]
    assert saida.loc[1, "probabilidade_risco"] is None
    assert "ida" in saida.loc[1, "erro"]


def test_features_do_contrato_iguais_as_do_treino(base_sintetica):
    """O endpoint calcula as features como o pipeline de treino (sem divergência)."""
    cfg = carregar_config()
    ano = base_sintetica[base_sintetica["ano"] == 2024].reset_index(drop=True)
    via_contrato = entrada_para_features(silver_para_contrato(ano), cfg.colunas)
    via_treino = features_do_ano(ano, sufixo="")[cfg.colunas]
    pd.testing.assert_frame_equal(via_contrato, via_treino, check_dtype=False)


def test_faixas_de_risco():
    assert faixa_risco(0.05, 0.10, 0.25) == "baixo"
    assert faixa_risco(0.15, 0.10, 0.25) == "medio"
    assert faixa_risco(0.25, 0.10, 0.25) == "alto"


def test_exemplo_passa_na_validacao_de_esquema_do_mlflow():
    """Mesma checagem que o MLflow faz ao registrar o modelo (falhou no primeiro job)."""
    from mlflow.models.utils import _enforce_schema

    validado = _enforce_schema(EXEMPLO_ENTRADA, assinatura().inputs)
    assert list(validado.columns) == list(CONTRATO_ENTRADA)


def test_assinatura_marca_obrigatorios():
    entradas = {c.name: c for c in assinatura().inputs.inputs}
    assert set(entradas) == set(CONTRATO_ENTRADA)
    assert entradas["ida"].required and not entradas["ipp"].required
    assert entradas["pedra"].type.name == "string"


def test_verificacao_do_contrato_aprova_modelo_correto(modelo_e_metadados):
    from passos_magicos.predict import verificar_contrato

    modelo, meta = modelo_e_metadados
    resultado = verificar_contrato(modelo, meta, registro_valido())
    assert resultado["aprovado"], resultado["checagens"]
    assert len(resultado["checagens"]) == 8


def test_verificacao_do_contrato_reprova_modelo_quebrado(modelo_e_metadados):
    from passos_magicos.predict import verificar_contrato

    class Quebrado:
        def predict_proba(self, X):
            return np.c_[np.zeros(len(X)), np.full(len(X), 1.7)]  # probabilidade impossível

    _, meta = modelo_e_metadados
    resultado = verificar_contrato(Quebrado(), meta, registro_valido())
    assert not resultado["aprovado"]
    assert not resultado["checagens"]["valido_tem_probabilidade_entre_0_e_1"]


def test_referencia_das_explicacoes_vem_do_treino(modelo_e_metadados):
    _, meta = modelo_e_metadados
    assert set(meta["referencia"]) == set(meta["colunas"])
    assert all(np.isfinite(v) for v in meta["referencia"].values())
