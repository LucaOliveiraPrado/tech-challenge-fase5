import numpy as np
import pytest

from passos_magicos.features import (
    ConfigFeatures,
    FeatureProibida,
    carregar_config,
    construir_preprocessador,
    folds_agrupados,
    montar_base_modelagem,
    separar_treino_teste,
    validar_features,
)
from passos_magicos.ligacao import montar_pares


@pytest.fixture
def cfg():
    return carregar_config()


@pytest.fixture
def base_modelagem(base_sintetica, cfg):
    base, _ = montar_base_modelagem(montar_pares(base_sintetica), cfg)
    return base


def test_config_real_nao_tem_feature_proibida(cfg):
    validar_features(cfg.colunas, cfg)
    assert cfg.alvo not in cfg.colunas


@pytest.mark.parametrize(
    "coluna", ["inde_t1", "pedra_t1", "ra_t", "genero", "data_nasc", "ponto_virada", "ano",
               "n_avaliacoes", "alvo_quartzo_t1", "Avaliador1".lower()],
)
def test_coluna_proibida_e_barrada(cfg, coluna):
    with pytest.raises(FeatureProibida):
        validar_features([*cfg.colunas, coluna], cfg)


def test_config_com_coluna_proibida_nao_carrega(cfg):
    dados = {**cfg.__dict__, "numericas": [*cfg.numericas, "inde_t1"]}
    with pytest.raises(FeatureProibida):
        validar_features(ConfigFeatures(**dados).colunas, cfg)


def test_base_tem_so_features_do_contrato_e_alvo(base_modelagem, cfg):
    colunas_modelo = [c for c in base_modelagem.columns
                      if c not in ("ra_t", "ano_t", "transicao", cfg.alvo)
                      and not c.startswith("auditoria_")]
    assert colunas_modelo == cfg.colunas
    assert set(base_modelagem[cfg.alvo].unique()) <= {0, 1}


def test_features_vem_do_ano_t_e_alvo_do_ano_t1(base_sintetica, cfg):
    pares = montar_pares(base_sintetica)
    base, _ = montar_base_modelagem(pares, cfg)
    linha = base.iloc[0]
    par = pares[(pares["ra_t"] == linha["ra_t"]) & (pares["ano_t"] == linha["ano_t"])].iloc[0]
    assert linha["inde"] == par["inde_t"]
    assert linha[cfg.alvo] == int(par["pedra_t1"] == "quartzo")


def test_delta_e_historico(base_modelagem):
    com_hist = base_modelagem[base_modelagem["tem_historico"] == 1]
    esperado = com_hist["inde"] - com_hist["inde_ano_anterior"]
    assert np.allclose(com_hist["delta_inde"], esperado)
    sem_hist = base_modelagem[base_modelagem["tem_historico"] == 0]
    assert sem_hist["delta_inde"].isna().all()


def test_split_fora_do_tempo(base_modelagem, cfg):
    treino, teste = separar_treino_teste(base_modelagem, cfg)
    assert set(teste["transicao"]) == {"2024->2025"}
    assert "2024->2025" not in set(treino["transicao"])


def test_folds_nao_repetem_estudante(base_modelagem, cfg):
    treino, _ = separar_treino_teste(base_modelagem, cfg)
    for idx_treino, idx_valid in folds_agrupados(treino, cfg):
        grupos_treino = set(treino.loc[idx_treino, cfg.grupo])
        grupos_valid = set(treino.loc[idx_valid, cfg.grupo])
        assert not grupos_treino & grupos_valid


def test_preprocessador_aprende_so_com_treino(base_modelagem, cfg):
    treino, teste = separar_treino_teste(base_modelagem, cfg)
    prep = construir_preprocessador(cfg, "linear").fit(treino[cfg.colunas])
    imputador = prep.named_transformers_["numericas"].named_steps["imputar"]
    medianas_treino = treino[cfg.numericas].median().to_numpy()
    usadas = ~np.isnan(medianas_treino)
    assert np.allclose(imputador.statistics_[usadas], medianas_treino[usadas])
    saida = prep.transform(teste[cfg.colunas])
    assert not np.isnan(saida).any()
