"""O App usa uma cópia do contrato (app/contrato.json); ela precisa bater com o código."""

import ast
import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

from gerar_contrato_app import gerar  # noqa: E402

from passos_magicos.predict import validar_registro  # noqa: E402


def test_contrato_do_app_sincronizado_com_o_codigo():
    no_app = json.loads((RAIZ / "app" / "contrato.json").read_text(encoding="utf-8"))
    assert no_app == json.loads(json.dumps(gerar(), ensure_ascii=False)), (
        "app/contrato.json desatualizado: rode scripts/gerar_contrato_app.py")


@pytest.mark.parametrize("nome", ["Intermediário", "Atenção maior", "Trajetória estável"])
def test_perfis_sinteticos_sao_validos(nome):
    from passos_magicos.perfis_sinteticos import PERFIS

    assert validar_registro(PERFIS[nome]) == []


FONTE_APP = (RAIZ / "app" / "app.py").read_text(encoding="utf-8")


def test_app_compila():
    # compile() em memória: não grava __pycache__ dentro de app/ (iria junto no deploy).
    compile(FONTE_APP, "app.py", "exec")


def _funcoes_do_app(*nomes: str) -> dict:
    """Executa só as funções puras pedidas (o App importa streamlit, que não está no venv)."""
    arvore = ast.parse(FONTE_APP)
    corpo = [n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name in nomes]
    espaco: dict = {"re": re}
    exec(compile(ast.Module(body=corpo, type_ignores=[]), "app.py", "exec"), espaco)  # noqa: S102
    return espaco


def test_formatacao_em_portugues():
    f = _funcoes_do_app("br", "decimais_br")
    assert f["br"](29.4876) == "29,5"
    assert f["br"](33042.4, 0) == "33.042"
    assert f["br"](4.17812, 3) == "4,178"
    assert f["decimais_br"]("IPV (6.10) aumenta o risco em 20.9 p.p.") == (
        "IPV (6,10) aumenta o risco em 20,9 p.p.")


def test_app_yaml_usa_recursos_e_nao_tem_segredos():
    texto = (RAIZ / "app" / "app.yaml").read_text(encoding="utf-8")
    assert "valueFrom: serving-endpoint" in texto and "valueFrom: sql-warehouse" in texto
    assert "token" not in texto.lower() and "dbc-" not in texto
