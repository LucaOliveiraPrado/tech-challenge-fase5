"""Passos dos cenários de tests/features/dados.feature (qualidade e privacidade)."""

from __future__ import annotations

import re
from datetime import datetime

import pandas as pd
import pytest
from conftest import gerar_base_sintetica
from pytest_bdd import given, parsers, scenarios, then, when

from passos_magicos.data import aba_para_bronze, harmonizar_ano
from passos_magicos.quality import (
    LIMITE_QUARENTENA,
    QuarentenaExcedida,
    exigir_aprovacao,
    verificar,
)

scenarios("features/dados.feature")

INDICE = 5
CORRUPCOES = {
    "IDA igual a 15": ("ida", 15.0),
    "gênero ausente": ("genero", None),
    "Pedra fora do domínio": ("pedra", "diamante"),
    "RA fora do formato": ("ra", "ALUNO-SEM-RA"),
    "idade igual a 80": ("idade", 80.0),
}
PESSOAIS = re.compile(r"(?i)^(nome|avaliador|escola)")


@pytest.fixture
def ctx() -> dict:
    return {}


@given("uma base sintética com o esquema da tabela silver", target_fixture="base")
def base() -> pd.DataFrame:
    return gerar_base_sintetica()


@when("a verificação de qualidade rodar duas vezes seguidas")
def rodar_duas_vezes(base, ctx):
    ctx["primeira"] = verificar(base)
    ctx["segunda"] = verificar(ctx["primeira"].limpo)


@then("o número de linhas limpas não muda")
def linhas_estaveis(base, ctx):
    assert len(ctx["primeira"].limpo) == len(ctx["segunda"].limpo) == len(base)


@then("não há chave (ra, ano) duplicada")
def sem_duplicatas(ctx):
    assert not ctx["segunda"].limpo.duplicated(["ra", "ano"]).any()


@when(parsers.parse('eu corromper um registro com "{problema}"'))
def corromper(base, problema):
    coluna, valor = CORRUPCOES[problema]
    base.loc[INDICE, coluna] = valor


@when("eu duplicar a chave (ra, ano) de um registro")
def duplicar(base):
    base.loc[INDICE, ["ra", "ano"]] = base.loc[0, ["ra", "ano"]].values


@when("a verificação de qualidade rodar")
def rodar(base, ctx):
    ctx["resultado"] = verificar(base)


@then(parsers.parse('o registro corrompido vai para a quarentena com o motivo "{motivo}"'))
def na_quarentena(ctx, motivo):
    quarentena = ctx["resultado"].quarentena
    assert list(quarentena.index) == [INDICE]
    assert quarentena.loc[INDICE, "motivo"] == motivo


@then("os demais registros seguem para o treino")
def demais_limpos(base, ctx):
    assert len(ctx["resultado"].limpo) == len(base) - 1


@then(parsers.parse('a regra "{regra}" registra {n:d} violações'))
def violacoes(ctx, regra, n):
    registro = next(r for r in ctx["resultado"].relatorio["regras"] if r["regra"] == regra)
    assert registro["severidade"] == "critica"
    assert registro["violacoes"] == n


@when("eu corromper 7% dos registros")
def corromper_muitos(base):
    n = int(len(base) * 0.07)
    base.loc[: n - 1, "ieg"] = -5.0


@then("o pipeline para com a quarentena acima do limite de 5%")
def pipeline_para(base):
    assert LIMITE_QUARENTENA == 0.05
    with pytest.raises(QuarentenaExcedida):
        exigir_aprovacao(verificar(base))


@given("uma aba de 2025 com nome do estudante, avaliadores e escola", target_fixture="aba")
def aba_com_nomes() -> pd.DataFrame:
    return pd.DataFrame([{
        "RA": "RA-1", "Fase": "3B", "INDE 2025": 7.1, "Pedra 2025": "Ametista",
        "Nome Anonimizado": "Aluno-1", "Avaliador1": "NOME-FICTICIO",
        "Avaliador2": "OUTRO-NOME", "Escola": "EE X",
        "Data de Nasc": datetime(2015, 5, 1), "Idade": 10, "Gênero": "Feminino",
        "Ano ingresso": 2022, "INDE 24": 6.5, "Pedra 24": "Ágata",
    }])


@when("a aba for convertida para a camada bronze e harmonizada")
def converter(aba, ctx):
    ctx["bronze"] = aba_para_bronze(aba)
    ctx["silver"] = harmonizar_ano(aba, 2025)


@then("nome e avaliadores não chegam nem à camada bronze")
def bronze_sem_nomes(ctx):
    assert not [c for c in ctx["bronze"].columns if re.match(r"(?i)^(nome|avaliador)", c)]


@then("nenhuma coluna de nome, avaliador ou escola chega à camada silver")
def silver_sem_pessoais(ctx):
    assert not [c for c in ctx["silver"].columns if PESSOAIS.match(c)]
    assert len(ctx["silver"]) == 1
