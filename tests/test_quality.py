import pytest

from passos_magicos.quality import (
    LIMITE_QUARENTENA,
    QuarentenaExcedida,
    exigir_aprovacao,
    ian_esperado,
    verificar,
)


def _regra(relatorio, nome):
    return next(r for r in relatorio["regras"] if r["regra"] == nome)


def test_base_sintetica_limpa_passa(base_sintetica):
    res = exigir_aprovacao(verificar(base_sintetica))
    assert res.relatorio["linhas_quarentena"] == 0
    assert len(res.limpo) == len(base_sintetica)


def test_violacao_critica_vai_para_quarentena_com_motivo(base_sintetica):
    base = base_sintetica.copy()
    base.loc[0, "ida"] = 15.0
    base.loc[1, "genero"] = None
    res = verificar(base)
    assert set(res.quarentena.index) == {0, 1}
    assert res.quarentena.loc[0, "motivo"] == "faixa_ida"
    assert res.quarentena.loc[1, "motivo"] == "genero_invalido"
    assert len(res.limpo) == len(base) - 2


def test_chave_duplicada_e_critica(base_sintetica):
    base = base_sintetica.copy()
    base.loc[1, ["ra", "ano"]] = base.loc[0, ["ra", "ano"]].values
    res = verificar(base)
    assert _regra(res.relatorio, "chave_duplicada")["violacoes"] == 2


def test_quarentena_acima_do_limite_interrompe(base_sintetica):
    base = base_sintetica.copy()
    n = int(len(base) * (LIMITE_QUARENTENA + 0.02))
    base.loc[: n - 1, "ieg"] = -5.0
    with pytest.raises(QuarentenaExcedida):
        exigir_aprovacao(verificar(base))


def test_valor_levemente_acima_de_10_e_limitado(base_sintetica):
    base = base_sintetica.copy()
    base.loc[0, "iaa"] = 10.002
    res = verificar(base)
    assert res.limpo.loc[0, "iaa"] == 10.0
    assert _regra(res.relatorio, "arredondamento_iaa")["violacoes"] == 1
    assert res.relatorio["linhas_quarentena"] == 0


def test_regra_oficial_do_ian():
    import pandas as pd

    assert ian_esperado(pd.Series([1, 0, -1, -2, -3])).tolist() == [10.0, 10.0, 5.0, 5.0, 2.5]


def test_casa_magica_fora_da_checagem_de_formula(base_sintetica):
    base = base_sintetica.copy()
    linha = base.index[base["ano"] == 2025][0]
    base.loc[linha, "fase_original"] = 11
    base.loc[linha, "inde"] = base.loc[linha, "inde"] + 1.0
    res = verificar(base)
    assert _regra(res.relatorio, "inde_diverge_formula")["violacoes"] == 0
    assert _regra(res.relatorio, "casa_magica_formula_propria")["violacoes"] == 1
