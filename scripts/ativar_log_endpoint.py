"""Ativa o registro automático de requisições do endpoint em tabela Delta (AI Gateway).

Uso:
    uv run python scripts/ativar_log_endpoint.py --perfil passos-magicos

Cada chamada ao endpoint vira uma linha em workspace.pm_monitor.radar_payload, com
entrada, saída, status HTTP, latência e horário. Se o Free Edition não liberar o
recurso, o script informa e o registro fica a cargo do App e do cliente (plano B).
"""

from __future__ import annotations

import argparse
import json

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (
    AiGatewayInferenceTableConfig,
    AiGatewayUsageTrackingConfig,
)

parser = argparse.ArgumentParser()
parser.add_argument("--perfil", default=None)
parser.add_argument("--endpoint", default="radar-apoio-pedagogico")
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--schema", default="pm_monitor")
parser.add_argument("--prefixo", default="radar")
args = parser.parse_args()

w = WorkspaceClient(profile=args.perfil)
try:
    resposta = w.serving_endpoints.put_ai_gateway(
        name=args.endpoint,
        inference_table_config=AiGatewayInferenceTableConfig(
            catalog_name=args.catalogo, schema_name=args.schema,
            table_name_prefix=args.prefixo, enabled=True,
        ),
        usage_tracking_config=AiGatewayUsageTrackingConfig(enabled=True),
    )
    print("RESULTADO_LOG_ENDPOINT=" + json.dumps({
        "status": "ativado",
        "tabela": f"{args.catalogo}.{args.schema}.{args.prefixo}_payload",
        "config": resposta.as_dict() if resposta else None,
    }, ensure_ascii=False))
except Exception as erro:  # noqa: BLE001
    print("RESULTADO_LOG_ENDPOINT=" + json.dumps({
        "status": "indisponivel", "erro": f"{type(erro).__name__}: {erro}"[:500],
    }, ensure_ascii=False))
