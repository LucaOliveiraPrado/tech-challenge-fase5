"""Exporta das tabelas Delta os números usados na documentação (só agregados, sem RA).

Uso:
    uv run python scripts/exportar_evidencias.py --perfil passos-magicos \
        --saida reports/operacao.json

Lê pm_gold.previsoes_lote, pm_monitor.monitoramento_execucoes, pm_monitor.alertas e
pm_monitor.log_inferencias pelo SQL warehouse.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from databricks.sdk import WorkspaceClient

parser = argparse.ArgumentParser()
parser.add_argument("--perfil", default=None)
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--warehouse", default="Serverless Starter Warehouse")
parser.add_argument("--saida", default=None)
args = parser.parse_args()

w = WorkspaceClient(profile=args.perfil)
wh = next(x.id for x in w.warehouses.list() if x.name == args.warehouse)
c = args.catalogo


def consultar(sql: str) -> list[dict]:
    r = w.statement_execution.execute_statement(statement=sql, warehouse_id=wh, wait_timeout="50s")
    if not r.result or not r.manifest:
        return []
    colunas = [col.name for col in r.manifest.schema.columns]
    return [dict(zip(colunas, linha, strict=True)) for linha in (r.result.data_array or [])]


lote = consultar(
    f"SELECT versao_modelo, alias, gate_status, modo, faixa_risco, COUNT(*) AS estudantes, "
    f"ROUND(AVG(probabilidade_risco), 4) AS prob_media FROM {c}.pm_gold.previsoes_lote "
    f"GROUP BY ALL ORDER BY faixa_risco")
monitor = consultar(f"SELECT execucao_ts, resumo_json FROM {c}.pm_monitor.monitoramento_execucoes "
                    f"ORDER BY execucao_ts DESC LIMIT 1")
alertas = consultar(f"SELECT cenario, severidade, COUNT(*) AS alertas FROM {c}.pm_monitor.alertas "
                    f"WHERE execucao_ts = (SELECT MAX(execucao_ts) FROM {c}.pm_monitor.alertas) "
                    f"GROUP BY ALL ORDER BY cenario, severidade")
drift = consultar(
    f"SELECT cenario, feature, psi, ks, media_referencia, media_atual, ausentes_referencia, "
    f"ausentes_atual, status FROM {c}.pm_monitor.metricas_drift WHERE execucao_ts = "
    f"(SELECT MAX(execucao_ts) FROM {c}.pm_monitor.metricas_drift) ORDER BY cenario, psi DESC")
log = consultar(
    f"SELECT origem, COUNT(DISTINCT id_chamada) AS chamadas, COUNT(*) AS registros, "
    f"SUM(CASE WHEN status_http >= 400 THEN 1 ELSE 0 END) AS registros_http_erro, "
    f"SUM(CASE WHEN erro IS NOT NULL THEN 1 ELSE 0 END) AS registros_com_erro, "
    f"ROUND(PERCENTILE(latencia_ms, 0.5)) AS latencia_mediana_ms "
    f"FROM {c}.pm_monitor.log_inferencias GROUP BY origem ORDER BY origem")
# Chamadas do App, uma a uma (entradas sintéticas; sem a entrada completa no relatório).
chamadas_app = consultar(
    f"SELECT registrado_em, status_http, ROUND(latencia_ms) AS latencia_ms, "
    f"ROUND(probabilidade_risco, 4) AS probabilidade_risco, faixa_risco, erro "
    f"FROM {c}.pm_monitor.log_inferencias WHERE origem = 'app' ORDER BY registrado_em")

relatorio = {
    "lote": lote,
    "monitoramento": {"execucao_ts": monitor[0]["execucao_ts"],
                      "resumo": json.loads(monitor[0]["resumo_json"])} if monitor else None,
    "alertas_ultima_execucao": alertas,
    "drift_ultima_execucao": drift,
    "log_inferencias": log,
    "chamadas_app": chamadas_app,
}
texto = json.dumps(relatorio, ensure_ascii=False, indent=2)
print(texto[:3000])
if args.saida:
    Path(args.saida).write_text(texto, encoding="utf-8")
