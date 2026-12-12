"""Leitura e harmonização da base PEDE (abas 2022 a 2025) em formato aluno-ano.

Cada aba tem nomes, tipos e categorias diferentes. Este módulo devolve uma tabela
longa com uma linha por (ra, ano) e colunas padronizadas. Colunas com dados
pessoais ou texto livre (nome, avaliadores, escola, destaques) são descartadas
aqui e nunca chegam às camadas seguintes.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ANOS = (2022, 2023, 2024, 2025)
INDICADORES = ("iaa", "ieg", "ips", "ipp", "ida", "ipv", "ian")
PEDRAS = ("quartzo", "agata", "ametista", "topazio")
PEDRA_ORDINAL = {p: i for i, p in enumerate(PEDRAS)}

# Correspondência oficial Fase 2025 -> fase equivalente na estrutura 2022-2024
# (documento "PEDE: Pontos importantes 2025", tabela Fase 2024 x Fase 2025).
FASE_2025_PARA_ANTIGA = {
    0: 0, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 5,
    8: 6, 9: 6, 10: 7, 11: 7, 12: 8, 13: 9,
}

# Colunas descartadas na entrada: identificação direta, nomes de pessoas, texto livre
# e campos que só existem em um ano. Testadas em tests/test_data.py.
PADROES_DESCARTADOS = (
    r"^nome",
    r"^avaliador",
    r"^escola$",
    r"^destaque",
    r"^rec ",
    r"^turma$",
    r"^cg$",
    r"^cf$",
    r"^ct$",
    r"^ativo",
)

COLUNAS_SAIDA = [
    "ra", "ano", "fase_original", "fase_equiv", "idade", "genero", "ano_ingresso",
    "anos_no_programa", "instituicao", "inde", "pedra", "pedra_ord",
    *INDICADORES, "mat", "por", "ing", "defasagem", "n_avaliacoes",
    "ponto_virada", "data_nasc", "inde_ano_anterior_planilha", "pedra_ano_anterior_planilha",
]


def normalizar_texto(valor: object) -> str | None:
    """Minúsculas, sem acento e sem espaços repetidos. None para vazio."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return None
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", texto).strip().lower()
    return texto or None


def nome_coluna_bronze(coluna: object) -> str:
    """Nome aceito pelo Delta: 'Instituição de ensino' -> 'instituicao_de_ensino'."""
    texto = normalizar_texto(coluna) or "coluna"
    return re.sub(r"[^a-z0-9]+", "_", texto).strip("_")


def _mapa_colunas(df: pd.DataFrame) -> dict[str, str]:
    # Aceita os nomes originais da planilha e os nomes da camada bronze (com "_").
    return {normalizar_texto(str(c).replace("_", " ")): c for c in df.columns}


def _coluna(df: pd.DataFrame, *candidatos: str) -> pd.Series:
    """Primeira coluna existente e não totalmente vazia entre os candidatos."""
    mapa = _mapa_colunas(df)
    for cand in candidatos:
        original = mapa.get(normalizar_texto(cand))
        if original is not None and df[original].notna().any():
            return df[original]
    return pd.Series(np.nan, index=df.index)


def pedra_padronizada(valor: object) -> str | None:
    texto = normalizar_texto(valor)
    return texto if texto in PEDRAS else None


def genero_padronizado(valor: object) -> str | None:
    texto = normalizar_texto(valor)
    if texto in ("menina", "feminino"):
        return "feminino"
    if texto in ("menino", "masculino"):
        return "masculino"
    return None


def instituicao_padronizada(valor: object) -> str | None:
    texto = normalizar_texto(valor)
    if texto is None:
        return None
    if "publica" in texto:
        return "publica"
    if "apadrinhamento" in texto:
        return "privada_apadrinhamento"
    if "bolsa 100" in texto or "empresa parceira" in texto:
        return "privada_bolsa_parceria"
    if "concluiu" in texto or "formado" in texto:
        return "concluiu_ensino_medio"
    if texto.startswith("privada") or texto in ("rede decisao", "escola jp ii"):
        return "privada"
    return "outra"


def fase_original(valor: object) -> int | None:
    """Número da fase como gravado na aba: 'ALFA' -> 0, 'FASE 3' -> 3, '7E' -> 7."""
    texto = normalizar_texto(valor)
    if texto is None:
        return None
    if texto.startswith("alfa"):
        return 0
    achado = re.search(r"\d+", texto)
    return int(achado.group()) if achado else None


def fase_equivalente(fase: int | None, ano: int) -> int | None:
    """Fase na estrutura 2022-2024, comparável entre anos."""
    if fase is None or pd.isna(fase):
        return None
    if ano >= 2025:
        return FASE_2025_PARA_ANTIGA.get(int(fase))
    return int(fase)


def idade_corrigida(valor: object) -> float:
    """Na aba 2023 algumas idades foram gravadas como data do Excel (1900-01-08 = 8)."""
    if isinstance(valor, str) and valor.startswith("1900-"):  # mesma data, vinda da bronze
        valor = pd.Timestamp(valor)
    if isinstance(valor, (datetime, pd.Timestamp)):
        return float((pd.Timestamp(valor) - pd.Timestamp("1899-12-31")).days)
    return pd.to_numeric(valor, errors="coerce")


