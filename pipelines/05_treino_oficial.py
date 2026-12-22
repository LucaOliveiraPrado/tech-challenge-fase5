"""Tarefa 5: run oficial (F5 a F10) no Databricks.

O cálculo fica em passos_magicos.oficial.protocolo_oficial (testado com dados
sintéticos). Este script lê a tabela gold, registra tudo no MLflow (run pai e um
run filho por modelo, gráficos e relatório) e publica as versões no Unity Catalog:
alias "champion" só para a versão aprovada pelo gate, "challenger" para o
candidato não promovido. O teste fora do tempo é avaliado uma única vez aqui.
"""

import argparse
import json

import mlflow
from mlflow.tracking import MlflowClient

from passos_magicos import lakehouse as lh
from passos_magicos.features import carregar_config
from passos_magicos.gate import carregar_gate
from passos_magicos.oficial import NOME_FRACO, gerar_graficos, protocolo_oficial
from passos_magicos.tracking import (
    EXEMPLO_ENTRADA,
    hash_do_pacote,
    logar_dict,
    montar_metadados,
    registrar_modelo,
)

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--experimento", default="/Shared/passos-magicos/risco-quartzo-t1")
parser.add_argument("--modelo", default="workspace.pm_ml.risco_quartzo_t1")
parser.add_argument("--git-sha", default="desconhecido")
args = parser.parse_args()

cfg = carregar_config()
gate = carregar_gate()
tabela = f"{args.catalogo}.pm_gold.base_modelagem"
versao_gold = lh.versao(tabela)
base = lh.ler(tabela, versao_gold)

saida = protocolo_oficial(base, cfg, gate, EXEMPLO_ENTRADA.iloc[0].to_dict())
res, relatorio = saida["res"], saida["relatorio"]
candidato, nome_champion = saida["candidato"], saida["nome_champion"]
decisao, fraco = res["decisao_gate"], saida["fraco"]
treino = saida["treino"]
hash_pacote = hash_do_pacote()
relatorio.update({"git_sha": args.git_sha, "hash_pacote": hash_pacote, "tabela": tabela,
                  "versao_dados_delta": versao_gold})

registrar = {candidato: "aprovado" if nome_champion == candidato else "reprovado"}
if nome_champion == "B2_logistica":
    registrar["B2_logistica"] = "aprovado"
registro = {}

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(args.experimento)
cliente = MlflowClient(registry_uri="databricks-uc")

