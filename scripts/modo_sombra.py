"""Aplica a decisão do run oficial (D16): versão servida em modo sombra, sem champion.

Uso:
    uv run python scripts/modo_sombra.py --perfil passos-magicos --versao 1

Lê reports/relatorio_oficial.json. A versão informada deve ser o mesmo modelo que a
B2 avaliada no run oficial (mesma versão Delta, threshold e PR-AUC de validação); o
script confere isso antes de marcar. Resultado:
- tags na versão do Unity Catalog: gate_status=reprovado, critérios reprovados, modo=sombra;
- alias "sombra" apontando para a versão; nenhum alias "champion";
- tags no endpoint indicando que ele serve uma versão não aprovada, só para demonstração.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointTag
from mlflow.tracking import MlflowClient

parser = argparse.ArgumentParser()
parser.add_argument("--perfil", default=None)
parser.add_argument("--versao", required=True)
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
parser.add_argument("--endpoint", default="radar-apoio-pedagogico")
parser.add_argument("--relatorio", default="reports/relatorio_oficial.json")
args = parser.parse_args()

if args.perfil:
    os.environ.setdefault("MLFLOW_TRACKING_URI", f"databricks://{args.perfil}")
    os.environ.setdefault("MLFLOW_REGISTRY_URI", f"databricks-uc://{args.perfil}")
oficial = json.loads(Path(args.relatorio).read_text(encoding="utf-8"))
b2 = oficial["teste"]["B2_logistica"]
cliente = MlflowClient()
versao = cliente.get_model_version(args.modelo, args.versao)
run = cliente.get_run(versao.run_id)

equivalente = (
    run.data.tags.get("versao_dados_delta") == str(oficial["versao_dados_delta"])
    and abs(run.data.metrics["threshold"] - b2["threshold_escolhido"]["threshold"]) < 1e-9
    and abs(run.data.metrics["cv_pr_auc_media"] - oficial["cv"]["B2_logistica"]["pr_auc_media"])
    < 1e-9
)
if not equivalente:
    raise SystemExit("a versão informada não é o mesmo modelo que a B2 avaliada no run oficial")

reprovados = oficial["decisao_gate"]["baseline_logistico"]["reprovados"]
tags = {
    "gate_status": "reprovado",
    "versao_gate": str(oficial["versao_gate"]),
    "criterios_reprovados": ",".join(reprovados),
    "run_oficial": oficial["run_oficial"],
    "modo": "sombra",
    "equivalente_a": ("B2_logistica do run oficial (mesma versão Delta, threshold e PR-AUC "
                      "de validação)"),
}
for chave, valor in tags.items():
    cliente.set_model_version_tag(args.modelo, args.versao, chave, valor)
cliente.update_model_version(args.modelo, args.versao, description=(
    f"Regressão logística (B2). Avaliada no run oficial {oficial['run_oficial']} com o teste "
    f"fora do tempo: PR-AUC {b2['ordenacao']['pr_auc']:.3f}; reprovada no gate "
    f"v{oficial['versao_gate']} pelos critérios {', '.join(reprovados)}. Servida em modo sombra: "
    "uso demonstrativo, previsões registradas para monitoramento, sem uso operacional."))
cliente.set_registered_model_alias(args.modelo, "sombra", args.versao)

w = WorkspaceClient(profile=args.perfil)
w.serving_endpoints.patch(name=args.endpoint, add_tags=[
    EndpointTag(key="status", value="sombra-nao-aprovado-pelo-gate"),
    EndpointTag(key="versao_servida", value=str(args.versao)),
])
print("RESULTADO_SOMBRA=" + json.dumps({"modelo": args.modelo, "versao": args.versao,
                                        "alias": "sombra", "tags": tags,
                                        "endpoint": args.endpoint}, ensure_ascii=False))
