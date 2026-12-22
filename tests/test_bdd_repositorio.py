"""Passos dos cenários de tests/features/repositorio.feature (segredos, CI e README)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from pytest_bdd import given, scenarios, then, when

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

from gerar_readme import aplicar  # noqa: E402

scenarios("features/repositorio.feature")

# Padrões genéricos: nenhum valor real do ambiente aparece neste arquivo.
PROIBIDOS = {
    "host de workspace": re.compile(r"dbc-[0-9a-f]{8}-[0-9a-f]{4}\.cloud\.databricks\.com"),
    "URL de App": re.compile(r"-[0-9]{10,}\.(aws|azure|gcp)\.databricksapps\.com"),
    "token Databricks": re.compile(r"dapi[0-9a-f]{32}"),
    "token GitHub": re.compile(r"gh[pousr]_[A-Za-z0-9]{36}"),
    "chave privada": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "e-mail pessoal": re.compile(r"[A-Za-z0-9._%+-]+@(gmail|hotmail|outlook|yahoo)\.com"),
}
BINARIOS = {".png", ".jpg", ".jpeg", ".pdf", ".whl", ".gz", ".zip"}


@pytest.fixture
def ctx() -> dict:
    return {}


def _versionados() -> list[str]:
    if shutil.which("git") is None:
        pytest.skip("git indisponível")
    saida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True,
                           check=True)
    return [linha for linha in saida.stdout.splitlines() if linha]


@given("o .gitignore do projeto", target_fixture="gitignore")
def gitignore() -> list[str]:
    return (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()


@then("ele cobre a pasta data, arquivos .env, .databrickscfg e planilhas da base")
def cobre(gitignore):
    assert {"data/", ".env", ".databrickscfg", "*.xlsx", "*.csv", "*.parquet"} <= set(gitignore)


@then("nenhum arquivo versionado é planilha, CSV ou parquet da base")
def sem_planilhas():
    assert not [a for a in _versionados() if Path(a).suffix.lower() in
                {".xlsx", ".xls", ".csv", ".parquet"}]


@given("os arquivos versionados no git", target_fixture="arquivos")
def arquivos() -> list[str]:
    return _versionados()


@when("eu procurar tokens, senhas, e-mails e endereços do workspace")
def procurar(arquivos, ctx):
    achados = []
    for nome in arquivos:
        caminho = RAIZ / nome
        if caminho.suffix.lower() in BINARIOS or not caminho.is_file():
            continue
        texto = caminho.read_text(encoding="utf-8", errors="ignore")
        achados += [f"{nome}: {tipo}" for tipo, p in PROIBIDOS.items() if p.search(texto)]
    ctx["achados"] = achados


@then("nada é encontrado")
def nada(ctx):
    assert ctx["achados"] == []


@given("o workflow de CI em .github/workflows/ci.yml", target_fixture="workflow")
def workflow() -> str:
    return (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


@then("ele roda ruff, pytest com os cenários BDD e gitleaks")
def roda_tudo(workflow):
    comandos = " ".join(
        passo.get("run", "") for job in yaml.safe_load(workflow)["jobs"].values()
        for passo in job["steps"])
    for trecho in ("ruff check", "pytest", "gitleaks git", "gerar_readme.py --verificar"):
        assert trecho in comandos, trecho


@then("instala as dependências travadas pelo uv.lock")
def travado(workflow):
    assert "uv sync --locked" in workflow


@given("o README do projeto", target_fixture="readme")
def readme() -> str:
    return (RAIZ / "README.md").read_text(encoding="utf-8")


@when("eu regenerar as tabelas a partir de reports/*.json")
def regenerar(readme, ctx):
    ctx["regenerado"] = aplicar(readme, RAIZ)


@then("o README não diverge dos relatórios")
def sem_divergencia(readme, ctx):
    assert ctx["regenerado"] == readme, "rode scripts/gerar_readme.py"
