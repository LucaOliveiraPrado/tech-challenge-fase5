"""F0: teste de capacidades do Databricks Free Edition, executado como job serverless.

Verifica versões das bibliotecas, instalação de pacotes do PyPI (declarados no
ambiente do job), leitura da base no volume do Unity Catalog e escrita de uma
tabela Delta. Imprime um JSON que vai para docs/ambiente_databricks.md.
"""

import importlib
import json
import platform
import sys
import time

inicio = time.time()
info = {"python": sys.version.split()[0], "plataforma": platform.platform()}

for modulo in ("sklearn", "pandas", "numpy", "mlflow", "pyspark", "openpyxl", "lightgbm",
               "yaml", "pyarrow", "shap", "databricks.sdk"):
    try:
        mod = importlib.import_module(modulo)
        info[modulo] = getattr(mod, "__version__", "instalado")
    except Exception as erro:  # noqa: BLE001
        info[modulo] = f"ausente ({erro.__class__.__name__})"

import pandas as pd  # noqa: E402

CAMINHO = "/Volumes/workspace/pm_bronze/raw/BASE DE DADOS PEDE - DATATHON.xlsx"
abas = pd.read_excel(CAMINHO, sheet_name=None)
info["abas_lidas_do_volume"] = {nome: int(len(df)) for nome, df in abas.items()}

from pyspark.sql import SparkSession  # noqa: E402

spark = SparkSession.builder.getOrCreate()
tabela = "workspace.pm_monitor.teste_capacidades"
spark.createDataFrame([(1, "ok", info["python"])], ["id", "status", "python"]) \
    .write.mode("overwrite").saveAsTable(tabela)
info["delta_escrita"] = tabela
info["delta_linhas_lidas"] = spark.table(tabela).count()
info["delta_versao"] = spark.sql(f"DESCRIBE HISTORY {tabela}").select("version").first()[0]

try:
    import mlflow

    mlflow.set_registry_uri("databricks-uc")
    info["mlflow_registry_uri"] = mlflow.get_registry_uri()
except Exception as erro:  # noqa: BLE001
    info["mlflow_registry_uri"] = f"falha ({erro})"

info["duracao_s"] = round(time.time() - inicio, 1)
print("RESULTADO_F0=" + json.dumps(info, ensure_ascii=False))
