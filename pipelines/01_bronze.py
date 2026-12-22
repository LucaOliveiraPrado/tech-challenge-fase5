"""Tarefa 1 do pipeline: abas originais da base PEDE -> tabelas Delta bronze.

Cópia fiel em texto, com metadados de origem. Nomes de pessoas (aluno e
avaliadores) não entram nem na bronze (minimização na ingestão).
"""

import argparse
import json
from datetime import UTC, datetime

import pandas as pd

from passos_magicos import lakehouse as lh
from passos_magicos.data import ANOS, aba_para_bronze

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
parser.add_argument("--arquivo",
                    default="/Volumes/workspace/pm_bronze/raw/BASE DE DADOS PEDE - DATATHON.xlsx")
args = parser.parse_args()

abas = pd.read_excel(args.arquivo, sheet_name=None)
agora = datetime.now(UTC).isoformat(timespec="seconds")
resumo = {}
for ano in ANOS:
    original = abas[f"PEDE{ano}"]
    bronze = aba_para_bronze(original)
    bronze["_arquivo_origem"] = args.arquivo.rsplit("/", 1)[-1]
    bronze["_aba"] = f"PEDE{ano}"
    bronze["_ingestao_ts"] = agora
    tabela = f"{args.catalogo}.pm_bronze.pede_{ano}"
    versao = lh.gravar(bronze, tabela, comentario=f"Aba PEDE{ano} original em texto (bronze)")
    lidas = lh.sessao().table(tabela).count()
    if lidas != len(original):
        raise RuntimeError(f"{tabela}: {lidas} linhas gravadas, {len(original)} na origem")
    resumo[tabela] = {"linhas_origem": int(len(original)), "linhas_tabela": int(lidas),
                      "colunas": int(bronze.shape[1]), "versao_delta": versao}

print("RESULTADO_BRONZE=" + json.dumps(resumo, ensure_ascii=False))
