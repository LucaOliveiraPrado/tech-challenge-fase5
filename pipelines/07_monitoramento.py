"""Tarefa 7: monitoramento de drift, previsões e operação (F13).

- Drift real: features do lote atual contra a referência do treino (PSI e KS).
- Drift das previsões: probabilidades do lote contra as do treino; proporção acima do limiar.
- Drift simulado: o lote com indicadores deslocados (config/monitoramento.yaml), para
  provar que os alertas disparam.
- Operação: erro HTTP, latência e entradas inválidas a partir do log de inferências.
Grava pm_monitor.metricas_drift, pm_monitor.alertas e pm_monitor.monitoramento_execucoes.
"""

import argparse
import json
from datetime import UTC, datetime

import mlflow
import pandas as pd

from passos_magicos import lakehouse as lh
from passos_magicos.features import carregar_config, separar_treino_teste
from passos_magicos.log_inferencias import TABELA_PADRAO
from passos_magicos.monitor import (
    alertas,
    avaliar_drift,
    carregar_limites,
    drift_previsoes,
    metricas_operacionais,
    simular_drift,
)
from passos_magicos.predict import CONTRATO_ENTRADA, entrada_para_features

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
parser.add_argument("--alias", default="sombra")
args = parser.parse_args()
cat = args.catalogo

cfg = carregar_config()
limites = carregar_limites()
treino, _ = separar_treino_teste(lh.ler(f"{cat}.pm_gold.base_modelagem"), cfg)
referencia = treino[cfg.colunas]
lote = lh.ler(f"{cat}.pm_gold.lote_producao")
atual = entrada_para_features(lote[list(CONTRATO_ENTRADA)], cfg.colunas)

mlflow.set_registry_uri("databricks-uc")
interno = mlflow.pyfunc.load_model(f"models:/{args.modelo}@{args.alias}").unwrap_python_model()
sk, meta = interno.modelo, interno.metadados
threshold = meta["threshold"]
p_ref = sk.predict_proba(referencia[meta["colunas"]])[:, 1]
p_atual = pd.to_numeric(lh.ler(f"{cat}.pm_gold.previsoes_lote")["probabilidade_risco"]).dropna()

drift_real = avaliar_drift(referencia, atual, cfg.colunas, limites)
prev_real = drift_previsoes(p_ref, p_atual, threshold, limites)
simulado = simular_drift(atual, limites["simulacao_drift"])
drift_sim = avaliar_drift(referencia, simulado, cfg.colunas, limites)
prev_sim = drift_previsoes(p_ref, sk.predict_proba(simulado[meta["colunas"]])[:, 1], threshold,
                           limites)

tabela_log = TABELA_PADRAO.replace("workspace", cat, 1)
try:
    log = lh.ler(tabela_log)
except Exception:  # noqa: BLE001 (tabela ainda não criada)
    log = pd.DataFrame()
operacao = metricas_operacionais(log, limites)

execucao = datetime.now(UTC).replace(tzinfo=None)
metricas = pd.concat([drift_real.assign(cenario="real"), drift_sim.assign(cenario="simulado")])
metricas.insert(0, "execucao_ts", execucao)
lh.gravar(metricas, f"{cat}.pm_monitor.metricas_drift", modo="append")
lista_alertas = alertas(drift_real, prev_real, "real") + alertas(drift_sim, prev_sim, "simulado")
if lista_alertas:
    tabela_alertas = pd.DataFrame(lista_alertas)
    tabela_alertas.insert(0, "execucao_ts", execucao)
    tabela_alertas["valor"] = tabela_alertas["valor"].astype(float)
    lh.gravar(tabela_alertas, f"{cat}.pm_monitor.alertas", modo="append")

resumo = {
    "modelo": f"{args.modelo}@{args.alias}",
    "referencia": {"linhas": int(len(referencia)),
                   "transicoes": sorted(treino["transicao"].unique())},
    "lote_atual": {"linhas": int(len(atual))},
    "drift_real": {
        "features_em_acao": drift_real.loc[drift_real.status == "acao", "feature"].tolist(),
        "features_em_alerta": drift_real.loc[drift_real.status == "alerta", "feature"].tolist(),
        "top5_psi": drift_real.head(5)[["feature", "psi", "status"]].to_dict(orient="records"),
        "previsoes": prev_real,
    },
    "drift_simulado": {
        "deslocamentos": limites["simulacao_drift"],
        "features_em_acao": drift_sim.loc[drift_sim.status == "acao", "feature"].tolist(),
        "previsoes": prev_sim,
    },
    "operacao": operacao,
    "alertas": len(lista_alertas),
}
lh.gravar(pd.DataFrame([{"execucao_ts": execucao,
                         "resumo_json": json.dumps(resumo, ensure_ascii=False, default=str)}]),
          f"{cat}.pm_monitor.monitoramento_execucoes", modo="append")
print("RESULTADO_MONITORAMENTO=" + json.dumps(resumo, ensure_ascii=False, default=str))
