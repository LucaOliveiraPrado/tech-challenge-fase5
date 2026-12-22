from datetime import datetime

import pandas as pd
import pytest

from passos_magicos.data import (
    colunas_descartadas,
    fase_equivalente,
    fase_original,
    genero_padronizado,
    harmonizar_ano,
    idade_corrigida,
    instituicao_padronizada,
    pedra_padronizada,
)
from passos_magicos.ligacao import montar_pares


@pytest.mark.parametrize(
    ("bruto", "esperado"),
    [(7, 7), ("ALFA", 0), ("FASE 3", 3), ("7E", 7), ("11A", 11), ("9", 9), (None, None)],
)
def test_fase_original(bruto, esperado):
    assert fase_original(bruto) == esperado


def test_fase_2025_convertida_para_estrutura_antiga():
    assert fase_equivalente(2, 2025) == 1
    assert fase_equivalente(7, 2025) == 5
    assert fase_equivalente(11, 2025) == 7
    assert fase_equivalente(3, 2024) == 3


def test_categorias_normalizadas():
    assert pedra_padronizada("Ágata") == pedra_padronizada("Agata") == "agata"
    assert pedra_padronizada("INCLUIR") is None
    assert genero_padronizado("Menina") == genero_padronizado("Feminino") == "feminino"
    assert instituicao_padronizada("Escola Pública") == "publica"
    apadrinhamento = instituicao_padronizada("Privada - Programa de apadrinhamento")
    assert apadrinhamento == "privada_apadrinhamento"
    assert instituicao_padronizada("Rede Decisão") == "privada"
    assert instituicao_padronizada("Bolsista Universitário *Formado (a)") == "concluiu_ensino_medio"


def test_idade_gravada_como_data_do_excel():
    assert idade_corrigida(datetime(1900, 1, 8)) == 8
    assert idade_corrigida(12) == 12


def test_colunas_pessoais_sao_descartadas():
    colunas = ["RA", "Nome Anonimizado", "Avaliador1", "Escola", "Destaque IEG", "Rec Av1", "IDA"]
    assert set(colunas_descartadas(colunas)) == {
        "Nome Anonimizado", "Avaliador1", "Escola", "Destaque IEG", "Rec Av1",
    }


def _aba(ano, linhas):
    return pd.DataFrame(linhas)


def test_harmonizacao_nao_expoe_colunas_pessoais():
    aba = _aba(2025, [{
        "RA": "RA-1", "Fase": "3B", "INDE 2025": 7.1, "Pedra 2025": "Ametista",
        "Nome": "Aluno-1", "Avaliador1": "NOME-FICTICIO", "Escola": "EE X",
        "Data de Nasc": datetime(2015, 5, 1), "Idade": 10, "Gênero": "Feminino",
        "Ano ingresso": 2022, "INDE 24": 6.5, "Pedra 24": "Ágata",
    }])
    saida = harmonizar_ano(aba, 2025)
    assert not {"Nome", "Avaliador1", "Escola"} & set(saida.columns)
    assert saida.loc[0, "fase_equiv"] == 2
    assert saida.loc[0, "pedra_ano_anterior_planilha"] == "agata"


def test_ligacao_2024_2025_por_chave_unica():
    comum = {"Gênero": "Feminino", "Ano ingresso": 2022, "Data de Nasc": datetime(2014, 3, 2)}
    a24 = _aba(2024, [
        {"RA": "RA-900", "Fase": "3A", "INDE 2024": 6.51, "Pedra 2024": "Ágata", **comum},
        {"RA": "RA-901", "Fase": "2A", "INDE 2024": 7.20, "Pedra 2024": "Ametista",
         "Gênero": "Masculino", "Ano ingresso": 2023, "Data de Nasc": datetime(2015, 1, 1)},
    ])
    a25 = _aba(2025, [
        # mesmo estudante de RA-900, com RA renumerado
        {"RA": "RA-1", "Fase": "4A", "INDE 2025": 5.8, "Pedra 2025": "Quartzo",
         "INDE 24": 6.51, "Pedra 24": "Ágata", **comum},
        # RA coincidente com outro estudante, mas sem correspondência de chave
        {"RA": "RA-901", "Fase": "1A", "INDE 2025": 8.1, "Pedra 2025": "Topázio",
         "Gênero": "Feminino", "Ano ingresso": 2025, "Data de Nasc": datetime(2018, 1, 1)},
    ])
    base = pd.concat([harmonizar_ano(a24, 2024), harmonizar_ano(a25, 2025)], ignore_index=True)
    pares = montar_pares(base)
    assert len(pares) == 1
    assert pares.loc[0, "ra_t"] == "RA-900"
    assert pares.loc[0, "ra_t1"] == "RA-1"
    assert pares.loc[0, "pedra_t1"] == "quartzo"
