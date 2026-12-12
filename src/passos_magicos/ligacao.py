"""Ligação do mesmo estudante entre anos consecutivos (pares t, t+1).

De 2022 a 2024 o RA identifica o estudante. Em 2025 os RAs foram renumerados,
então 2024 -> 2025 é ligado por chave determinística: data de nascimento,
gênero e o INDE de 2024 que a própria aba 2025 traz (coluna "INDE 24").
Só pares únicos dos dois lados são aceitos; o resto é descartado e contado.
"""

from __future__ import annotations

import pandas as pd

ANO_RENUMERACAO = 2025


def _ligar_por_ra(base: pd.DataFrame, ano: int) -> pd.DataFrame:
    t = base[base["ano"] == ano]
    t1 = base[base["ano"] == ano + 1]
    pares = t.merge(t1, on="ra", suffixes=("_t", "_t1"))
    pares["ra_t1"] = pares["ra"]
    pares = pares.rename(columns={"ra": "ra_t"})
    pares["metodo_ligacao"] = "ra"
    return pares


def _chave_2024_2025(df: pd.DataFrame, coluna_inde: str) -> pd.Series:
    return (
        df["data_nasc"].dt.strftime("%Y-%m-%d").fillna("?")
        + "|" + df["genero"].fillna("?")
        + "|" + df[coluna_inde].round(2).astype(str)
    )


def _ligar_por_chave(base: pd.DataFrame, ano: int) -> pd.DataFrame:
    t = base[(base["ano"] == ano) & base["inde"].notna()].copy()
    t1 = base[(base["ano"] == ano + 1) & base["inde_ano_anterior_planilha"].notna()].copy()
    t["chave"] = _chave_2024_2025(t, "inde")
    t1["chave"] = _chave_2024_2025(t1, "inde_ano_anterior_planilha")
    unicos_t = t[~t["chave"].duplicated(keep=False)]
    unicos_t1 = t1[~t1["chave"].duplicated(keep=False)]
    pares = unicos_t.merge(unicos_t1, on="chave", suffixes=("_t", "_t1")).drop(columns="chave")
    pares["metodo_ligacao"] = "chave_nasc_genero_inde"
    return pares


def montar_pares(base: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por estudante ligado em (t, t+1), com colunas sufixadas _t e _t1."""
    anos = sorted(base["ano"].unique())
    partes = []
    for ano in anos[:-1]:
        if ano + 1 >= ANO_RENUMERACAO:
            partes.append(_ligar_por_chave(base, ano))
        else:
            partes.append(_ligar_por_ra(base, ano))
    pares = pd.concat(partes, ignore_index=True)
    pares["transicao"] = pares["ano_t"].astype(str) + "->" + pares["ano_t1"].astype(str)
    pares["nasc_confere"] = pares["data_nasc_t"].dt.year == pares["data_nasc_t1"].dt.year
    pares["genero_confere"] = pares["genero_t"] == pares["genero_t1"]
    pares["ingresso_confere"] = pares["ano_ingresso_t"] == pares["ano_ingresso_t1"]
    return pares


def resumo_ligacao(base: pd.DataFrame, pares: pd.DataFrame) -> list[dict]:
    """Taxas de ligação e de concordância por transição, para o relatório de qualidade."""
    linhas = []
    for (ano_t, ano_t1), grupo in pares.groupby(["ano_t", "ano_t1"]):
        n_t = int((base["ano"] == ano_t).sum())
        n_t1 = int((base["ano"] == ano_t1).sum())
        linhas.append({
            "transicao": f"{ano_t}->{ano_t1}",
            "metodo": grupo["metodo_ligacao"].iloc[0],
            "alunos_t": n_t,
            "alunos_t1": n_t1,
            "pares": int(len(grupo)),
            "taxa_ligacao_sobre_t": round(len(grupo) / n_t, 4),
            "nasc_confere": round(float(grupo["nasc_confere"].mean()), 4),
            "genero_confere": round(float(grupo["genero_confere"].mean()), 4),
            "ingresso_confere": round(float(grupo["ingresso_confere"].mean()), 4),
        })
    return linhas