with mlflow.start_run(run_name=f"oficial_gate_v{gate['versao']}") as pai:
    mlflow.set_tags({
        "etapa": "oficial", "git_sha": args.git_sha, "hash_pacote": hash_pacote,
        "versao_gate": gate["versao"],
        "versao_features": cfg.versao, "tabela_treino_teste": tabela,
        "versao_dados_delta": versao_gold, "teste_fora_do_tempo_avaliado": "sim",
        "candidato": candidato, "promovido": str(nome_champion),
    })
    mlflow.log_params({
        "transicoes_treino": ",".join(relatorio["conjuntos"]["treino"]["transicoes"]),
        "transicao_teste": cfg.transicao_teste,
        "custo_fn_sobre_fp": gate["politica_threshold"]["custo_fn_sobre_fp"],
        "sementes_A6": ",".join(map(str, gate["criterios_absolutos"]["A6"]["sementes"])),
        "modelos_comparados": len(res["cv"]),
    })
    mlflow.log_input(mlflow.data.load_delta(table_name=tabela, version=versao_gold),
                     context="treino_e_teste")

    for nome, cv in res["cv"].items():
        with mlflow.start_run(run_name=nome, nested=True) as filho:
            avaliado = res["avaliados"].get(nome)
            mlflow.set_tags({"modelo": nome,
                             "tipo": "baseline" if nome.startswith("B") else "candidato",
                             "avaliado_no_teste": "sim" if avaliado else "nao",
                             "candidato_escolhido": str(nome == candidato)})
            mlflow.log_params({f"modelo_{k}": v for k, v in list(cv.params.items())[:40]})
            mlflow.log_metrics({"cv_pr_auc_media": cv.pr_auc_media,
                                "cv_pr_auc_desvio_folds": cv.pr_auc_desvio})
            if nome in res["estabilidade"]:
                mlflow.log_metric("cv_pr_auc_desvio_repeticoes",
                                  res["estabilidade"][nome]["desvio"])
            if avaliado:
                t = avaliado["teste"]
                metricas = {
                    "teste_pr_auc": t["ordenacao"]["pr_auc"],
                    "teste_pr_auc_ic_inferior": t["ic_pr_auc"]["ic_inferior"],
                    "teste_pr_auc_ic_superior": t["ic_pr_auc"]["ic_superior"],
                    "teste_roc_auc": t["ordenacao"]["roc_auc"],
                    "teste_brier": t["ordenacao"]["brier"],
                    "teste_brier_skill_score": t["ordenacao"]["brier_skill_score"],
                    "threshold": avaliado["threshold"]["threshold"],
                    "teste_recall_threshold": t["threshold"]["recall"],
                    "teste_precisao_threshold": t["threshold"]["precisao"],
                    "teste_f2_threshold": t["threshold"]["f2"],
                    "teste_sinalizados": t["threshold"]["sinalizados"],
                    **{f"teste_recall_top_{k}": v["recall"] for k, v in t["recall_em_k"].items()},
                }
                if "pr_auc" in t["nao_vistos"]:
                    metricas["teste_pr_auc_nao_vistos"] = t["nao_vistos"]["pr_auc"]
                mlflow.log_metrics(metricas)
            if nome in registrar:
                av = res["avaliados"][nome]
                meta = montar_metadados(nome, cfg.colunas, treino, cfg.alvo,
                                        av["threshold"]["threshold"], gate["versao"], cfg.versao)
                info = registrar_modelo(av["modelo"], meta, nome_registro=args.modelo)
                registro[nome] = {"versao": str(info.registered_model_version),
                                  "gate_status": registrar[nome], "run_id": filho.info.run_id}

    with mlflow.start_run(run_name=f"{NOME_FRACO}_demonstracao", nested=True) as filho:
        mlflow.set_tags({"modelo": NOME_FRACO, "tipo": "demonstracao_reprovacao"})
        mlflow.log_metrics({"cv_pr_auc_media": fraco["cv"].pr_auc_media,
                            "teste_pr_auc": fraco["teste"]["ordenacao"]["pr_auc"]})
        info = registrar_modelo(fraco["modelo"], fraco["metadados"], nome_registro=args.modelo)
        registro[NOME_FRACO] = {"versao": str(info.registered_model_version),
                                "gate_status": "reprovado", "run_id": filho.info.run_id}

    for caminho, figura in gerar_graficos(saida).items():
        mlflow.log_figure(figura, caminho)

    for nome, item in registro.items():
        reprovados = {candidato: decisao["candidato"]["reprovados"],
                      "B2_logistica": decisao["baseline_logistico"]["reprovados"],
                      NOME_FRACO: fraco["decisao"]["reprovados"]}[nome]
        tags = {"etapa": "demonstracao_reprovacao" if nome == NOME_FRACO else "oficial",
                "gate_status": item["gate_status"], "versao_gate": str(gate["versao"]),
                "criterios_reprovados": ",".join(reprovados) or "nenhum",
                "run_oficial": pai.info.run_id, "git_sha": args.git_sha}
        for chave, valor in tags.items():
            cliente.set_model_version_tag(args.modelo, item["versao"], chave, valor)
        cliente.update_model_version(args.modelo, item["versao"], description=(
            f"Run oficial gate v{gate['versao']}: {nome}, gate {item['gate_status']} "
            f"(critérios reprovados: {tags['criterios_reprovados']})."))
    if nome_champion:
        cliente.set_registered_model_alias(args.modelo, "champion",
                                           registro[nome_champion]["versao"])
        registro[nome_champion]["alias"] = "champion"
    if candidato != nome_champion:
        cliente.set_registered_model_alias(args.modelo, "challenger", registro[candidato]["versao"])
        registro[candidato]["alias"] = "challenger"
    try:
        champion_atual = cliente.get_model_version_by_alias(args.modelo, "champion").version
    except Exception:  # noqa: BLE001
        champion_atual = None

    relatorio.update({"registro": registro, "champion_apos_run": champion_atual,
                      "run_oficial": pai.info.run_id})
    logar_dict("relatorio_oficial.json", relatorio)
    if nome_champion:
        t = res["avaliados"][nome_champion]["teste"]
        mlflow.log_metrics({"champion_teste_pr_auc": t["ordenacao"]["pr_auc"],
                            "champion_teste_recall": t["threshold"]["recall"],
                            "champion_teste_precisao": t["threshold"]["precisao"]})

print("RESULTADO_OFICIAL=" + json.dumps({
    "run_oficial": pai.info.run_id, "candidato": candidato,
    "cv_candidato": round(res["cv"][candidato].pr_auc_media, 4),
    "melhor_referencia": res["melhor_referencia"],
    "teste_pr_auc": {n: round(av["teste"]["ordenacao"]["pr_auc"], 4)
                     for n, av in res["avaliados"].items()},
    "ganho": {k: round(v, 4) for k, v in res["ganho_sobre_referencia"].items()},
    "reprovados_candidato": decisao["candidato"]["reprovados"],
    "reprovados_b2": decisao["baseline_logistico"]["reprovados"],
    "promovido": nome_champion, "champion": champion_atual, "registro": registro,
    "demonstracao_reprovados": fraco["decisao"]["reprovados"],
}, ensure_ascii=False))