def _data_nascimento(df: pd.DataFrame, ano: int) -> pd.Series:
    bruto = _coluna(df, "Data de Nasc")
    if bruto.notna().any():
        return pd.to_datetime(bruto, errors="coerce", format="mixed")
    # 2022 só tem o ano de nascimento
    ano_nasc = pd.to_numeric(_coluna(df, "Ano nasc"), errors="coerce")
    return pd.to_datetime(ano_nasc.astype("Int64").astype(str) + "-07-01", errors="coerce")


def _sim_nao(valor: object) -> float:
    texto = normalizar_texto(valor)
    if texto == "sim":
        return 1.0
    if texto == "nao":
        return 0.0
    return np.nan


def colunas_descartadas(colunas: list[str]) -> list[str]:
    return [
        c for c in colunas
        if any(re.search(p, normalizar_texto(c) or "") for p in PADROES_DESCARTADOS)
    ]


def harmonizar_ano(df: pd.DataFrame, ano: int) -> pd.DataFrame:
    """Converte uma aba PEDE para o esquema padrão aluno-ano."""
    yy = str(ano)[2:]
    ant, ant_yy = ano - 1, str(ano - 1)[2:]
    out = pd.DataFrame(index=df.index)
    out["ra"] = _coluna(df, "RA").astype(str).str.strip()
    out["ano"] = ano
    out["fase_original"] = _coluna(df, "Fase").map(fase_original).astype("Int64")
    out["fase_equiv"] = [fase_equivalente(f, ano) for f in out["fase_original"]]
    out["fase_equiv"] = out["fase_equiv"].astype("Int64")
    out["idade"] = _coluna(df, f"Idade {yy}", "Idade").map(idade_corrigida)
    out["genero"] = _coluna(df, "Gênero").map(genero_padronizado)
    out["ano_ingresso"] = pd.to_numeric(_coluna(df, "Ano ingresso"), errors="coerce")
    out["anos_no_programa"] = ano - out["ano_ingresso"]
    out["instituicao"] = _coluna(df, "Instituição de ensino").map(instituicao_padronizada)
    out["inde"] = pd.to_numeric(_coluna(df, f"INDE {ano}", f"INDE {yy}"), errors="coerce")
    out["pedra"] = _coluna(df, f"Pedra {ano}", f"Pedra {yy}").map(pedra_padronizada)
    out["pedra_ord"] = out["pedra"].map(PEDRA_ORDINAL)
    for ind in INDICADORES:
        out[ind] = pd.to_numeric(_coluna(df, ind.upper()), errors="coerce")
    out["mat"] = pd.to_numeric(_coluna(df, "Mat", "Matem"), errors="coerce")
    out["por"] = pd.to_numeric(_coluna(df, "Por", "Portug"), errors="coerce")
    out["ing"] = pd.to_numeric(_coluna(df, "Ing", "Inglês"), errors="coerce")
    out["defasagem"] = pd.to_numeric(_coluna(df, "Defasagem", "Defas"), errors="coerce")
    out["n_avaliacoes"] = pd.to_numeric(_coluna(df, "Nº Av"), errors="coerce")
    out["ponto_virada"] = _coluna(df, "Atingiu PV").map(_sim_nao)
    out["data_nasc"] = _data_nascimento(df, ano)
    out["inde_ano_anterior_planilha"] = pd.to_numeric(
        _coluna(df, f"INDE {ant}", f"INDE {ant_yy}"), errors="coerce"
    )
    out["pedra_ano_anterior_planilha"] = _coluna(df, f"Pedra {ant}", f"Pedra {ant_yy}").map(
        pedra_padronizada
    )
    return out[COLUNAS_SAIDA].reset_index(drop=True)


def carregar_abas(caminho: str | Path) -> dict[int, pd.DataFrame]:
    return {ano: pd.read_excel(caminho, sheet_name=f"PEDE{ano}") for ano in ANOS}


# Na bronze já não entram nomes de pessoas (minimização na ingestão).
PADROES_FORA_DA_BRONZE = (r"^nome", r"^avaliador")


def aba_para_bronze(df: pd.DataFrame) -> pd.DataFrame:
    """Cópia fiel da aba como texto, com nomes de coluna aceitos pelo Delta.

    Valores ausentes viram None; colunas com nomes de pessoas são descartadas.
    """
    manter = [
        c for c in df.columns
        if not any(re.search(p, normalizar_texto(c) or "") for p in PADROES_FORA_DA_BRONZE)
    ]
    saida = pd.DataFrame(index=df.index)
    usados: set[str] = set()
    for coluna in manter:
        nome = nome_coluna_bronze(coluna)
        while nome in usados:
            nome += "_dup"
        usados.add(nome)
        saida[nome] = [None if pd.isna(v) else str(v) for v in df[coluna]]
    return saida.reset_index(drop=True)


def harmonizar(abas: dict[int, pd.DataFrame]) -> pd.DataFrame:
    partes = [harmonizar_ano(df, ano) for ano, df in sorted(abas.items())]
    return pd.concat(partes, ignore_index=True)
