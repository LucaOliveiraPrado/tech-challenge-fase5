"""Cria ou atualiza o endpoint de Model Serving com uma versão do modelo (F11).

Uso:
    uv run python scripts/deploy_endpoint.py --perfil passos-magicos --versao 1
    uv run python scripts/deploy_endpoint.py --perfil passos-magicos --alias champion

CPU, tamanho Small e scale-to-zero (compatível com o Free Edition). Trocar a
versão servida é o mesmo comando com outra versão ou alias, o que também serve
de rollback.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import timedelta

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.serving import (
    EndpointCoreConfigInput,
    EndpointTag,
    ServedEntityInput,
)

parser = argparse.ArgumentParser()
parser.add_argument("--perfil", default=None, help="perfil do Databricks CLI")
parser.add_argument("--endpoint", default="radar-apoio-pedagogico")
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
grupo = parser.add_mutually_exclusive_group(required=True)
grupo.add_argument("--versao")
grupo.add_argument("--alias")
args = parser.parse_args()

w = WorkspaceClient(profile=args.perfil)
versao = args.versao or w.model_versions.get_by_alias(
    full_name=args.modelo, alias=args.alias
).version
entidade = ServedEntityInput(
    name="risco-quartzo-t1",
    entity_name=args.modelo,
    entity_version=str(versao),
    workload_size="Small",
    scale_to_zero_enabled=True,
)

inicio = time.time()
try:
    w.serving_endpoints.get(args.endpoint)
    existe = True
except NotFound:
    existe = False

espera = timedelta(minutes=45)
if existe:
    endpoint = w.serving_endpoints.update_config_and_wait(
        name=args.endpoint, served_entities=[entidade], timeout=espera
    )
else:
    endpoint = w.serving_endpoints.create_and_wait(
        name=args.endpoint,
        config=EndpointCoreConfigInput(name=args.endpoint, served_entities=[entidade]),
        tags=[EndpointTag(key="projeto", value="passos-magicos"),
              EndpointTag(key="uso", value="sinal-de-apoio-pedagogico")],
        timeout=espera,
    )

servidos = [(e.entity_name, e.entity_version) for e in (endpoint.config.served_entities or [])]
print("RESULTADO_DEPLOY=" + json.dumps({
    "endpoint": endpoint.name,
    "acao": "atualizado" if existe else "criado",
    "estado": str(endpoint.state.ready.value if endpoint.state and endpoint.state.ready else None),
    "versoes_servidas": servidos,
    "minutos": round((time.time() - inicio) / 60, 1),
}, ensure_ascii=False))
