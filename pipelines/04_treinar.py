"""Tarefa 4: treino, registro no MLflow e no Unity Catalog.

--modo esqueleto: treina só a regressão logística (B2) no conjunto de treino,
    com validação cruzada agrupada e threshold por custo, e registra uma versão
    para testar o caminho de deploy. O teste fora do tempo NÃO é usado e a versão
    não recebe alias de produção (gate_status = nao_avaliado).
"""

import argparse
import json

import mlflow
from mlflow.tracking import MlflowClient
from sklearn.base import clone

from passos_magicos import lakehouse as lh
from passos_magicos.evaluate import metricas_no_threshold, threshold_por_custo
from passos_magicos.features import carregar_config, folds_agrupados, separar_treino_teste
from passos_magicos.gate import carregar_gate
from passos_magicos.tracking import logar_dict, montar_metadados, registrar_modelo
from passos_magicos.train import modelos_base, validar_cruzado

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--modo", choices=["esqueleto"], default="esqueleto")
parser.add_argument("--experimento", default="/Shared/passos-magicos/risco-quartzo-t1")
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
parser.add_argument("--git-sha", default="desconhecido")
args = parser.parse_args()

cfg = carregar_config()
gate = carregar_gate()
tabela_gold = f"{args.catalogo}.pm_gold.base_modelagem"
versao_gold = lh.versao(tabela_gold)
base = lh.ler(tabela_gold, versao_gold)
treino, _teste_reservado = separar_treino_teste(base, cfg)  # teste não é usado neste modo
y = treino[cfg.alvo].to_numpy()

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(args.experimento)

nome = "B2_logistica"
modelo = modelos_base(cfg)[nome]
cv = validar_cruzado(nome, modelo, treino, cfg, folds_agrupados(treino, cfg))
custo = gate["politica_threshold"]["custo_fn_sobre_fp"]
limiar = threshold_por_custo(y, cv.oof, custo)
oof_no_limiar = metricas_no_threshold(y, cv.oof, limiar["threshold"])
ajustado = clone(modelo).fit(treino[cfg.colunas], y)

with mlflow.start_run(run_name=f"{args.modo}_{nome}") as run:
    mlflow.set_tags({
        "etapa": args.modo, "modelo": nome, "git_sha": args.git_sha,
        "versao_features": cfg.versao, "versao_gate": gate["versao"],
        "tabela_treino": tabela_gold, "versao_dados_delta": versao_gold,
        "teste_fora_do_tempo_avaliado": "nao",
    })
    mlflow.log_params({
        "transicoes_treino": ",".join(sorted(treino["transicao"].unique())),
        "linhas_treino": len(treino), "positivos_treino": int(y.sum()),
        "n_features": len(cfg.colunas), "folds": len(cv.pr_auc_folds),
        "custo_fn_sobre_fp": custo, **{f"modelo_{k}": v for k, v in cv.params.items()},
    })
    mlflow.log_metrics({
        "cv_pr_auc_media": cv.pr_auc_media, "cv_pr_auc_desvio": cv.pr_auc_desvio,
        **{f"cv_pr_auc_fold_{i}": v for i, v in enumerate(cv.pr_auc_folds)},
        "threshold": limiar["threshold"],
        "oof_recall_no_threshold": oof_no_limiar["recall"],
        "oof_precisao_no_threshold": oof_no_limiar["precisao"],
    })
    mlflow.log_input(mlflow.data.load_delta(table_name=tabela_gold, version=versao_gold),
                     context="treino")
    logar_dict("validacao/threshold.json", {"escolhido": limiar, "no_oof": oof_no_limiar})
    metadados = montar_metadados(nome, cfg.colunas, treino, cfg.alvo, limiar["threshold"],
                                 gate["versao"], cfg.versao)
    info = registrar_modelo(ajustado, metadados, nome_registro=args.modelo)

versao = info.registered_model_version
cliente = MlflowClient(registry_uri="databricks-uc")
for chave, valor in {"etapa": args.modo, "gate_status": "nao_avaliado",
                     "run_id": run.info.run_id, "git_sha": args.git_sha}.items():
    cliente.set_model_version_tag(args.modelo, str(versao), chave, valor)
cliente.update_model_version(
    args.modelo, str(versao),
    description=(f"{metadados['identificacao']}. Versão do esqueleto ponta a ponta: treino "
                 f"em {', '.join(metadados['transicoes_treino'])}; teste fora do tempo ainda "
                 "não avaliado; sem alias de produção."),
)

print("RESULTADO_TREINO=" + json.dumps({
    "modo": args.modo, "run_id": run.info.run_id, "modelo": args.modelo,
    "versao": versao, "cv_pr_auc_media": round(cv.pr_auc_media, 4),
    "cv_pr_auc_desvio": round(cv.pr_auc_desvio, 4), "threshold": round(limiar["threshold"], 4),
    "oof_recall": round(oof_no_limiar["recall"], 4),
    "oof_precisao": round(oof_no_limiar["precisao"], 4),
}, ensure_ascii=False))
