"""Base de modelagem: features do ano t e alvo do ano t+1 (F4).

O mesmo pré-processador é salvo dentro do modelo registrado, então o serving
aplica exatamente a transformação usada no treino.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from passos_magicos.data import PEDRA_ORDINAL


def caminho_config(nome: str) -> Path:
    """config/ dentro do pacote instalado (wheel) ou na raiz do repositório (desenvolvimento)."""
    aqui = Path(__file__).resolve()
    for base in (aqui.parent / "config", aqui.parents[2] / "config"):
        if (base / nome).exists():
            return base / nome
    raise FileNotFoundError(f"config/{nome} não encontrado")


CONFIG_PADRAO = caminho_config("features.yaml")
FASE_MAX_ESCOLAR = 7
SEMENTE = 42


class FeatureProibida(ValueError):
    """Uma coluna proibida (futuro, identificador ou sensível) entrou nas features."""


@dataclass(frozen=True)
class ConfigFeatures:
    versao: int
    alvo: str
    grupo: str
    transicao_teste: str
    numericas: list[str]
    binarias: list[str]
    proibidas: list[str]
    auditoria: list[str] = field(default_factory=list)

    @property
    def colunas(self) -> list[str]:
        return [*self.numericas, *self.binarias]


def carregar_config(caminho: str | Path = CONFIG_PADRAO) -> ConfigFeatures:
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8"))
    cfg = ConfigFeatures(**dados)
    validar_features(cfg.colunas, cfg)
    return cfg


def validar_features(colunas: list[str], cfg: ConfigFeatures) -> None:
    proibidas = [
        c for c in colunas if any(re.search(p, c) for p in cfg.proibidas)
    ]
    if proibidas:
        raise FeatureProibida(f"colunas proibidas nas features: {proibidas}")


def filtrar_populacao(pares: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Estudantes em fase escolar em t, com INDE em t, rótulo em t+1 e ligação consistente."""
    etapas = {"pares_ligados": int(len(pares))}
    p = pares[pares["nasc_confere"] & pares["genero_confere"]]
    etapas["apos_checar_nascimento_e_genero"] = int(len(p))
    p = p[p["fase_equiv_t"] <= FASE_MAX_ESCOLAR]
    etapas["apos_restringir_fase_escolar_em_t"] = int(len(p))
    p = p[p["inde_t"].notna()]
    etapas["apos_exigir_inde_em_t"] = int(len(p))
    p = p[p["pedra_t1"].notna()]
    etapas["apos_exigir_pedra_em_t1"] = int(len(p))
    return p.copy(), etapas


def features_do_ano(linhas: pd.DataFrame, sufixo: str = "") -> pd.DataFrame:
    """Calcula as features a partir das colunas de um ano (sufixo "_t" nos pares, "" no lote).

    Usada no treino (pares) e na inferência em lote (um ano só), para garantir a
    mesma lógica nos dois caminhos.
    """
    def col(nome: str) -> pd.Series:
        return linhas[f"{nome}{sufixo}"]

    out = pd.DataFrame(index=linhas.index)
    for nome in ("iaa", "ieg", "ips", "ipp", "ida", "ipv", "ian", "inde", "pedra_ord",
                 "mat", "por", "ing", "defasagem", "fase_equiv", "idade", "anos_no_programa"):
        out[nome] = pd.to_numeric(col(nome), errors="coerce").astype(float)
    out["inde_ano_anterior"] = pd.to_numeric(col("inde_ano_anterior_planilha"), errors="coerce")
    out["pedra_ano_anterior_ord"] = col("pedra_ano_anterior_planilha").map(PEDRA_ORDINAL)
    out["delta_inde"] = out["inde"] - out["inde_ano_anterior"]
    out["escola_publica"] = (col("instituicao") == "publica").astype(float)
    out.loc[col("instituicao").isna(), "escola_publica"] = np.nan
    out["tem_historico"] = (
        out["inde_ano_anterior"].notna() | out["pedra_ano_anterior_ord"].notna()
    ).astype(float)
    return out


def montar_base_modelagem(pares: pd.DataFrame, cfg: ConfigFeatures) -> tuple[pd.DataFrame, dict]:
    """Uma linha por par (t, t+1): identificação, auditoria, features e alvo."""
    pop, funil = filtrar_populacao(pares)
    feats = features_do_ano(pop, sufixo="_t")[cfg.colunas]
    base = pd.concat(
        [
            pop[["ra_t", "ano_t", "transicao"]],
            pop[[f"{c}_t" for c in cfg.auditoria]].rename(columns=lambda c: c[:-2]).add_prefix(
                "auditoria_"
            ),
            feats,
        ],
        axis=1,
    )
    base[cfg.alvo] = (pop["pedra_t1"] == "quartzo").astype(int)
    validar_features(list(feats.columns), cfg)
    return base.reset_index(drop=True), funil


def separar_treino_teste(
    base: pd.DataFrame, cfg: ConfigFeatures
) -> tuple[pd.DataFrame, pd.DataFrame]:
    teste = base["transicao"] == cfg.transicao_teste
    return base[~teste].reset_index(drop=True), base[teste].reset_index(drop=True)


def folds_agrupados(treino: pd.DataFrame, cfg: ConfigFeatures, n_folds: int = 5,
                    semente: int = SEMENTE):
    """Folds estratificados pelo alvo e agrupados por estudante."""
    cv = StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=semente)
    return list(cv.split(treino[cfg.colunas], treino[cfg.alvo], groups=treino[cfg.grupo]))


def construir_preprocessador(cfg: ConfigFeatures, tipo: str = "linear") -> ColumnTransformer:
    """'linear': imputação pela mediana + flag de ausência + escala.
    'arvore': mantém NaN (LightGBM e árvores do scikit-learn tratam ausência nativamente).
    """
    if tipo == "linear":
        numerico = Pipeline([
            ("imputar", SimpleImputer(strategy="median", add_indicator=True)),
            ("escalar", StandardScaler()),
        ])
        binario = SimpleImputer(strategy="most_frequent")
    elif tipo == "arvore":
        numerico = "passthrough"
        binario = "passthrough"
    else:
        raise ValueError(f"tipo de pré-processador desconhecido: {tipo}")
    return ColumnTransformer(
        [("numericas", numerico, cfg.numericas), ("binarias", binario, cfg.binarias)],
        remainder="drop",
        verbose_feature_names_out=False,
    )
