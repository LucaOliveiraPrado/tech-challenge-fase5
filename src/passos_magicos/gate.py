"""Quality gate (Requisito 6): aplica os critérios congelados em config/quality_gate.yaml.

O gate recebe métricas já calculadas e devolve, para cada critério, o valor
medido, o limite e o resultado. Métrica ausente reprova o critério (falha
fechada): nada é promovido por falta de evidência.
"""

from __future__ import annotations

import operator
from pathlib import Path

import yaml

from passos_magicos.features import caminho_config

GATE_PADRAO = caminho_config("quality_gate.yaml")

OPERADORES = {
    ">=": operator.ge,
    ">": operator.gt,
    "<=": operator.le,
    "<": operator.lt,
    "==": operator.eq,
}


def carregar_gate(caminho: str | Path = GATE_PADRAO) -> dict:
    gate = yaml.safe_load(Path(caminho).read_text(encoding="utf-8"))
    for grupo in ("criterios_absolutos", "criterio_superioridade"):
        for cid, crit in gate[grupo].items():
            if crit["operador"] not in OPERADORES:
                raise ValueError(f"operador inválido em {cid}: {crit['operador']}")
    return gate


def _avaliar(cid: str, crit: dict, metricas: dict) -> dict:
    valor = metricas.get(crit["metrica"])
    resultado = {
        "id": cid,
        "descricao": crit["descricao"],
        "metrica": crit["metrica"],
        "operador": crit["operador"],
        "limite": crit["limite"],
        "valor": valor,
    }
    if valor is None:
        return {**resultado, "aprovado": False, "motivo": "métrica ausente"}
    aprovado = bool(OPERADORES[crit["operador"]](valor, crit["limite"]))
    if aprovado and crit.get("exige_limite_inferior_ic_positivo"):
        ic_inferior = metricas.get(f"ic_inferior_{crit['metrica']}")
        resultado["ic_inferior"] = ic_inferior
        if ic_inferior is None or ic_inferior <= 0:
            return {**resultado, "aprovado": False,
                    "motivo": "limite inferior do IC não é positivo"}
    return {**resultado, "aprovado": aprovado}


def avaliar_criterios(metricas: dict, gate: dict, superioridade: bool = False) -> dict:
    criterios = [_avaliar(cid, c, metricas) for cid, c in gate["criterios_absolutos"].items()]
    if superioridade:
        criterios += [
            _avaliar(cid, c, metricas) for cid, c in gate["criterio_superioridade"].items()
        ]
    return {
        "aprovado": all(c["aprovado"] for c in criterios),
        "criterios": criterios,
        "reprovados": [c["id"] for c in criterios if not c["aprovado"]],
    }


def decidir_promocao(metricas_candidato: dict, metricas_logistico: dict, gate: dict) -> dict:
    """Aplica a política de promoção: candidato com superioridade, depois B2, depois nenhum."""
    candidato = avaliar_criterios(metricas_candidato, gate, superioridade=True)
    logistico = avaliar_criterios(metricas_logistico, gate, superioridade=False)
    if candidato["aprovado"]:
        promovido = "candidato"
    elif logistico["aprovado"]:
        promovido = "baseline_logistico"
    else:
        promovido = None
    return {
        "versao_gate": gate["versao"],
        "promovido": promovido,
        "candidato": candidato,
        "baseline_logistico": logistico,
    }
