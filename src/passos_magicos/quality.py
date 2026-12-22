"""Regras de qualidade da camada silver (Requisito 2).

Severidades:
- critica: o registro vai para a quarentena e não segue para as features.
- alerta: o registro segue, a ocorrência é contada e, quando há correção
  determinística, ela é aplicada e documentada em docs/transformacoes.md.
- informativa: só entra no relatório.

O pipeline para se a quarentena passar de LIMITE_QUARENTENA das linhas.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from passos_magicos.data import INDICADORES, PEDRAS, pedra_padronizada

LIMITE_QUARENTENA = 0.05
TOLERANCIA_FAIXA = 0.01
FAIXAS = {
    **{c: (0.0, 10.0) for c in (*INDICADORES, "inde", "mat", "por", "ing")},
    "idade": (5.0, 30.0),
    "defasagem": (-8.0, 5.0),
    "fase_equiv": (0, 9),
}
PESOS_INDE = {"ian": 0.1, "ida": 0.2, "ieg": 0.2, "iaa": 0.1, "ips": 0.1, "ipp": 0.1, "ipv": 0.2}
FASE_MAX_ESCOLAR = 7


class QuarentenaExcedida(RuntimeError):
    """A proporção de registros críticos passou do limite aceito."""


@dataclass
class ResultadoQualidade:
    limpo: pd.DataFrame
    quarentena: pd.DataFrame
    relatorio: dict


def ian_esperado(defasagem: pd.Series) -> pd.Series:
    """Regra oficial (Tabela 41 do PEDE): D >= 0 -> 10; 0 > D >= -2 -> 5; D < -2 -> 2,5."""
    return pd.Series(
        np.select([defasagem >= 0, defasagem >= -2], [10.0, 5.0], default=2.5),
        index=defasagem.index,
    ).where(defasagem.notna())


def inde_pela_formula(df: pd.DataFrame) -> pd.Series:
    return sum(df[c] * w for c, w in PESOS_INDE.items())


def _por_ano(mascara: pd.Series, anos: pd.Series) -> dict[str, int]:
    return {str(a): int(v) for a, v in mascara.groupby(anos).sum().items() if v}


def _faixa_violada(df: pd.DataFrame, coluna: str, tolerancia: float) -> pd.Series:
    lo, hi = FAIXAS[coluna]
    valores = pd.to_numeric(df[coluna], errors="coerce")
    return valores.notna() & ((valores < lo - tolerancia) | (valores > hi + tolerancia))


def verificar(base: pd.DataFrame) -> ResultadoQualidade:
    """Aplica as regras na tabela harmonizada e separa limpo e quarentena."""
    df = base.copy()
    anos = df["ano"]
    regras: list[dict] = []
    motivos = pd.Series("", index=df.index)

    def registrar(nome, severidade, mascara, descricao):
        mascara = mascara.fillna(False).astype(bool)
        regras.append({
            "regra": nome,
            "severidade": severidade,
            "descricao": descricao,
            "violacoes": int(mascara.sum()),
            "por_ano": _por_ano(mascara, anos),
        })
        if severidade == "critica":
            motivos.loc[mascara] = motivos.loc[mascara] + nome + ";"

    # Críticas
    registrar("chave_duplicada", "critica", df.duplicated(["ra", "ano"], keep=False),
              "(ra, ano) deve ser único")
    registrar("tipo_ra_invalido", "critica", ~df["ra"].astype(str).str.match(r"^RA-\d+$"),
              "RA no formato RA-<número>")
    registrar("fase_fora_do_dominio", "critica",
              df["fase_equiv"].isna() | _faixa_violada(df, "fase_equiv", 0),
              "fase equivalente entre 0 e 9")
    registrar("genero_invalido", "critica", df["genero"].isna(),
              "gênero reconhecido após normalização")
    for coluna in (*INDICADORES, "inde", "mat", "por", "ing", "idade", "defasagem"):
        registrar(f"faixa_{coluna}", "critica", _faixa_violada(df, coluna, TOLERANCIA_FAIXA),
                  f"{coluna} entre {FAIXAS[coluna][0]} e {FAIXAS[coluna][1]} "
                  f"(tolerância {TOLERANCIA_FAIXA})")
    registrar("pedra_fora_do_dominio", "critica",
              df["pedra"].notna() & ~df["pedra"].isin(PEDRAS), "Pedra no domínio oficial")

    # Alertas com correção determinística
    for coluna in (*INDICADORES, "inde", "mat", "por", "ing"):
        acima = pd.to_numeric(df[coluna], errors="coerce")
        mascara = (acima > FAIXAS[coluna][1]) & (acima <= FAIXAS[coluna][1] + TOLERANCIA_FAIXA)
        if mascara.any():
            registrar(f"arredondamento_{coluna}", "alerta", mascara,
                      f"{coluna} até {TOLERANCIA_FAIXA} acima de 10, limitado a 10")
            df.loc[mascara, coluna] = FAIXAS[coluna][1]

    # Alertas de consistência (sem correção: o dado oficial é mantido)
    completo = df[list(PESOS_INDE)].notna().all(axis=1) & df["inde"].notna()
    escolar = df["fase_equiv"] <= FASE_MAX_ESCOLAR
    # Casa Mágica (Fase 11 em 2025) tem fórmula própria, com ITP e OE, que não estão na base
    casa_magica = (df["ano"] == 2025) & (df["fase_original"] == 11)
    desvio_inde = (df["inde"] - inde_pela_formula(df)).abs()
    registrar("casa_magica_formula_propria", "informativa", casa_magica,
              "Fase 11 em 2025: INDE com fórmula própria, fora da checagem de fórmula")
    registrar("inde_diverge_formula", "alerta",
              completo & escolar & ~casa_magica & (desvio_inde > 0.01),
              "INDE difere da fórmula oficial (fases 0 a 7) em mais de 0,01")
    ian_regra = ian_esperado(df["defasagem"])
    registrar("ian_diverge_defasagem", "alerta",
              df["ian"].notna() & ian_regra.notna() & (df["ian"] != ian_regra),
              "IAN difere da regra oficial a partir da defasagem")
    registrar("inde_ausente", "alerta", df["inde"].isna(), "INDE do ano não informado")

    # Informativas
    nulos = {
        str(a): {c: round(float(g[c].isna().mean()), 4) for c in df.columns if g[c].isna().any()}
        for a, g in df.groupby("ano")
    }
    pedras = {
        str(a): {p: int(n) for p, n in g["pedra"].value_counts().items()}
        for a, g in df.groupby("ano")
    }

    critico = motivos != ""
    quarentena = df[critico].assign(motivo=motivos[critico].str.rstrip(";"))
    limpo = df[~critico].copy()
    taxa = float(critico.mean())
    relatorio = {
        "linhas_entrada": int(len(df)),
        "linhas_limpas": int(len(limpo)),
        "linhas_quarentena": int(critico.sum()),
        "taxa_quarentena": round(taxa, 4),
        "limite_quarentena": LIMITE_QUARENTENA,
        "aprovado": taxa <= LIMITE_QUARENTENA,
        "regras": regras,
        "nulos_por_ano": nulos,
        "distribuicao_pedra_por_ano": pedras,
    }
    return ResultadoQualidade(limpo=limpo, quarentena=quarentena, relatorio=relatorio)


def exigir_aprovacao(resultado: ResultadoQualidade) -> ResultadoQualidade:
    if not resultado.relatorio["aprovado"]:
        raise QuarentenaExcedida(
            f"quarentena de {resultado.relatorio['taxa_quarentena']:.1%} "
            f"acima do limite de {LIMITE_QUARENTENA:.0%}"
        )
    return resultado


def anomalias_brutas(abas: dict[int, pd.DataFrame]) -> dict:
    """Contagens de problemas que a harmonização corrige, medidos na aba original."""
    saida: dict[str, dict] = {}
    for ano, df in abas.items():
        item = {}
        for col in df.columns:
            nome = str(col).strip().lower()
            if nome.startswith("idade"):
                item["idade_gravada_como_data"] = int(
                    df[col].map(lambda v: isinstance(v, (pd.Timestamp, np.datetime64))
                                or hasattr(v, "year")).sum()
                )
            if nome in (f"pedra {ano}", f"pedra {str(ano)[2:]}") and df[col].notna().any():
                item["pedra_fora_do_dominio_original"] = {
                    str(v): int(n) for v, n in df[col].value_counts().items()
                    if pedra_padronizada(v) is None
                }
            if nome in (f"inde {ano}", f"inde {str(ano)[2:]}") and df[col].notna().any():
                texto = pd.to_numeric(df[col], errors="coerce").isna() & df[col].notna()
                item["inde_nao_numerico"] = int(texto.sum())
        saida[str(ano)] = item
    return saida
