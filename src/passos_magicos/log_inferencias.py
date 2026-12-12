"""Registro das chamadas ao endpoint em Delta (plano B: o Free Edition não oferece
inference tables). Usado pelo App, pelo cliente e pelo job de lote.

Uma linha por registro enviado, com o id da chamada, a origem, o status HTTP, a
latência, a entrada (JSON) e a saída. Os perfis enviados nas demonstrações são
sintéticos; no lote real, o RA não vai para o log.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

TABELA_PADRAO = "workspace.pm_monitor.log_inferencias"

COLUNAS_LOG = [
    "id_chamada", "registrado_em", "origem", "endpoint", "modelo", "status_http",
    "latencia_ms", "registro_indice", "entrada_json", "probabilidade_risco", "faixa_risco",
    "erro",
]

SQL_CRIAR_TABELA = """
CREATE TABLE IF NOT EXISTS {tabela} (
  id_chamada STRING, registrado_em TIMESTAMP, origem STRING, endpoint STRING, modelo STRING,
  status_http BIGINT, latencia_ms DOUBLE, registro_indice BIGINT, entrada_json STRING,
  probabilidade_risco DOUBLE, faixa_risco STRING, erro STRING
) COMMENT 'Uma linha por registro enviado ao modelo (App, cliente ou lote)'
"""

TIPOS_SQL = {
    "id_chamada": "STRING", "registrado_em": "TIMESTAMP", "origem": "STRING",
    "endpoint": "STRING", "modelo": "STRING", "status_http": "BIGINT", "latencia_ms": "DOUBLE",
    "registro_indice": "BIGINT", "entrada_json": "STRING", "probabilidade_risco": "DOUBLE",
    "faixa_risco": "STRING", "erro": "STRING",
}


def linhas_de_log(registros: list[dict], resposta: dict | None, status_http: int,
                  latencia_ms: float | None, origem: str, endpoint: str,
                  modelo: str | None = None) -> list[dict]:
    """Monta as linhas do log a partir da requisição e da resposta do endpoint."""
    id_chamada = str(uuid.uuid4())
    agora = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    previsoes = (resposta or {}).get("predictions") or []
    erro_geral = None if status_http < 400 else (
        (resposta or {}).get("message") or (resposta or {}).get("texto") or f"HTTP {status_http}")
    linhas = []
    for i, registro in enumerate(registros or [{}]):
        prev = previsoes[i] if i < len(previsoes) else {}
        linhas.append({
            "id_chamada": id_chamada,
            "registrado_em": agora,
            "origem": origem,
            "endpoint": endpoint,
            "modelo": prev.get("modelo") or modelo,
            "status_http": int(status_http),
            "latencia_ms": float(latencia_ms) if latencia_ms is not None else None,
            "registro_indice": i,
            "entrada_json": json.dumps(registro, ensure_ascii=False, default=str),
            "probabilidade_risco": prev.get("probabilidade_risco"),
            "faixa_risco": prev.get("faixa_risco"),
            "erro": (prev.get("erro") or erro_geral),
        })
    return linhas


def montar_insert(tabela: str, linhas: list[dict]) -> tuple[str, list[dict]]:
    """INSERT parametrizado (nenhum valor é concatenado no SQL)."""
    grupos, parametros = [], []
    for i, linha in enumerate(linhas):
        marcadores = []
        for coluna in COLUNAS_LOG:
            nome = f"p{i}_{coluna}"
            marcadores.append(f"CAST(:{nome} AS {TIPOS_SQL[coluna]})")
            valor = linha.get(coluna)
            parametros.append({"name": nome, "value": None if valor is None else str(valor)})
        grupos.append("(" + ", ".join(marcadores) + ")")
    sql = f"INSERT INTO {tabela} ({', '.join(COLUNAS_LOG)}) VALUES " + ", ".join(grupos)
    return sql, parametros


def registrar_via_sql(cliente_workspace, warehouse_id: str, linhas: list[dict],
                      tabela: str = TABELA_PADRAO) -> str:
    """Grava as linhas pelo SQL warehouse (Statement Execution API do databricks-sdk)."""
    from databricks.sdk.service.sql import StatementParameterListItem, StatementState

    sql, parametros = montar_insert(tabela, linhas)
    resposta = cliente_workspace.statement_execution.execute_statement(
        statement=sql, warehouse_id=warehouse_id, wait_timeout="30s",
        parameters=[StatementParameterListItem(name=p["name"], value=p["value"])
                    for p in parametros],
    )
    estado = resposta.status.state if resposta.status else None
    if estado != StatementState.SUCCEEDED:
        detalhe = resposta.status.error.message if resposta.status and resposta.status.error else ""
        raise RuntimeError(f"falha ao registrar o log: {estado} {detalhe}")
    return resposta.statement_id
