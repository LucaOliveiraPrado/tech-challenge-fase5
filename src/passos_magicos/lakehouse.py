"""Leitura e escrita de tabelas Delta no Unity Catalog (só no Databricks).

A lógica de dados é toda em pandas (D6); o Spark entra apenas para I/O.
"""

from __future__ import annotations

import pandas as pd


def sessao():
    from pyspark.sql import SparkSession

    return SparkSession.builder.getOrCreate()


def _tipos_compativeis(df: pd.DataFrame) -> pd.DataFrame:
    """Evita tipos que o Delta não aceita (NullType) ou que o Arrow converte mal."""
    saida = df.copy()
    for coluna in saida.columns:
        serie = saida[coluna]
        if pd.api.types.is_extension_array_dtype(serie) and pd.api.types.is_integer_dtype(serie):
            saida[coluna] = serie.astype("float64")
        elif serie.dtype == object:
            saida[coluna] = serie.map(lambda v: None if v is None or v != v else str(v))
            saida[coluna] = saida[coluna].astype("string")
    return saida


def esquema_spark(df: pd.DataFrame):
    """Esquema explícito a partir dos tipos do pandas (funciona também com tabela vazia)."""
    from pyspark.sql import types as T

    campos = []
    for coluna, tipo in df.dtypes.items():
        if pd.api.types.is_bool_dtype(tipo):
            spark_tipo = T.BooleanType()
        elif pd.api.types.is_integer_dtype(tipo):
            spark_tipo = T.LongType()
        elif pd.api.types.is_float_dtype(tipo):
            spark_tipo = T.DoubleType()
        elif pd.api.types.is_datetime64_any_dtype(tipo):
            spark_tipo = T.TimestampType()
        else:
            spark_tipo = T.StringType()
        campos.append(T.StructField(str(coluna), spark_tipo, True))
    return T.StructType(campos)


def gravar(df: pd.DataFrame, tabela: str, comentario: str | None = None,
           modo: str = "overwrite") -> int:
    """Grava a tabela e devolve a versão Delta resultante."""
    spark = sessao()
    compat = _tipos_compativeis(df)
    esquema = esquema_spark(compat)
    if compat.empty:
        quadro = spark.createDataFrame([], esquema)
    else:
        quadro = spark.createDataFrame(compat, schema=esquema)
    escrita = quadro.write.mode(modo)
    if modo == "overwrite":
        escrita = escrita.option("overwriteSchema", "true")
    escrita.saveAsTable(tabela)
    if comentario:
        texto = comentario.replace("'", "")
        spark.sql(f"COMMENT ON TABLE {tabela} IS '{texto}'")
    return versao(tabela)


def ler(tabela: str, versao_delta: int | None = None) -> pd.DataFrame:
    spark = sessao()
    leitor = spark.read
    if versao_delta is not None:
        leitor = leitor.option("versionAsOf", versao_delta)
    return leitor.table(tabela).toPandas()


def versao(tabela: str) -> int:
    historico = sessao().sql(f"DESCRIBE HISTORY {tabela}")
    return int(historico.selectExpr("max(version) as v").first()["v"])
