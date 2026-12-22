"""Contrato de entrada e saída do modelo servido (F11, F12) e wrapper MLflow.

O cliente envia os dados de um estudante no fechamento do ano t, em termos
legíveis (fase, Pedra como texto, indicadores). O wrapper:
1. valida cada registro (obrigatórios, tipos, faixas, domínios) e devolve erro
   por registro, sem derrubar o lote;
2. calcula as features com a mesma lógica do treino;
3. devolve probabilidade, faixa de risco, os 3 fatores que mais aumentam o
   risco e um aviso de uso responsável.

A previsão é um sinal de apoio para a equipe pedagógica, nunca uma decisão.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from passos_magicos.data import PEDRA_ORDINAL, normalizar_texto

AVISO = (
    "Sinal de apoio para planejar acompanhamento pedagógico. Não é diagnóstico nem "
    "decisão sobre o estudante e deve ser lido junto com a avaliação da equipe."
)


@dataclass(frozen=True)
class Campo:
    tipo: str  # "numero", "inteiro", "binario" ou "pedra"
    obrigatorio: bool
    minimo: float | None = None
    maximo: float | None = None
    descricao: str = ""


CONTRATO_ENTRADA: dict[str, Campo] = {
    "fase": Campo("inteiro", True, 0, 9, "fase na estrutura 2022 a 2024 (0 = Alfa, 7 = 3º EM)"),
    "idade": Campo("numero", True, 5, 30, "idade em anos"),
    "anos_no_programa": Campo("numero", True, 0, 30, "anos desde o ingresso na associação"),
    "escola_publica": Campo("binario", False, 0, 1, "1 se estuda em escola pública"),
    "inde": Campo("numero", True, 0, 10, "INDE do ano t"),
    "pedra": Campo("pedra", True, descricao="Pedra do ano t: Quartzo, Ágata, Ametista ou Topázio"),
    "iaa": Campo("numero", True, 0, 10, "autoavaliação"),
    "ieg": Campo("numero", True, 0, 10, "engajamento"),
    "ips": Campo("numero", True, 0, 10, "psicossocial"),
    "ipp": Campo("numero", False, 0, 10, "psicopedagógico"),
    "ida": Campo("numero", True, 0, 10, "desempenho acadêmico"),
    "ipv": Campo("numero", True, 0, 10, "ponto de virada"),
    "ian": Campo("numero", True, 0, 10, "adequação de nível"),
    "mat": Campo("numero", False, 0, 10, "nota de matemática"),
    "por": Campo("numero", False, 0, 10, "nota de português"),
    "ing": Campo("numero", False, 0, 10, "nota de inglês"),
    "defasagem": Campo("numero", True, -8, 5, "fase efetiva menos fase ideal"),
    "inde_ano_anterior": Campo("numero", False, 0, 10, "INDE do ano t-1"),
    "pedra_ano_anterior": Campo("pedra", False, descricao="Pedra do ano t-1"),
}

COLUNAS_SAIDA = [
    "probabilidade_risco", "faixa_risco", "acima_do_limiar", "principais_fatores",
    "modelo", "aviso", "erro",
]

ROTULOS = {
    "iaa": "autoavaliação (IAA)", "ieg": "engajamento (IEG)", "ips": "psicossocial (IPS)",
    "ipp": "psicopedagógico (IPP)", "ida": "desempenho acadêmico (IDA)",
    "ipv": "ponto de virada (IPV)", "ian": "adequação de nível (IAN)", "inde": "INDE atual",
    "pedra_ord": "Pedra atual", "mat": "nota de matemática", "por": "nota de português",
    "ing": "nota de inglês", "defasagem": "defasagem", "fase_equiv": "fase", "idade": "idade",
    "anos_no_programa": "anos no programa", "inde_ano_anterior": "INDE do ano anterior",
    "pedra_ano_anterior_ord": "Pedra do ano anterior", "delta_inde": "variação do INDE",
    "escola_publica": "escola pública", "tem_historico": "histórico no programa",
}


def _vazio(valor) -> bool:
    return valor is None or (isinstance(valor, float) and math.isnan(valor))


def validar_registro(registro: dict) -> list[str]:
    """Lista de problemas do registro; vazia se ele é válido."""
    erros = []
    for nome, campo in CONTRATO_ENTRADA.items():
        valor = registro.get(nome)
        if _vazio(valor):
            if campo.obrigatorio:
                erros.append(f"{nome}: campo obrigatório ausente")
            continue
        if campo.tipo == "pedra":
            if normalizar_texto(valor) not in PEDRA_ORDINAL:
                erros.append(f"{nome}: '{valor}' não é uma Pedra válida")
            continue
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            erros.append(f"{nome}: '{valor}' não é numérico")
            continue
        if math.isnan(numero) or math.isinf(numero):
            erros.append(f"{nome}: valor inválido")
            continue
        if campo.tipo == "inteiro" and not float(numero).is_integer():
            erros.append(f"{nome}: deve ser inteiro")
        if campo.tipo == "binario" and numero not in (0.0, 1.0):
            erros.append(f"{nome}: deve ser 0 ou 1")
        if campo.minimo is not None and not (campo.minimo <= numero <= campo.maximo):
            erros.append(f"{nome}: {numero:g} fora da faixa {campo.minimo:g} a {campo.maximo:g}")
    return erros


def entrada_para_features(entrada: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Converte registros válidos do contrato nas features do modelo (mesma lógica do treino)."""
    def num(nome):
        if nome not in entrada:
            return pd.Series(np.nan, index=entrada.index)
        return pd.to_numeric(entrada[nome], errors="coerce").astype(float)

    def pedra(nome):
        if nome not in entrada:
            return pd.Series(np.nan, index=entrada.index)
        return entrada[nome].map(lambda v: PEDRA_ORDINAL.get(normalizar_texto(v), np.nan))

    f = pd.DataFrame(index=entrada.index)
    for nome in ("iaa", "ieg", "ips", "ipp", "ida", "ipv", "ian", "inde", "mat", "por", "ing",
                 "defasagem", "idade", "anos_no_programa", "inde_ano_anterior"):
        f[nome] = num(nome)
    f["fase_equiv"] = num("fase")
    f["pedra_ord"] = pedra("pedra").astype(float)
    f["pedra_ano_anterior_ord"] = pedra("pedra_ano_anterior").astype(float)
    f["delta_inde"] = f["inde"] - f["inde_ano_anterior"]
    f["escola_publica"] = num("escola_publica")
    f["tem_historico"] = (
        f["inde_ano_anterior"].notna() | f["pedra_ano_anterior_ord"].notna()
    ).astype(float)
    return f[colunas]


