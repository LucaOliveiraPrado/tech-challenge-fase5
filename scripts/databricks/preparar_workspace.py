"""Prepara um workspace Databricks vazio para o projeto (idempotente).

Uso:
    uv run python scripts/databricks/preparar_workspace.py --perfil <perfil-do-cli> \
        --base "data/raw/BASE DE DADOS PEDE - DATATHON.xlsx"

Cria o que o bundle espera encontrar e não declara: os schemas pm_*, o volume raw com a
base original e o experimento MLflow em pasta compartilhada. O que já existe é mantido;
rodar de novo não muda nada. Autentica pelo perfil do Databricks CLI (sem token em arquivo).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound, ResourceDoesNotExist
from databricks.sdk.service.catalog import VolumeType

SCHEMAS = {
    "pm_bronze": "Abas originais da base PEDE como texto (sem nomes de pessoas)",
    "pm_silver": "Base harmonizada e quarentena de registros inválidos",
    "pm_gold": "Features do ano t, alvo do ano t+1, lote de produção e previsões",
    "pm_ml": "Modelos registrados",
    "pm_monitor": "Qualidade, drift, alertas e log de inferências",
}
NAO_EXISTE = (NotFound, ResourceDoesNotExist)


def _existe(ler, nome: str) -> bool:
    try:
        ler(nome)
        return True
    except NAO_EXISTE:
        return False


def preparar(w: WorkspaceClient, catalogo: str, base: Path | None, experimento: str,
             sobrescrever: bool = False) -> list[str]:
    feito: list[str] = []
    for schema, comentario in SCHEMAS.items():
        if _existe(w.schemas.get, f"{catalogo}.{schema}"):
            feito.append(f"schema {catalogo}.{schema} já existia")
        else:
            w.schemas.create(name=schema, catalog_name=catalogo, comment=comentario)
            feito.append(f"schema {catalogo}.{schema} criado")

    volume = f"{catalogo}.pm_bronze.raw"
    if _existe(w.volumes.read, volume):
        feito.append(f"volume {volume} já existia")
    else:
        w.volumes.create(catalog_name=catalogo, schema_name="pm_bronze", name="raw",
                         volume_type=VolumeType.MANAGED,
                         comment="Arquivos originais da base PEDE (fora do git)")
        feito.append(f"volume {volume} criado")

    if base is not None:
        destino = f"/Volumes/{catalogo}/pm_bronze/raw/{base.name}"
        if _existe(w.files.get_metadata, destino) and not sobrescrever:
            feito.append(f"base já estava em {destino}")
        else:
            with base.open("rb") as arquivo:
                w.files.upload(destino, arquivo, overwrite=True)
            feito.append(f"base enviada para {destino}")

    w.workspace.mkdirs(str(Path(experimento).parent).replace("\\", "/"))
    if _existe(w.experiments.get_by_name, experimento):
        feito.append(f"experimento {experimento} já existia")
    else:
        w.experiments.create_experiment(name=experimento)
        feito.append(f"experimento {experimento} criado")
    return feito


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--perfil", default=None)
    parser.add_argument("--catalogo", default="workspace")
    parser.add_argument("--base", default=None, help="arquivo .xlsx local da base PEDE")
    parser.add_argument("--experimento", default="/Shared/passos-magicos/risco-quartzo-t1")
    parser.add_argument("--sobrescrever", action="store_true",
                        help="reenvia a base mesmo que ela já esteja no volume")
    args = parser.parse_args()
    w = WorkspaceClient(profile=args.perfil)
    base = Path(args.base) if args.base else None
    if base is not None and not base.exists():
        raise SystemExit(f"base não encontrada: {base}")
    for linha in preparar(w, args.catalogo, base, args.experimento, args.sobrescrever):
        print(linha)


if __name__ == "__main__":
    main()
