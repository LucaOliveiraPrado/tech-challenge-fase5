"""Radar de Apoio Pedagógico: App de consumo do modelo (F12), no Databricks Apps.

Chama o endpoint de Model Serving, explica a resposta em linguagem simples, mostra
o status do quality gate e registra cada chamada em pm_monitor.log_inferencias.
Todos os perfis de exemplo são sintéticos. A previsão é um sinal de apoio para a
equipe pedagógica, nunca uma decisão sobre o estudante.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem

CONTRATO = json.loads((Path(__file__).parent / "contrato.json").read_text(encoding="utf-8"))
ENDPOINT = os.getenv("SERVING_ENDPOINT", "radar-apoio-pedagogico")
WAREHOUSE = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
CATALOGO = os.getenv("CATALOGO", "workspace")
TABELA_LOG = f"{CATALOGO}.pm_monitor.log_inferencias"
CORES = {"alto": "#c0392b", "medio": "#d68910", "baixo": "#1e8449"}
NOMES_FAIXA = {"alto": "Alta", "medio": "Média", "baixo": "Baixa"}
ORDEM_FAIXAS = ["Baixa", "Média", "Alta"]
NOMES_STATUS_PSI = {"acao": "Ação (PSI ≥ 0,25)", "alerta": "Alerta (0,10 a 0,25)", "ok": "Estável"}
BRASILIA = timezone(timedelta(hours=-3))

st.set_page_config(page_title="Radar de Apoio Pedagógico", page_icon="🧭", layout="wide")


def br(valor: float, casas: int = 1) -> str:
    """Número com vírgula decimal e ponto de milhar, como se escreve em português."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def decimais_br(texto: str) -> str:
    """Troca o ponto decimal por vírgula em textos que vêm do modelo (ex.: 6.10 -> 6,10)."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", texto)


def data_brasilia(iso: str) -> str:
    try:
        momento = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return momento.astimezone(BRASILIA).strftime("%d/%m/%Y %H:%M") + " (Brasília)"
    except ValueError:
        return str(iso)


@st.cache_resource
def cliente() -> WorkspaceClient:
    return WorkspaceClient()


def consultar(sql: str) -> pd.DataFrame:
    resposta = cliente().statement_execution.execute_statement(
        statement=sql, warehouse_id=WAREHOUSE, wait_timeout="30s")
    if not resposta.result or not resposta.manifest:
        return pd.DataFrame()
    colunas = [c.name for c in resposta.manifest.schema.columns]
    return pd.DataFrame(resposta.result.data_array or [], columns=colunas)


def chamar_endpoint(registros: list[dict]) -> tuple[int, dict, float]:
    w = cliente()
    url = f"{w.config.host.rstrip('/')}/serving-endpoints/{ENDPOINT}/invocations"
    inicio = time.perf_counter()
    r = requests.post(url, json={"dataframe_records": registros}, headers=w.config.authenticate(),
                      timeout=120)
    latencia = (time.perf_counter() - inicio) * 1000
    try:
        corpo = r.json()
    except ValueError:
        corpo = {"message": r.text[:300]}
    return r.status_code, corpo, latencia


def registrar(registros: list[dict], status: int, corpo: dict, latencia: float) -> None:
    """Grava uma linha por registro no log (INSERT parametrizado pelo SQL warehouse)."""
    colunas, tipos = CONTRATO["log"]["colunas"], CONTRATO["log"]["tipos_sql"]
    previsoes = corpo.get("predictions") or []
    erro_geral = corpo.get("message") if status >= 400 else None
    id_chamada, agora = str(uuid.uuid4()), datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    grupos, parametros = [], []
    for i, registro in enumerate(registros or [{}]):
        p = previsoes[i] if i < len(previsoes) else {}
        linha = {"id_chamada": id_chamada, "registrado_em": agora, "origem": "app",
                 "endpoint": ENDPOINT, "modelo": p.get("modelo"), "status_http": status,
                 "latencia_ms": round(latencia, 1), "registro_indice": i,
                 "entrada_json": json.dumps(registro, ensure_ascii=False),
                 "probabilidade_risco": p.get("probabilidade_risco"),
                 "faixa_risco": p.get("faixa_risco"), "erro": p.get("erro") or erro_geral}
        marcadores = []
        for c in colunas:
            nome = f"p{i}_{c}"
            marcadores.append(f"CAST(:{nome} AS {tipos[c]})")
            valor = linha.get(c)
            parametros.append(StatementParameterListItem(
                name=nome, value=None if valor is None else str(valor)))
        grupos.append("(" + ", ".join(marcadores) + ")")
    sql = f"INSERT INTO {TABELA_LOG} ({', '.join(colunas)}) VALUES " + ", ".join(grupos)
    cliente().statement_execution.execute_statement(
        statement=sql, warehouse_id=WAREHOUSE, parameters=parametros, wait_timeout="30s")


def chamar_e_registrar(registros: list[dict]) -> tuple[int, dict, float]:
    status, corpo, latencia = chamar_endpoint(registros)
    try:
        registrar(registros, status, corpo, latencia)
    except Exception as erro:  # noqa: BLE001
        st.caption(f"Aviso: a chamada não foi registrada no log ({type(erro).__name__}).")
    return status, corpo, latencia


@st.cache_data(ttl=300)
def status_modelo() -> dict:
    try:
        df = consultar(f"SELECT DISTINCT versao_modelo, gate_status, modo "
                       f"FROM {CATALOGO}.pm_gold.previsoes_lote LIMIT 1")
        return df.iloc[0].to_dict() if not df.empty else {}
    except Exception:  # noqa: BLE001
        return {}


def mostrar_resultado(status: int, corpo: dict, latencia: float) -> None:
    if status >= 400:
        st.error(f"O endpoint recusou a requisição (HTTP {status}). Nada foi previsto.")
        st.code(str(corpo.get("message", corpo))[:600])
        return
    for p in corpo.get("predictions", []):
        if p.get("erro"):
            st.warning(f"Registro inválido, sem previsão: {p['erro']}")
            continue
        faixa = p["faixa_risco"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Chance de Pedra Quartzo no próximo ano",
                  f"{br(100 * p['probabilidade_risco'])}%")
        c2.markdown(f"**Faixa de atenção**<br><span style='font-size:1.6rem;color:{CORES[faixa]}'>"
                    f"● {NOMES_FAIXA[faixa]}</span>", unsafe_allow_html=True)
        c3.metric("Acima do limiar do modelo", "Sim" if p["acima_do_limiar"] else "Não")
        st.markdown("**O que mais pesou nesta estimativa** (associações do modelo, não causas):")
        for fator in p["principais_fatores"].split("; "):
            st.markdown(f"- {decimais_br(fator)}")
        st.info(p["aviso"])
        # O identificador do artefato traz a versão do gate vigente quando ele foi empacotado;
        # o status que vale é o do registro (lido de previsoes_lote), mostrado no aviso do topo.
        partes = [s for s in str(p["modelo"]).split(" | ") if not s.startswith("gate")]
        acordando = " (endpoint saindo do scale-to-zero)" if latencia > 10_000 else ""
        st.caption(f"Modelo: {' · '.join(partes)} · versão {info.get('versao_modelo', '?')} "
                   f"do registro, alias sombra · resposta em {br(latencia, 0)} ms{acordando}")


st.title("🧭 Radar de Apoio Pedagógico")
st.caption("Estimativa de risco de estar na Pedra Quartzo (INDE abaixo de 6,0) no próximo ano, "
           "a partir dos dados do fechamento do PEDE. Projeto educacional do Datathon FIAP.")
info = status_modelo()
if info.get("gate_status") != "aprovado":
    st.warning(
        f"**Versão {info.get('versao_modelo', '?')} em modo {info.get('modo', 'sombra')}: "
        "não aprovada pelo quality gate.** Ela ordena bem os estudantes (PR-AUC 0,58 no teste), "
        "mas não atingiu o recall mínimo exigido (geral e entre as meninas). Use só para "
        "demonstração e acompanhamento; nenhuma decisão deve se basear nela.")

aba_consulta, aba_lote, aba_monitor, aba_uso = st.tabs(
    ["Consultar um perfil", "Lote 2025 (agregado)", "Monitoramento", "Uso responsável"])

with aba_consulta:
    st.subheader("Perfil do estudante no fechamento do ano")
    st.caption("Perfis de exemplo sintéticos: nenhum corresponde a um estudante real.")
    escolha = st.selectbox("Começar a partir de um exemplo", list(CONTRATO["perfis_sinteticos"]))
    base = CONTRATO["perfis_sinteticos"][escolha]
    registro = {}
    with st.form("perfil"):
        colunas = st.columns(4)
        for i, (nome, campo) in enumerate(CONTRATO["campos"].items()):
            alvo = colunas[i % 4]
            rotulo = f"{nome}{'' if campo['obrigatorio'] else ' (opcional)'}"
            if campo["tipo"] == "pedra":
                opcoes = ([] if campo["obrigatorio"] else [None]) + CONTRATO["pedras"]
                atual = base.get(nome)
                registro[nome] = alvo.selectbox(rotulo, opcoes, help=campo["descricao"],
                                                index=opcoes.index(atual) if atual in opcoes else 0)
            else:
                inteiro = campo["tipo"] in ("inteiro", "binario")
                inicial = base.get(nome)
                registro[nome] = alvo.number_input(
                    rotulo, value=None if inicial is None else float(inicial),
                    step=1.0 if inteiro else 0.1,
                    format="%.0f" if inteiro else "%.2f", help=campo["descricao"])
        enviar = st.form_submit_button("Estimar risco", type="primary")
    # Container fixo: o resultado aparece sempre no mesmo lugar e o painel de testes abaixo
    # não muda de posição entre execuções (senão o Streamlit o recria fechado).
    with st.container():
        if enviar:
            mostrar_resultado(*chamar_e_registrar([registro]))

    def _manter_testes_abertos() -> None:
        st.session_state["testes_abertos"] = True

    with st.expander("Testar entradas inválidas (tratamento de erro)",
                     expanded=st.session_state.get("testes_abertos", False)):
        st.caption("Duas camadas de validação: o registro fora da faixa recebe erro individual "
                   "(HTTP 200, sem previsão); o tipo errado é barrado pela assinatura do modelo "
                   "(HTTP 400).")
        c1, c2 = st.columns(2)
        if c1.button("IDA = 15 (fora da faixa de 0 a 10)", on_click=_manter_testes_abertos):
            mostrar_resultado(*chamar_e_registrar([{**base, "ida": 15}]))
        if c2.button("IDA = \"abc\" (texto em campo numérico)", on_click=_manter_testes_abertos):
            mostrar_resultado(*chamar_e_registrar([{**base, "ida": "abc"}]))

with aba_lote:
    st.subheader("Previsões do lote de 2025 para 2026 (modo sombra)")
    st.caption("Só agregados. Grupos com menos de 5 estudantes aparecem como \"<5\" para "
               "evitar identificação.")
    try:
        faixas = consultar(f"SELECT COALESCE(faixa_risco, 'erro') AS faixa_risco, "
                           f"COUNT(*) AS estudantes FROM {CATALOGO}.pm_gold.previsoes_lote "
                           f"GROUP BY 1")
        por_fase = consultar(
            f"SELECT CAST(l.fase AS INT) AS fase, p.faixa_risco, COUNT(*) AS estudantes "
            f"FROM {CATALOGO}.pm_gold.previsoes_lote p JOIN {CATALOGO}.pm_gold.lote_producao l "
            f"ON p.ra = l.ra WHERE p.erro IS NULL GROUP BY 1, 2 ORDER BY 1")
        if not faixas.empty:
            faixas["estudantes"] = faixas["estudantes"].astype(int)
            erros = int(faixas.loc[faixas["faixa_risco"] == "erro", "estudantes"].sum())
            faixas = faixas[faixas["faixa_risco"] != "erro"].copy()
            faixas["faixa"] = faixas["faixa_risco"].map(NOMES_FAIXA)
            total = int(faixas["estudantes"].sum())
            colunas_m = st.columns(4)
            colunas_m[0].metric("Estudantes com previsão", br(total, 0))
            for coluna, nome in zip(colunas_m[1:], ORDEM_FAIXAS, strict=True):
                n = int(faixas.loc[faixas["faixa"] == nome, "estudantes"].sum())
                coluna.metric(f"Faixa {nome.lower()} ({br(100 * n / total)}% do lote)", br(n, 0))
            grafico = alt.Chart(faixas).mark_bar().encode(
                x=alt.X("faixa:N", sort=ORDEM_FAIXAS, title="Faixa de atenção"),
                y=alt.Y("estudantes:Q", title="Estudantes"),
                color=alt.Color("faixa:N", legend=None, scale=alt.Scale(
                    domain=ORDEM_FAIXAS, range=[CORES["baixo"], CORES["medio"], CORES["alto"]])),
                tooltip=[alt.Tooltip("faixa:N", title="Faixa"),
                         alt.Tooltip("estudantes:Q", title="Estudantes")])
            st.altair_chart(grafico, use_container_width=True)
            st.caption(f"Registros recusados pela validação de entrada: {erros}.")
        if not por_fase.empty:
            por_fase["estudantes"] = por_fase["estudantes"].astype(int)
            tabela = por_fase.pivot(index="fase", columns="faixa_risco", values="estudantes")
            tabela = tabela.rename(columns=NOMES_FAIXA).fillna(0).astype(int)
            tabela = tabela.reindex(columns=[c for c in ORDEM_FAIXAS if c in tabela.columns])
            st.markdown("**Por fase (estrutura 2022 a 2024; fase 0 = Alfa)**")
            protegida = tabela.apply(lambda col: col.map(lambda n: "<5" if 0 < n < 5 else str(n)))
            protegida.index.name = "Fase"
            st.dataframe(protegida.reset_index(), use_container_width=True, hide_index=True)
    except Exception as erro:  # noqa: BLE001
        st.error(f"Não foi possível ler as previsões do lote ({type(erro).__name__}).")

with aba_monitor:
    st.subheader("Saúde do modelo e dos dados")
    try:
        ultimo = consultar(f"SELECT execucao_ts, resumo_json FROM "
                           f"{CATALOGO}.pm_monitor.monitoramento_execucoes "
                           f"ORDER BY execucao_ts DESC LIMIT 1")
        if not ultimo.empty:
            resumo = json.loads(ultimo.at[0, "resumo_json"])
            real, sim = resumo["drift_real"], resumo["drift_simulado"]
            st.caption("Última execução do job de monitoramento: "
                       f"{data_brasilia(ultimo.at[0, 'execucao_ts'])}")

            def variacao(pp: float) -> str:
                return f"{'+' if pp >= 0 else '-'}{br(abs(pp))} p.p."

            c1, c2, c3 = st.columns(3)
            c1.metric("Features com drift forte (PSI ≥ 0,25)", len(real["features_em_acao"]))
            c2.metric("Acima do limiar: treino → lote atual",
                      f"{br(100 * real['previsoes']['proporcao_acima_limiar_atual'])}%",
                      variacao(real["previsoes"]["variacao_pp"]), delta_color="inverse")
            c3.metric("Cenário simulado: acima do limiar",
                      f"{br(100 * sim['previsoes']['proporcao_acima_limiar_atual'])}%",
                      variacao(sim["previsoes"]["variacao_pp"]), delta_color="inverse")
            st.markdown("**Maiores mudanças de distribuição (dados reais)**")
            top = pd.DataFrame(real["top5_psi"])
            top["psi"] = top["psi"].map(lambda v: br(float(v), 3))
            top["status"] = top["status"].map(lambda s: NOMES_STATUS_PSI.get(s, s))
            st.dataframe(top.rename(columns={"feature": "Feature", "psi": "PSI",
                                             "status": "Status"}),
                         use_container_width=True, hide_index=True)
            st.caption("PSI muito alto no IPP reflete mudança de cobertura (o indicador falta em "
                       "parte do treino), não de nível. Detalhes em docs/monitoring_plan.md.")
        chamadas = consultar(
            f"SELECT origem, COUNT(DISTINCT id_chamada) AS chamadas, COUNT(*) AS registros, "
            f"ROUND(AVG(latencia_ms)) AS latencia_media_ms, "
            f"SUM(CASE WHEN erro IS NOT NULL THEN 1 ELSE 0 END) AS registros_com_erro "
            f"FROM {TABELA_LOG} GROUP BY origem ORDER BY origem")
        st.markdown("**Chamadas registradas no log** (sem RA nem dado identificável)")
        if not chamadas.empty:
            for coluna in ("chamadas", "registros", "latencia_media_ms", "registros_com_erro"):
                chamadas[coluna] = chamadas[coluna].map(
                    lambda v: "" if v is None else br(float(v), 0))
            chamadas = chamadas.rename(columns={
                "origem": "Origem", "chamadas": "Chamadas", "registros": "Registros",
                "latencia_media_ms": "Latência média (ms)",
                "registros_com_erro": "Registros com erro"})
        st.dataframe(chamadas, use_container_width=True, hide_index=True)
    except Exception as erro:  # noqa: BLE001
        st.error(f"Não foi possível ler o monitoramento ({type(erro).__name__}).")

with aba_uso:
    st.subheader("Como usar com responsabilidade")
    st.markdown(
        "- **É um sinal para iniciar uma conversa**, não um diagnóstico nem uma decisão.\n"
        "- **Nunca** usar para punir, excluir do programa, negar ou retirar bolsa.\n"
        "- A probabilidade tem incerteza: leia junto com a avaliação da equipe e com o contexto "
        "do estudante.\n"
        "- Os fatores mostram em que o modelo se apoiou (associações), não as causas do risco.\n"
        "- O modelo não vale para universitários, formados ou estudantes sem avaliação PEDE.\n"
        "- Os dados são de crianças e adolescentes: siga a LGPD e o ECA; não exporte listas "
        "individuais.\n"
        "- Status atual: versão não aprovada pelo quality gate (modo sombra).")
    st.caption(CONTRATO["aviso"])
