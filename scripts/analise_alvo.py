"""Estudo de viabilidade do alvo (Requisito 1): gera reports/analise_alvo.json.

Uso:
    uv run python scripts/analise_alvo.py "data/raw/BASE DE DADOS PEDE - DATATHON.xlsx" [saida]

Mede, por transição (t -> t+1), quantos exemplos e positivos cada alvo candidato
tem, se a definição é a mesma entre anos e quão previsível ele é por regras
simples. Nada aqui treina modelo; os números alimentam a decisão D1.
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from passos_magicos.data import ANOS, PEDRAS, carregar_abas, harmonizar
from passos_magicos.features import filtrar_populacao
from passos_magicos.ligacao import montar_pares, resumo_ligacao

warnings.filterwarnings("ignore")

# Estrutura 2022-2024: 0 (Alfa) a 7 (3o EM); 8 e 9 sao universitarios e formados.
FASE_MAX_ESCOLAR = 7
TRANSICAO_TESTE = "2024->2025"
MIN_POSITIVOS_TREINO = 100
MIN_POSITIVOS_TESTE = 40
PESOS_INDE_FASES_0_A_10 = {
    "ian": 0.1, "ida": 0.2, "ieg": 0.2, "iaa": 0.1, "ips": 0.1, "ipp": 0.1, "ipv": 0.2,
}


def cortes_pedra(base: pd.DataFrame) -> dict:
    """Menor e maior INDE observados em cada Pedra, por ano."""
    saida = {}
    for ano, g in base.dropna(subset=["inde", "pedra"]).groupby("ano"):
        faixas = g.groupby("pedra")["inde"].agg(["min", "max", "count"]).reindex(list(PEDRAS))
        saida[str(ano)] = {
            "media_inde": round(float(base.loc[base.ano == ano, "inde"].mean()), 3),
            "desvio_inde": round(float(base.loc[base.ano == ano, "inde"].std()), 3),
            "faixas": {
                p: {"min": round(float(r["min"]), 3), "max": round(float(r["max"]), 3),
                    "n": int(r["count"])}
                for p, r in faixas.iterrows() if not np.isnan(r["min"])
            },
        }
    return saida


def reconstrucao_inde(base: pd.DataFrame) -> dict:
    """INDE do ano a partir dos indicadores do mesmo ano: fórmula oficial e regressão."""
    saida = {}
    escolar = base[base["fase_equiv"] <= FASE_MAX_ESCOLAR]
    for ano, g in escolar.groupby("ano"):
        cols = [c for c in PESOS_INDE_FASES_0_A_10 if g[c].notna().mean() > 0.5]
        d = g.dropna(subset=["inde", *cols])
        x = d[cols].to_numpy()
        y = d["inde"].to_numpy()
        coef, *_ = np.linalg.lstsq(np.c_[np.ones(len(x)), x], y, rcond=None)
        pred_reg = np.c_[np.ones(len(x)), x] @ coef
        r2_reg = 1 - ((y - pred_reg) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        item = {
            "n": int(len(d)),
            "indicadores_presentes": cols,
            "r2_regressao_linear": round(float(r2_reg), 4),
            "coeficientes_regressao": {
                c: round(float(v), 3) for c, v in zip(cols, coef[1:], strict=True)
            },
        }
        if set(PESOS_INDE_FASES_0_A_10) <= set(cols):
            pred_formula = sum(d[c] * w for c, w in PESOS_INDE_FASES_0_A_10.items())
            erro = (d["inde"] - pred_formula).abs()
            item["formula_oficial_erro_medio_abs"] = round(float(erro.mean()), 4)
            item["formula_oficial_pct_erro_menor_0_01"] = round(float((erro < 0.01).mean()), 4)
        saida[str(ano)] = item
    return saida


def contar_alvo(p: pd.DataFrame, coluna: str) -> dict:
    saida = {}
    for transicao, g in p.groupby("transicao"):
        y = g[coluna].dropna()
        saida[transicao] = {
            "exemplos": int(len(y)),
            "positivos": int(y.sum()),
            "prevalencia": round(float(y.mean()), 4) if len(y) else None,
        }
    treino = [v for k, v in saida.items() if k != TRANSICAO_TESTE]
    teste = saida.get(TRANSICAO_TESTE, {"positivos": 0})
    pos_treino = sum(v["positivos"] for v in treino)
    saida["_criterio_volume"] = {
        "positivos_treino": pos_treino,
        "positivos_teste": teste["positivos"],
        "atende": bool(pos_treino >= MIN_POSITIVOS_TREINO
                       and teste["positivos"] >= MIN_POSITIVOS_TESTE),
    }
    return saida


def regra_persistencia(p: pd.DataFrame, alvo: str, regra: pd.Series) -> dict:
    """Desempenho de uma regra simples (baseline de negócio) por transição."""
    saida = {}
    for transicao, g in p.groupby("transicao"):
        y = g[alvo].astype(bool)
        r = regra.loc[g.index].astype(bool)
        vp = int((y & r).sum())
        saida[transicao] = {
            "sinalizados": int(r.sum()),
            "precisao": round(vp / r.sum(), 4) if r.sum() else None,
            "recall": round(vp / y.sum(), 4) if y.sum() else None,
            "casos_novos_no_alvo": int((y & ~r).sum()),
        }
    return saida


def atrito(base: pd.DataFrame, pares: pd.DataFrame) -> dict:
    """Proporção de estudantes de t sem par em t+1, por fase (só transições ligadas por RA)."""
    saida = {}
    for ano in ANOS[:-1]:
        t = base[(base["ano"] == ano) & (base["fase_equiv"] <= FASE_MAX_ESCOLAR)]
        ligados = set(pares.loc[pares["ano_t"] == ano, "ra_t"])
        sem_par = ~t["ra"].isin(ligados)
        saida[f"{ano}->{ano + 1}"] = {
            "alunos_t_fase_escolar": int(len(t)),
            "sem_par_em_t1": round(float(sem_par.mean()), 4),
            "por_fase": {
                str(int(f)): round(float(s.mean()), 4) for f, s in sem_par.groupby(t["fase_equiv"])
            },
        }
    return saida


def main(caminho: str, saida: str = "reports/analise_alvo.json") -> None:
    base = harmonizar(carregar_abas(caminho))
    pares = montar_pares(base)
    pop, funil = filtrar_populacao(pares)

    pop["alvo_quartzo_t1"] = (pop["pedra_t1"] == "quartzo").astype(int)
    pop["alvo_queda_pedra"] = (pop["pedra_ord_t1"] < pop["pedra_ord_t"]).astype(float)
    pop.loc[pop["pedra_ord_t"].isna(), "alvo_queda_pedra"] = np.nan
    pop["alvo_quartzo_ou_queda"] = (
        (pop["alvo_quartzo_t1"] == 1) | (pop["alvo_queda_pedra"] == 1)
    ).astype(int)
    pop["delta_inde"] = pop["inde_t1"] - pop["inde_t"]

    pv = pares.groupby("transicao")["ponto_virada_t1"].apply(lambda s: int(s.notna().sum()))
    pv_por_ano = base.groupby("ano")["ponto_virada"].apply(lambda s: int(s.notna().sum()))

    relatorio = {
        "ligacao": resumo_ligacao(base, pares),
        "funil_populacao": funil,
        "cortes_pedra_por_ano": cortes_pedra(base),
        "reconstrucao_inde_mesmo_ano": reconstrucao_inde(base),
        "alvos": {
            "H1a_quartzo_t1": contar_alvo(pop, "alvo_quartzo_t1"),
            "H1b_queda_pedra": contar_alvo(pop, "alvo_queda_pedra"),
            "H1c_quartzo_ou_queda": contar_alvo(pop, "alvo_quartzo_ou_queda"),
            "H2_ponto_virada_t1": {
                "rotulos_preenchidos_por_transicao": {k: int(v) for k, v in pv.items()},
                "rotulos_preenchidos_por_ano": {str(k): int(v) for k, v in pv_por_ano.items()},
            },
            "H3_inde_t1": {
                t: {
                    "exemplos": int(len(g)),
                    "media_inde_t1": round(float(g["inde_t1"].mean()), 3),
                    "media_delta_inde": round(float(g["delta_inde"].mean()), 3),
                    "correlacao_inde_t_t1": round(float(g["inde_t"].corr(g["inde_t1"])), 3),
                }
                for t, g in pop.groupby("transicao")
            },
        },
        "baseline_persistencia_H1a": regra_persistencia(
            pop, "alvo_quartzo_t1", pop["pedra_t"] == "quartzo"
        ),
        "transicao_pedra_t_para_t1": {
            t: pd.crosstab(g["pedra_t"], g["pedra_t1"]).reindex(
                index=list(PEDRAS), columns=list(PEDRAS), fill_value=0
            ).to_dict()
            for t, g in pop.groupby("transicao")
        },
        "atrito": atrito(base, pares),
    }

    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(relatorio, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(relatorio, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:3])
