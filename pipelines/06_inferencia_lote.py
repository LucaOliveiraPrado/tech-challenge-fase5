"""Tarefa 6: inferência em lote do último ano, em modo sombra (F11, D16).

Carrega a versão pelo alias (padrão: "sombra") do Unity Catalog e aplica o MESMO
wrapper do endpoint (validação, features, faixa e fatores) aos estudantes do
pm_gold.lote_producao. Grava pm_gold.previsoes_lote (com RA, tabela interna) e o
log em pm_monitor.log_inferencias (sem RA). As previsões ficam marcadas com o
status do gate: não são usadas operacionalmente enquanto não houver versão aprovada.
"""

import argparse
import json
import time
import uuid
from datetime import UTC, datetime

import mlflow
import numpy as np
import pandas as pd
from mlflow.tracking import MlflowClient

from passos_magicos import lakehouse as lh
from passos_magicos.log_inferencias import COLUNAS_LOG, SQL_CRIAR_TABELA, TABELA_PADRAO
from passos_magicos.predict import CONTRATO_ENTRADA

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
parser.add_argument("--alias", default="sombra")
args = parser.parse_args()
cat = args.catalogo

mlflow.set_registry_uri("databricks-uc")
versao = MlflowClient(registry_uri="databricks-uc").get_model_version_by_alias(args.modelo,
                                                                               args.alias)
uri = f"models:/{args.modelo}@{args.alias}"
modelo = mlflow.pyfunc.load_model(uri)

lote = lh.ler(f"{cat}.pm_gold.lote_producao")
entrada = lote[list(CONTRATO_ENTRADA)]
inicio = time.perf_counter()
saida = modelo.predict(entrada)
latencia_ms = (time.perf_counter() - inicio) * 1000
agora = datetime.now(UTC).replace(tzinfo=None)

previsoes = pd.concat([lote[["ra", "ano_referencia"]].reset_index(drop=True),
                       saida.reset_index(drop=True)], axis=1)
previsoes["probabilidade_risco"] = pd.to_numeric(previsoes["probabilidade_risco"])
previsoes["acima_do_limiar"] = previsoes["acima_do_limiar"].astype("boolean")
previsoes["versao_modelo"] = str(versao.version)
previsoes["alias"] = args.alias
previsoes["gate_status"] = versao.tags.get("gate_status", "desconhecido")
previsoes["modo"] = versao.tags.get("modo", "producao")
previsoes["executado_em"] = agora
v_prev = lh.gravar(previsoes, f"{cat}.pm_gold.previsoes_lote", comentario=(
    f"Previsões do lote ({args.alias}, versão {versao.version}, gate "
    f"{versao.tags.get('gate_status', '?')}): sinal de apoio, sem uso operacional se reprovado"))

registros = entrada.replace({np.nan: None}).to_dict(orient="records")
id_chamada = str(uuid.uuid4())
log = pd.DataFrame([{
    "id_chamada": id_chamada, "registrado_em": agora, "origem": "lote",
    "endpoint": uri, "modelo": saida.at[i, "modelo"], "status_http": 200,
    "latencia_ms": latencia_ms, "registro_indice": i,
    "entrada_json": json.dumps(registros[i], ensure_ascii=False),
    "probabilidade_risco": saida.at[i, "probabilidade_risco"],
    "faixa_risco": saida.at[i, "faixa_risco"], "erro": saida.at[i, "erro"],
} for i in range(len(saida))], columns=COLUNAS_LOG)
log["probabilidade_risco"] = pd.to_numeric(log["probabilidade_risco"])
log["status_http"] = log["status_http"].astype("int64")
log["registro_indice"] = log["registro_indice"].astype("int64")
lh.sessao().sql(SQL_CRIAR_TABELA.format(tabela=TABELA_PADRAO.replace("workspace", cat, 1)))
lh.gravar(log, TABELA_PADRAO.replace("workspace", cat, 1), modo="append")

validas = previsoes[previsoes["erro"].isna()]
print("RESULTADO_LOTE=" + json.dumps({
    "modelo": uri, "versao": str(versao.version), "gate_status": previsoes["gate_status"].iat[0],
    "modo": previsoes["modo"].iat[0], "estudantes": int(len(previsoes)),
    "com_erro_de_validacao": int(previsoes["erro"].notna().sum()),
    "por_faixa": {str(k): int(v) for k, v in validas["faixa_risco"].value_counts().items()},
    "acima_do_limiar": int(validas["acima_do_limiar"].sum()),
    "probabilidade_media": round(float(validas["probabilidade_risco"].mean()), 4),
    "latencia_lote_ms": round(latencia_ms, 1), "versao_tabela_previsoes": v_prev,
}, ensure_ascii=False))