PEDRA_TEXTO = {0: "Quartzo", 1: "Ágata", 2: "Ametista", 3: "Topázio"}


def silver_para_contrato(linhas: pd.DataFrame) -> pd.DataFrame:
    """Linhas da tabela silver (um ano) no formato do contrato de entrada do endpoint.

    Usada na inferência em lote, para que o lote e o endpoint passem pelo mesmo wrapper.
    """
    def pedra_texto(v):
        return PEDRA_TEXTO.get(PEDRA_ORDINAL.get(normalizar_texto(v)), None)

    saida = pd.DataFrame({
        "fase": linhas["fase_equiv"].astype(float),
        "idade": linhas["idade"].astype(float),
        "anos_no_programa": linhas["anos_no_programa"].astype(float),
        "escola_publica": (linhas["instituicao"] == "publica").astype(float).where(
            linhas["instituicao"].notna()),
        "inde": linhas["inde"].astype(float),
        "pedra": linhas["pedra"].map(pedra_texto),
        **{c: linhas[c].astype(float) for c in ("iaa", "ieg", "ips", "ipp", "ida", "ipv", "ian",
                                                "mat", "por", "ing", "defasagem")},
        "inde_ano_anterior": linhas["inde_ano_anterior_planilha"].astype(float),
        "pedra_ano_anterior": linhas["pedra_ano_anterior_planilha"].map(pedra_texto),
    })
    return saida[list(CONTRATO_ENTRADA)].reset_index(drop=True)


def faixa_risco(p: float, prevalencia: float, threshold: float) -> str:
    if p >= threshold:
        return "alto"
    if p >= prevalencia:
        return "medio"
    return "baixo"


def fatores_que_aumentam_risco(modelo, X: pd.DataFrame, referencia: dict[str, float],
                               n: int = 3) -> list[list[str]]:
    """Explicação por substituição: quanto a probabilidade cai se cada feature volta ao
    valor típico do treino (mediana). As maiores quedas são os fatores que mais pesam.
    Descreve associações do modelo, não causas.
    """
    p_base = modelo.predict_proba(X)[:, 1]
    efeitos = np.zeros((len(X), X.shape[1]))
    for j, coluna in enumerate(X.columns):
        alterado = X.copy()
        alterado[coluna] = referencia[coluna]
        efeitos[:, j] = p_base - modelo.predict_proba(alterado)[:, 1]
        efeitos[X[coluna].isna().to_numpy(), j] = 0.0
    saida = []
    for i in range(len(X)):
        ordem = np.argsort(-efeitos[i])
        itens = []
        for j in ordem[:n]:
            if efeitos[i, j] <= 0.005:
                break
            coluna = X.columns[j]
            valor = X.iloc[i, j]
            itens.append(f"{ROTULOS.get(coluna, coluna)} ({valor:.2f}) aumenta o risco "
                         f"em {100 * efeitos[i, j]:.1f} p.p.")
        saida.append(itens or ["nenhum fator se destaca em relação ao perfil típico"])
    return saida


