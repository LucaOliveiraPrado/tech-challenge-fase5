"""Gera app/contrato.json a partir do pacote (contrato de entrada, perfis sintéticos e log).

Uso:
    uv run python scripts/gerar_contrato_app.py [saida]

O App roda no Databricks Apps sem o pacote do projeto; este arquivo leva para ele o
mesmo contrato do endpoint. tests/test_app.py falha se o arquivo divergir do código.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from passos_magicos.log_inferencias import COLUNAS_LOG, TIPOS_SQL
from passos_magicos.predict import AVISO, CONTRATO_ENTRADA, ROTULOS


def gerar() -> dict:
    from passos_magicos.perfis_sinteticos import PERFIS

    return {
        "aviso": AVISO,
        "campos": {
            nome: {"tipo": c.tipo, "obrigatorio": c.obrigatorio, "minimo": c.minimo,
                   "maximo": c.maximo, "descricao": c.descricao}
            for nome, c in CONTRATO_ENTRADA.items()
        },
        "pedras": ["Quartzo", "Ágata", "Ametista", "Topázio"],
        "perfis_sinteticos": PERFIS,
        "rotulos_features": ROTULOS,
        "log": {"colunas": COLUNAS_LOG, "tipos_sql": TIPOS_SQL},
    }


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "app/contrato.json")
    destino.write_text(json.dumps(gerar(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"gerado: {destino}")
