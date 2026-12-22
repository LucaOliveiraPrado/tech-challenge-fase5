"""Registro de experimentos e modelos no MLflow e no Unity Catalog (F8, F9)."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
from mlflow.models import ModelSignature
from mlflow.types.schema import ColSpec, Schema

from passos_magicos.predict import CONTRATO_ENTRADA, ModeloRiscoQuartzo

PACOTE = Path(__file__).resolve().parent
REQUISITOS_SERVING = [
    "mlflow==2.22.0",
    "scikit-learn==1.6.1",
    "pandas==2.2.3",
    "numpy==2.1.3",
    "pyyaml==6.0.2",
    "joblib",
]

# Perfil sintético (não é um estudante real) usado como exemplo de entrada do modelo.
# Números como float e ausência como NaN: o MLflow não converte int64 para double ao
# validar o exemplo (no REST o servidor converte pelo esquema).
EXEMPLO_ENTRADA = pd.DataFrame([{
    "fase": 3.0, "idade": 12.0, "anos_no_programa": 2.0, "escola_publica": 1.0,
    "inde": 6.4, "pedra": "Ágata", "iaa": 8.0, "ieg": 6.0, "ips": 6.5, "ipp": 6.8,
    "ida": 5.2, "ipv": 6.1, "ian": 5.0, "mat": 5.0, "por": 5.5, "ing": np.nan,
    "defasagem": -1.0, "inde_ano_anterior": 6.9, "pedra_ano_anterior": "Ágata",
}])


def assinatura() -> ModelSignature:
    entradas = [
        ColSpec("string" if c.tipo == "pedra" else "double", nome, required=c.obrigatorio)
        for nome, c in CONTRATO_ENTRADA.items()
    ]
    saidas = [
        ColSpec("double", "probabilidade_risco"), ColSpec("string", "faixa_risco"),
        ColSpec("boolean", "acima_do_limiar"), ColSpec("string", "principais_fatores"),
        ColSpec("string", "modelo"), ColSpec("string", "aviso"), ColSpec("string", "erro"),
    ]
    return ModelSignature(inputs=Schema(entradas), outputs=Schema(saidas))


def montar_metadados(nome: str, colunas: list[str], treino: pd.DataFrame, alvo: str,
                     threshold: float, versao_gate: int, versao_features: int) -> dict:
    referencia = treino[colunas].median(numeric_only=True).reindex(colunas).fillna(0.0)
    return {
        "identificacao": f"{nome} | features v{versao_features} | gate v{versao_gate}",
        "nome": nome,
        "colunas": colunas,
        "threshold": float(threshold),
        "prevalencia_treino": float(treino[alvo].mean()),
        "referencia": {c: float(v) for c, v in referencia.items()},
        "transicoes_treino": sorted(treino["transicao"].unique().tolist()),
    }


def hash_do_pacote() -> str:
    """SHA-256 do código e das configurações do pacote em execução (rastreia o código exato
    usado no run, mesmo quando o job roda a partir de um wheel)."""
    import hashlib

    arquivos = {
        a.relative_to(PACOTE).as_posix(): a for a in PACOTE.rglob("*")
        if a.suffix in (".py", ".yaml") and "__pycache__" not in a.parts
    }
    config_repo = PACOTE.parents[1] / "config"  # em desenvolvimento a config fica na raiz
    if not (PACOTE / "config").exists() and config_repo.exists():
        arquivos.update({f"config/{a.name}": a for a in config_repo.glob("*.yaml")})
    h = hashlib.sha256()
    for nome in sorted(arquivos):
        h.update(nome.encode())
        h.update(arquivos[nome].read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:  # noqa: BLE001 (no Databricks não há repositório git local)
        return "desconhecido"


def registrar_modelo(modelo, metadados: dict, nome_registro: str | None,
                     requisitos_extras: list[str] | None = None):
    """Loga o wrapper pyfunc no run ativo e, se pedido, registra no Unity Catalog."""
    import joblib

    with tempfile.TemporaryDirectory() as pasta:
        caminho_modelo = Path(pasta) / "modelo.joblib"
        caminho_meta = Path(pasta) / "metadados.json"
        joblib.dump(modelo, caminho_modelo)
        caminho_meta.write_text(json.dumps(metadados, ensure_ascii=False, indent=2),
                                encoding="utf-8")
        return mlflow.pyfunc.log_model(
            artifact_path="modelo",
            python_model=ModeloRiscoQuartzo(),
            artifacts={"modelo": str(caminho_modelo), "metadados": str(caminho_meta)},
            code_paths=[str(PACOTE)],
            signature=assinatura(),
            input_example=EXEMPLO_ENTRADA,
            pip_requirements=REQUISITOS_SERVING + (requisitos_extras or []),
            registered_model_name=nome_registro,
        )


def logar_dict(nome_arquivo: str, conteudo: dict) -> None:
    def converter(valor):
        if isinstance(valor, (np.integer,)):
            return int(valor)
        if isinstance(valor, (np.floating,)):
            return float(valor)
        if isinstance(valor, np.ndarray):
            return valor.tolist()
        return str(valor)

    mlflow.log_text(json.dumps(conteudo, ensure_ascii=False, indent=2, default=converter),
                    nome_arquivo)
