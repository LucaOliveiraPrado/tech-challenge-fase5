"""Métricas de avaliação (F6, F7) e montagem das métricas exigidas pelo quality gate.

Tudo aqui recebe rótulos e probabilidades já calculados; nenhuma função treina
modelo. O threshold é sempre escolhido com previsões fora da amostra do treino e
só depois aplicado ao teste.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    fbeta_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

KS_CAPACIDADE = (25, 50, 100)
MIN_POSITIVOS_SEGMENTO = 10


def threshold_por_custo(y: np.ndarray, p: np.ndarray, custo_fn_sobre_fp: float) -> dict:
    """Threshold de menor custo esperado: custo = FP + custo_fn_sobre_fp * FN.

    Em empate, fica o maior threshold (menos estudantes sinalizados com o mesmo custo).
    """
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    candidatos = np.unique(np.r_[p, 0.0, 1.0 + 1e-9])
    melhor = None
    for t in candidatos:
        previsto = p >= t
        fp = int((previsto & (y == 0)).sum())
        fn = int((~previsto & (y == 1)).sum())
        custo = fp + custo_fn_sobre_fp * fn
        if melhor is None or custo < melhor["custo"] or (
            custo == melhor["custo"] and t > melhor["threshold"]
        ):
            melhor = {"threshold": float(t), "custo": float(custo), "fp": fp, "fn": fn}
    return melhor


def metricas_no_threshold(y: np.ndarray, p: np.ndarray, threshold: float) -> dict:
    y = np.asarray(y).astype(int)
    previsto = (np.asarray(p) >= threshold).astype(int)
    return {
        "threshold": float(threshold),
        "sinalizados": int(previsto.sum()),
        "precisao": float(precision_score(y, previsto, zero_division=0)),
        "recall": float(recall_score(y, previsto, zero_division=0)),
        "f2": float(fbeta_score(y, previsto, beta=2, zero_division=0)),
        "vp": int(((previsto == 1) & (y == 1)).sum()),
        "fp": int(((previsto == 1) & (y == 0)).sum()),
        "fn": int(((previsto == 0) & (y == 1)).sum()),
        "vn": int(((previsto == 0) & (y == 0)).sum()),
    }


def recall_em_k(y: np.ndarray, p: np.ndarray, ks=KS_CAPACIDADE) -> dict:
    """Quantos estudantes em risco estão entre os K de maior probabilidade."""
    y = np.asarray(y).astype(int)
    ordem = np.argsort(-np.asarray(p), kind="stable")
    total = max(int(y.sum()), 1)
    saida = {}
    for k in ks:
        acertos = int(y[ordem[:k]].sum())
        saida[str(k)] = {"em_risco_no_top_k": acertos, "recall": acertos / total,
                         "precisao": acertos / min(k, len(y))}
    return saida


def metricas_ordenacao(y: np.ndarray, p: np.ndarray) -> dict:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    prevalencia = float(y.mean())
    brier = float(brier_score_loss(y, p))
    brier_ref = prevalencia * (1 - prevalencia)
    return {
        "prevalencia": prevalencia,
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else float("nan"),
        "brier": brier,
        "brier_skill_score": 1 - brier / brier_ref if brier_ref > 0 else float("nan"),
    }


def bootstrap_ic(y, p, metrica=average_precision_score, n: int = 1000, confianca: float = 0.95,
                 semente: int = 42) -> dict:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    rng = np.random.default_rng(semente)
    valores = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].sum() == 0:
            continue
        valores.append(metrica(y[idx], p[idx]))
    alfa = (1 - confianca) / 2
    return {"estimativa": float(metrica(y, p)),
            "ic_inferior": float(np.quantile(valores, alfa)),
            "ic_superior": float(np.quantile(valores, 1 - alfa))}


def bootstrap_diferenca_pareada(y, p_a, p_b, metrica=average_precision_score, n: int = 1000,
                                confianca: float = 0.95, semente: int = 42) -> dict:
    """IC da diferença metrica(a) - metrica(b) reamostrando as mesmas linhas para os dois."""
    y = np.asarray(y).astype(int)
    p_a = np.asarray(p_a, dtype=float)
    p_b = np.asarray(p_b, dtype=float)
    rng = np.random.default_rng(semente)
    difs = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].sum() == 0:
            continue
        difs.append(metrica(y[idx], p_a[idx]) - metrica(y[idx], p_b[idx]))
    alfa = (1 - confianca) / 2
    return {"diferenca": float(metrica(y, p_a) - metrica(y, p_b)),
            "ic_inferior": float(np.quantile(difs, alfa)),
            "ic_superior": float(np.quantile(difs, 1 - alfa))}


def faixa_fase(fase: pd.Series) -> pd.Series:
    """Agrupa a fase equivalente em três faixas para auditoria por segmento."""
    return pd.cut(fase.astype(float), bins=[-0.5, 2.5, 4.5, 9.5],
                  labels=["alfa_a_fase2", "fase3_e_4", "fase5_a_7"]).astype(str)


def recall_por_segmento(y, p, threshold: float, segmentos: dict[str, pd.Series],
                        min_positivos: int = MIN_POSITIVOS_SEGMENTO) -> dict:
    """Recall e precisão por grupo; grupos com poucos positivos ficam marcados, sem número."""
    y = pd.Series(np.asarray(y).astype(int))
    previsto = pd.Series((np.asarray(p) >= threshold).astype(int))
    saida = {}
    for nome, valores in segmentos.items():
        valores = pd.Series(np.asarray(valores))
        grupos = {}
        for grupo in sorted(valores.dropna().astype(str).unique()):
            m = valores.astype(str) == grupo
            positivos = int(y[m].sum())
            item = {"exemplos": int(m.sum()), "positivos": positivos}
            if positivos >= min_positivos:
                vp = int(((previsto == 1) & (y == 1) & m).sum())
                sinal = int(((previsto == 1) & m).sum())
                item["recall"] = vp / positivos
                item["precisao"] = vp / sinal if sinal else 0.0
            else:
                item["amostra_insuficiente"] = True
            grupos[grupo] = item
        saida[nome] = grupos
    return saida


def menor_recall_segmentos(por_segmento: dict) -> float | None:
    recalls = [g["recall"] for seg in por_segmento.values() for g in seg.values() if "recall" in g]
    return min(recalls) if recalls else None


def calibracao_por_faixa(y, p, n_faixas: int = 10) -> list[dict]:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    bordas = np.linspace(0, 1, n_faixas + 1)
    saida = []
    for lo, hi in zip(bordas[:-1], bordas[1:], strict=True):
        m = (p >= lo) & (p < hi) if hi < 1 else (p >= lo) & (p <= hi)
        if m.sum():
            saida.append({"faixa": f"{lo:.1f}-{hi:.1f}", "n": int(m.sum()),
                          "prob_media": float(p[m].mean()), "taxa_real": float(y[m].mean())})
    return saida


def metricas_para_gate(teste: dict, desvio_pr_auc_repeticoes: float, contrato_aprovado: bool,
                       ganho: dict | None = None) -> dict:
    """Converte as métricas do teste no dicionário que config/quality_gate.yaml (v2) espera."""
    prev = teste["ordenacao"]["prevalencia"]
    saida = {
        "pr_auc_sobre_prevalencia": teste["ordenacao"]["pr_auc"] / prev,
        "recall_threshold": teste["threshold"]["recall"],
        "precisao_sobre_prevalencia": teste["threshold"]["precisao"] / prev,
        "brier_skill_score": teste["ordenacao"]["brier_skill_score"],
        "menor_recall_segmento": teste.get("menor_recall_segmento"),
        "desvio_pr_auc_repeticoes": desvio_pr_auc_repeticoes,
        "contrato_aprovado": contrato_aprovado,
    }
    if ganho is not None:
        saida["ganho_pr_auc_sobre_melhor_baseline"] = ganho["diferenca"]
        saida["ic_inferior_ganho_pr_auc_sobre_melhor_baseline"] = ganho["ic_inferior"]
    return saida
