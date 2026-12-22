"""Monitoramento de drift, qualidade e operação (F13), sem dependência de Spark.

PSI (Population Stability Index) por feature contra a referência do treino, com
faixas por quantis da referência e uma faixa própria para valores ausentes (mudança
na taxa de ausência também é drift). KS como medida complementar.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import ks_2samp

from passos_magicos.features import caminho_config

EPS = 1e-4


def carregar_limites(caminho: str | Path | None = None) -> dict:
    return yaml.safe_load(Path(caminho or caminho_config("monitoramento.yaml"))
                          .read_text(encoding="utf-8"))


def psi(referencia, atual, faixas: int = 10) -> float:
    """PSI entre duas amostras numéricas; NaN conta como uma faixa à parte."""
    ref = np.asarray(referencia, dtype=float)
    cur = np.asarray(atual, dtype=float)
    ref_ok, cur_ok = ref[~np.isnan(ref)], cur[~np.isnan(cur)]
    if len(ref_ok) == 0:
        bordas = np.array([-np.inf, np.inf])
    else:
        bordas = np.unique(np.quantile(ref_ok, np.linspace(0, 1, faixas + 1)))
        bordas[0], bordas[-1] = -np.inf, np.inf
        if len(bordas) < 2:
            bordas = np.array([-np.inf, np.inf])

    def proporcoes(valores_ok, total):
        contagem = np.histogram(valores_ok, bins=bordas)[0].astype(float)
        ausentes = total - len(valores_ok)
        return np.append(contagem, ausentes) / max(total, 1)

    p_ref = np.clip(proporcoes(ref_ok, len(ref)), EPS, None)
    p_cur = np.clip(proporcoes(cur_ok, len(cur)), EPS, None)
    return float(np.sum((p_cur - p_ref) * np.log(p_cur / p_ref)))


def status_psi(valor: float, alerta: float, acao: float) -> str:
    if valor >= acao:
        return "acao"
    if valor >= alerta:
        return "alerta"
    return "ok"


def avaliar_drift(referencia: pd.DataFrame, atual: pd.DataFrame, colunas: list[str],
                  limites: dict) -> pd.DataFrame:
    """Uma linha por feature: PSI, KS, taxas de ausência e status."""
    cfg = limites["drift_features"]
    linhas = []
    for coluna in colunas:
        ref = pd.to_numeric(referencia[coluna], errors="coerce")
        cur = pd.to_numeric(atual[coluna], errors="coerce")
        valor = psi(ref, cur, cfg["faixas"])
        ks = (ks_2samp(ref.dropna(), cur.dropna())
              if ref.notna().any() and cur.notna().any() else None)
        linhas.append({
            "feature": coluna,
            "psi": round(valor, 4),
            "ks": round(float(ks.statistic), 4) if ks else None,
            "ks_p_valor": float(ks.pvalue) if ks else None,
            "media_referencia": round(float(ref.mean()), 4) if ref.notna().any() else None,
            "media_atual": round(float(cur.mean()), 4) if cur.notna().any() else None,
            "ausentes_referencia": round(float(ref.isna().mean()), 4),
            "ausentes_atual": round(float(cur.isna().mean()), 4),
            "status": status_psi(valor, cfg["alerta"], cfg["acao"]),
        })
    return pd.DataFrame(linhas).sort_values("psi", ascending=False).reset_index(drop=True)


def drift_previsoes(p_referencia, p_atual, threshold: float, limites: dict) -> dict:
    cfg = limites["drift_previsoes"]
    valor = psi(p_referencia, p_atual, 10)
    alta_ref = float(np.mean(np.asarray(p_referencia) >= threshold))
    alta_cur = float(np.mean(np.asarray(p_atual) >= threshold))
    variacao_pp = 100 * (alta_cur - alta_ref)
    return {
        "psi_probabilidades": round(valor, 4),
        "status_psi": status_psi(valor, cfg["psi_alerta"], cfg["psi_acao"]),
        "proporcao_acima_limiar_referencia": round(alta_ref, 4),
        "proporcao_acima_limiar_atual": round(alta_cur, 4),
        "variacao_pp": round(variacao_pp, 2),
        "status_variacao": "alerta" if abs(variacao_pp) > cfg["variacao_max_faixa_alta_pp"]
        else "ok",
    }


PESOS_INDE = {"ian": 0.1, "ida": 0.2, "ieg": 0.2, "iaa": 0.1, "ips": 0.1, "ipp": 0.1, "ipv": 0.2}


def simular_drift(atual: pd.DataFrame, deslocamentos: dict[str, float]) -> pd.DataFrame:
    """Cópia com indicadores deslocados (limitados a 0 a 10), para testar os alertas.

    Se houver as colunas, o INDE é ajustado pelos pesos oficiais e a variação do INDE e a
    Pedra (cortes 6, 7 e 8) são recalculadas, para o cenário ficar coerente.
    """
    simulado = atual.copy()
    for coluna, delta in deslocamentos.items():
        simulado[coluna] = (pd.to_numeric(simulado[coluna], errors="coerce") + delta).clip(0, 10)
    if "inde" in simulado:
        ajuste = sum(PESOS_INDE.get(c, 0.0) * d for c, d in deslocamentos.items())
        simulado["inde"] = (pd.to_numeric(simulado["inde"], errors="coerce") + ajuste).clip(0, 10)
        if "pedra_ord" in simulado:
            simulado["pedra_ord"] = np.digitize(simulado["inde"], [6.0, 7.0, 8.0]).astype(float)
        if {"delta_inde", "inde_ano_anterior"} <= set(simulado.columns):
            simulado["delta_inde"] = simulado["inde"] - simulado["inde_ano_anterior"]
    return simulado


def metricas_operacionais(log: pd.DataFrame, limites: dict) -> dict:
    """Erro HTTP, latência e entradas inválidas a partir do log de inferências."""
    if log.empty:
        return {"chamadas": 0}
    cfg_op, cfg_q = limites["operacao"], limites["qualidade_entrada"]
    por_chamada = log.drop_duplicates("id_chamada")
    erro_http = float((por_chamada["status_http"] >= 400).mean())
    latencia = por_chamada["latencia_ms"].dropna()
    p95 = float(np.percentile(latencia, 95)) if len(latencia) else None
    invalidos = float(log["erro"].notna().mean())
    return {
        "chamadas": int(len(por_chamada)),
        "registros": int(len(log)),
        "por_origem": {str(k): int(v) for k, v in por_chamada["origem"].value_counts().items()},
        "taxa_erro_http": round(erro_http, 4),
        "status_erro_http": "alerta" if erro_http > cfg_op["taxa_max_erro_http"] else "ok",
        "latencia_p95_ms": round(p95, 1) if p95 is not None else None,
        "status_latencia": "alerta" if p95 and p95 > cfg_op["latencia_p95_max_ms"] else "ok",
        "taxa_registros_invalidos": round(invalidos, 4),
        "status_invalidos": "alerta" if invalidos > cfg_q["taxa_max_registros_invalidos"]
        else "ok",
    }


def alertas(drift: pd.DataFrame, previsoes: dict, cenario: str) -> list[dict]:
    saida = [
        {"cenario": cenario, "tipo": "drift_feature", "item": r.feature, "valor": r.psi,
         "severidade": r.status}
        for r in drift.itertuples() if r.status != "ok"
    ]
    if previsoes["status_psi"] != "ok":
        saida.append({"cenario": cenario, "tipo": "drift_previsoes",
                      "item": "psi_probabilidades", "valor": previsoes["psi_probabilidades"],
                      "severidade": previsoes["status_psi"]})
    if previsoes["status_variacao"] != "ok":
        saida.append({"cenario": cenario, "tipo": "drift_previsoes", "item": "variacao_pp",
                      "valor": previsoes["variacao_pp"], "severidade": "alerta"})
    return saida
