"""Tarefa 2 do pipeline: bronze -> silver harmonizada e validada.

Grava a tabela estudante-ano limpa, a quarentena e o histórico das execuções de
qualidade (uma linha por execução e uma por regra, em modo append).
"""

import argparse
import json
from datetime import UTC, datetime

import pandas as pd

from passos_magicos import lakehouse as lh
from passos_magicos.data import ANOS, harmonizar
from passos_magicos.quality import exigir_aprovacao, verificar

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
args = parser.parse_args()
cat = args.catalogo

bronze = {}
for ano in ANOS:
    df = lh.ler(f"{cat}.pm_bronze.pede_{ano}")
    bronze[ano] = df[[c for c in df.columns if not c.startswith("_")]]

harmonizada = harmonizar(bronze)
resultado = exigir_aprovacao(verificar(harmonizada))
rel = resultado.relatorio
execucao = datetime.now(UTC).isoformat(timespec="seconds")

v_silver = lh.gravar(resultado.limpo, f"{cat}.pm_silver.alunos_ano",
                     comentario="Estudante-ano harmonizado e validado (silver)")
v_quar = lh.gravar(resultado.quarentena, f"{cat}.pm_silver.quarentena",
                   comentario="Registros com violação crítica de qualidade")

lh.gravar(pd.DataFrame([{
    "execucao_ts": execucao,
    "linhas_entrada": rel["linhas_entrada"],
    "linhas_limpas": rel["linhas_limpas"],
    "linhas_quarentena": rel["linhas_quarentena"],
    "taxa_quarentena": rel["taxa_quarentena"],
    "aprovado": rel["aprovado"],
    "versao_silver": v_silver,
    "relatorio_json": json.dumps(rel, ensure_ascii=False),
}]), f"{cat}.pm_monitor.qualidade_execucoes", modo="append")
lh.gravar(pd.DataFrame([{
    "execucao_ts": execucao, "regra": r["regra"], "severidade": r["severidade"],
    "violacoes": r["violacoes"], "por_ano": json.dumps(r["por_ano"]),
} for r in rel["regras"]]), f"{cat}.pm_monitor.qualidade_regras", modo="append")

print("RESULTADO_SILVER=" + json.dumps({
    "linhas": rel["linhas_entrada"], "limpas": rel["linhas_limpas"],
    "quarentena": rel["linhas_quarentena"], "aprovado": rel["aprovado"],
    "versao_silver": v_silver, "versao_quarentena": v_quar,
    "alertas": {r["regra"]: r["violacoes"] for r in rel["regras"]
                if r["severidade"] != "critica" and r["violacoes"]},
}, ensure_ascii=False))
