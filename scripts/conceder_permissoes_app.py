"""Concede ao service principal do App só o necessário no Unity Catalog (menor privilégio).

Uso:
    uv run python scripts/conceder_permissoes_app.py --perfil passos-magicos

Leitura: previsões do lote, lote de produção e tabelas de monitoramento.
Escrita: só no log de inferências. O App não lê silver nem bronze e não acessa o modelo
diretamente (consulta o endpoint, com permissão CAN_QUERY declarada no bundle).
"""

from __future__ import annotations

import argparse
import json

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

parser = argparse.ArgumentParser()
parser.add_argument("--perfil", default=None)
parser.add_argument("--app", default="radar-apoio-pedagogico")
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--warehouse", default="Serverless Starter Warehouse")
args = parser.parse_args()

w = WorkspaceClient(profile=args.perfil)
app = w.apps.get(args.app)
principal = app.service_principal_client_id
warehouse = next(x.id for x in w.warehouses.list() if x.name == args.warehouse)
c = args.catalogo
comandos = [
    f"CREATE TABLE IF NOT EXISTS {c}.pm_monitor.log_inferencias (id_chamada STRING, "
    "registrado_em TIMESTAMP, origem STRING, endpoint STRING, modelo STRING, status_http BIGINT, "
    "latencia_ms DOUBLE, registro_indice BIGINT, entrada_json STRING, probabilidade_risco DOUBLE, "
    "faixa_risco STRING, erro STRING)",
    f"GRANT USE CATALOG ON CATALOG {c} TO `{principal}`",
    f"GRANT USE SCHEMA ON SCHEMA {c}.pm_gold TO `{principal}`",
    f"GRANT USE SCHEMA ON SCHEMA {c}.pm_monitor TO `{principal}`",
    f"GRANT SELECT ON TABLE {c}.pm_gold.previsoes_lote TO `{principal}`",
    f"GRANT SELECT ON TABLE {c}.pm_gold.lote_producao TO `{principal}`",
    f"GRANT SELECT ON TABLE {c}.pm_monitor.monitoramento_execucoes TO `{principal}`",
    f"GRANT SELECT ON TABLE {c}.pm_monitor.metricas_drift TO `{principal}`",
    f"GRANT SELECT, MODIFY ON TABLE {c}.pm_monitor.log_inferencias TO `{principal}`",
]
resultados = []
for sql in comandos:
    r = w.statement_execution.execute_statement(statement=sql, warehouse_id=warehouse,
                                                wait_timeout="50s")
    ok = r.status.state == StatementState.SUCCEEDED
    resultados.append({"sql": sql.split(" TO ")[0][:90], "ok": ok,
                       "erro": None if ok else (r.status.error.message if r.status.error else "")})
print("RESULTADO_PERMISSOES=" + json.dumps({"app": args.app, "comandos": resultados},
                                           ensure_ascii=False))
