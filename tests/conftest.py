"""Dados sintéticos com o esquema da tabela harmonizada. Nenhum dado real da ONG."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from passos_magicos.data import COLUNAS_SAIDA, PEDRAS


def _pedra(inde: float) -> str:
    return PEDRAS[int(np.digitize(inde, [6.0, 7.0, 8.0]))]


def gerar_base_sintetica(n_alunos: int = 120, semente: int = 0) -> pd.DataFrame:
    """Alunos acompanhados de 2022 a 2025 com indicadores plausíveis.

    2025 recebe RAs renumerados e o INDE do ano anterior na própria linha, como na base real.
    """
    rng = np.random.default_rng(semente)
    linhas = []
    for i in range(n_alunos):
        nivel = rng.normal(7.0, 1.0)
        nasc = pd.Timestamp(2010 + i % 6, 1 + i % 12, 1 + i % 27)
        genero = "feminino" if i % 2 else "masculino"
        fase = int(i % 6)
        inde_anterior = None
        for k, ano in enumerate((2022, 2023, 2024, 2025)):
            ind = {c: float(np.clip(nivel + rng.normal(0, 0.8), 0, 10))
                   for c in ("iaa", "ieg", "ips", "ipp", "ida", "ipv")}
            defas = int(rng.choice([0, 0, -1, -3]))
            ind["ian"] = 10.0 if defas >= 0 else (5.0 if defas >= -2 else 2.5)
            inde = round(0.1 * ind["ian"] + 0.2 * ind["ida"] + 0.2 * ind["ieg"] + 0.1 * ind["iaa"]
                         + 0.1 * ind["ips"] + 0.1 * ind["ipp"] + 0.2 * ind["ipv"], 3)
            fase_ano = min(fase + k, 7)
            linhas.append({
                "ra": f"RA-{i + 1}" if ano == 2025 else f"RA-{1000 + i}",
                "ano": ano, "fase_original": fase_ano, "fase_equiv": fase_ano,
                "idade": float(8 + fase_ano), "genero": genero, "ano_ingresso": 2021,
                "anos_no_programa": ano - 2021, "instituicao": "publica" if i % 3 else "privada",
                "inde": inde, "pedra": _pedra(inde), "pedra_ord": PEDRAS.index(_pedra(inde)),
                **ind, "mat": ind["ida"], "por": ind["ida"],
                "ing": ind["ida"] if fase_ano >= 3 else np.nan,  # inglês só nas fases maiores
                "defasagem": float(defas), "n_avaliacoes": 3.0, "ponto_virada": np.nan,
                "data_nasc": nasc,
                "inde_ano_anterior_planilha": inde_anterior,
                "pedra_ano_anterior_planilha": _pedra(inde_anterior) if inde_anterior else None,
            })
            inde_anterior = inde
            nivel += rng.normal(-0.1, 0.5)
    base = pd.DataFrame(linhas)[COLUNAS_SAIDA]
    base["fase_original"] = base["fase_original"].astype("Int64")
    base["fase_equiv"] = base["fase_equiv"].astype("Int64")
    return base


@pytest.fixture
def base_sintetica() -> pd.DataFrame:
    return gerar_base_sintetica()
