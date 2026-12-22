"""Cliente de consumo do endpoint (F11, F12): casos válidos e inválidos via REST.

Uso:
    uv run python scripts/cliente_inferencia.py --perfil passos-magicos \
        [--saida reports/smoke_test_endpoint.json] [--registrar-log]

Autentica pelo perfil do Databricks CLI (nenhum token em código ou arquivo) e
chama POST /serving-endpoints/<endpoint>/invocations, como qualquer sistema
externo faria. Todos os perfis enviados são sintéticos. Com --registrar-log,
cada chamada vai para pm_monitor.log_inferencias com origem "cliente" (D18).
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import requests
from databricks.sdk import WorkspaceClient

from passos_magicos.log_inferencias import linhas_de_log, registrar_via_sql

PERFIL_VALIDO = {  # sintético; inteiros de propósito para testar a conversão pelo esquema
    "fase": 3, "idade": 12, "anos_no_programa": 2, "escola_publica": 1,
    "inde": 6.4, "pedra": "Ágata", "iaa": 8.0, "ieg": 6.0, "ips": 6.5, "ipp": 6.8,
    "ida": 5.2, "ipv": 6.1, "ian": 5, "mat": 5.0, "por": 5.5,
    "defasagem": -1, "inde_ano_anterior": 6.9, "pedra_ano_anterior": "Ágata",
}
PERFIL_RISCO_ALTO = {**PERFIL_VALIDO, "inde": 5.1, "pedra": "Quartzo", "ida": 3.2, "ieg": 4.0,
                     "ipv": 5.0, "ian": 2.5, "defasagem": -3, "mat": 3.0, "por": 3.5,
                     "inde_ano_anterior": 5.8, "pedra_ano_anterior": "Quartzo"}
PERFIL_RISCO_BAIXO = {**PERFIL_VALIDO, "inde": 8.7, "pedra": "Topázio", "ida": 8.9, "ieg": 9.5,
                      "ipv": 8.6, "ian": 10, "defasagem": 0, "mat": 9.0, "por": 8.8,
                      "inde_ano_anterior": 8.4, "pedra_ano_anterior": "Topázio"}
sem_ida = {k: v for k, v in PERFIL_VALIDO.items() if k != "ida"}

CASOS = [
    ("valido_perfil_intermediario", [PERFIL_VALIDO], 200),
    ("valido_perfil_risco_alto", [PERFIL_RISCO_ALTO], 200),
    ("valido_perfil_risco_baixo", [PERFIL_RISCO_BAIXO], 200),
    ("invalido_fora_da_faixa", [{**PERFIL_VALIDO, "ida": 15}], 200),
    ("invalido_pedra_inexistente", [{**PERFIL_VALIDO, "pedra": "Diamante"}], 200),
    ("invalido_texto_em_campo_numerico", [{**PERFIL_VALIDO, "ida": "abc"}], 400),
    ("invalido_obrigatorio_ausente", [sem_ida], 400),
    ("lote_misto", [PERFIL_VALIDO, {**PERFIL_VALIDO, "ida": 15}, PERFIL_RISCO_ALTO], 200),
    ("requisicao_vazia", [], 400),
]


def chamar(sessao: requests.Session, url: str, registros: list[dict]) -> dict:
    inicio = time.perf_counter()
    resposta = sessao.post(url, json={"dataframe_records": registros}, timeout=300)
    latencia_ms = round((time.perf_counter() - inicio) * 1000)
    try:
        corpo = resposta.json()
    except ValueError:
        corpo = {"texto": resposta.text[:500]}
    return {"status": resposta.status_code, "latencia_ms": latencia_ms, "resposta": corpo}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--perfil", default=None)
    parser.add_argument("--endpoint", default="radar-apoio-pedagogico")
    parser.add_argument("--saida", default=None)
    parser.add_argument("--registrar-log", action="store_true",
                        help="grava cada chamada em pm_monitor.log_inferencias (origem=cliente)")
    parser.add_argument("--warehouse", default="Serverless Starter Warehouse",
                        help="nome do SQL warehouse usado para gravar o log")
    args = parser.parse_args()

    w = WorkspaceClient(profile=args.perfil)
    url = f"{w.config.host.rstrip('/')}/serving-endpoints/{args.endpoint}/invocations"
    sessao = requests.Session()
    sessao.headers.update(w.config.authenticate())
    warehouse_id = None
    if args.registrar_log:
        warehouse_id = next(wh.id for wh in w.warehouses.list() if wh.name == args.warehouse)

    # aquece o endpoint (scale-to-zero pode estar dormindo) antes de medir latência
    chamar(sessao, url, [PERFIL_VALIDO])

    resultados = []
    for nome, registros, status_esperado in CASOS:
        r = chamar(sessao, url, registros)
        if warehouse_id:
            corpo_log = r["resposta"] if isinstance(r["resposta"], dict) else {}
            registrar_via_sql(w, warehouse_id, linhas_de_log(
                registros, corpo_log, r["status"], r["latencia_ms"], "cliente", args.endpoint))
        r.update({"caso": nome, "status_esperado": status_esperado,
                  "conforme": r["status"] == status_esperado, "entrada": registros})
        resultados.append(r)
        print(f"{nome:36s} HTTP {r['status']} (esperado {status_esperado}) {r['latencia_ms']} ms")
        corpo = r["resposta"]
        if isinstance(corpo, dict) and "predictions" in corpo:
            for p in corpo["predictions"]:
                if p.get("erro"):
                    print(f"    erro: {p['erro']}")
                else:
                    print(f"    prob={p['probabilidade_risco']} faixa={p['faixa_risco']} "
                          f"fatores={p['principais_fatores'][:110]}")
        else:
            print(f"    {json.dumps(corpo, ensure_ascii=False)[:220]}")

    latencias = sorted(r["latencia_ms"] for r in resultados if r["status"] == 200)
    resumo = {
        "executado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "endpoint": args.endpoint,
        "casos": len(resultados),
        "conformes": sum(r["conforme"] for r in resultados),
        "latencia_ms_mediana": latencias[len(latencias) // 2] if latencias else None,
        "latencia_ms_max": latencias[-1] if latencias else None,
        "resultados": resultados,
    }
    print(f"\n{resumo['conformes']}/{resumo['casos']} casos conforme o esperado; "
          f"latência mediana {resumo['latencia_ms_mediana']} ms")
    if args.saida:
        Path(args.saida).write_text(json.dumps(resumo, ensure_ascii=False, indent=2),
                                    encoding="utf-8")


if __name__ == "__main__":
    main()