def prever(modelo, entrada: pd.DataFrame, metadados: dict) -> pd.DataFrame:
    """Valida, transforma, prevê e explica. Registros inválidos recebem só o campo 'erro'."""
    entrada = entrada.reset_index(drop=True)
    erros = [validar_registro(r) for r in entrada.to_dict(orient="records")]
    validos = [i for i, e in enumerate(erros) if not e]
    saida = pd.DataFrame({
        "probabilidade_risco": [None] * len(entrada),
        "faixa_risco": [None] * len(entrada),
        "acima_do_limiar": [None] * len(entrada),
        "principais_fatores": [None] * len(entrada),
        "modelo": metadados["identificacao"],
        "aviso": AVISO,
        "erro": ["; ".join(e) if e else None for e in erros],
    }, columns=COLUNAS_SAIDA).astype(object)
    if validos:
        X = entrada_para_features(entrada.loc[validos], metadados["colunas"])
        p = modelo.predict_proba(X)[:, 1]
        fatores = fatores_que_aumentam_risco(modelo, X, metadados["referencia"])
        for k, i in enumerate(validos):
            saida.at[i, "probabilidade_risco"] = round(float(p[k]), 4)
            saida.at[i, "faixa_risco"] = faixa_risco(
                p[k], metadados["prevalencia_treino"], metadados["threshold"]
            )
            saida.at[i, "acima_do_limiar"] = bool(p[k] >= metadados["threshold"])
            saida.at[i, "principais_fatores"] = "; ".join(fatores[k])
    return saida


def verificar_contrato(modelo, metadados: dict, exemplo: dict) -> dict:
    """Critério A7 do gate: o modelo treinado respeita o contrato com casos reais de uso.

    `exemplo` é um registro sintético válido. Devolve cada checagem e o resultado geral.
    """
    def rodar(registros):
        return prever(modelo, pd.DataFrame(registros), metadados)

    sem_ida = {k: v for k, v in exemplo.items() if k != "ida"}
    valido = rodar([exemplo]).iloc[0]
    lote = rodar([exemplo, {**exemplo, "ida": 15.0}, exemplo])
    checagens = {
        "valido_tem_probabilidade_entre_0_e_1": valido["erro"] is None
        and 0.0 <= float(valido["probabilidade_risco"]) <= 1.0,
        "valido_tem_faixa_e_fatores": valido["faixa_risco"] in ("baixo", "medio", "alto")
        and bool(valido["principais_fatores"]),
        "valido_tem_aviso": valido["aviso"] == AVISO,
        "fora_da_faixa_gera_erro": "ida" in (
            rodar([{**exemplo, "ida": 15.0}]).iloc[0]["erro"] or ""),
        "pedra_invalida_gera_erro": "pedra" in (
            rodar([{**exemplo, "pedra": "Diamante"}]).iloc[0]["erro"] or ""),
        "obrigatorio_ausente_gera_erro": "ida" in (rodar([sem_ida]).iloc[0]["erro"] or ""),
        "lote_misto_isola_o_invalido": lote["erro"].isna().tolist() == [True, False, True],
    }
    try:
        from mlflow.models.utils import _enforce_schema

        from passos_magicos.tracking import assinatura

        try:
            _enforce_schema(pd.DataFrame([{**exemplo, "ida": "abc"}]), assinatura().inputs)
            checagens["assinatura_barra_texto_em_numero"] = False
        except Exception:  # noqa: BLE001
            checagens["assinatura_barra_texto_em_numero"] = True
    except ImportError:  # pragma: no cover
        pass
    return {"aprovado": all(checagens.values()), "checagens": checagens}


try:  # o wrapper só existe onde o MLflow está instalado (treino e serving)
    import mlflow.pyfunc

    class ModeloRiscoQuartzo(mlflow.pyfunc.PythonModel):
        """Wrapper servido no Model Serving e usado na inferência em lote."""

        def load_context(self, context):
            import joblib

            self.modelo = joblib.load(context.artifacts["modelo"])
            with open(context.artifacts["metadados"], encoding="utf-8") as arquivo:
                self.metadados = json.load(arquivo)

        def predict(self, context, model_input, params=None):
            if not isinstance(model_input, pd.DataFrame):
                model_input = pd.DataFrame(model_input)
            if model_input.empty:
                raise ValueError("a requisição não tem registros")
            return prever(self.modelo, model_input, self.metadados)

except ImportError:  # pragma: no cover
    ModeloRiscoQuartzo = None
