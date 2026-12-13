"""Gera as tabelas numéricas do README a partir de reports/*.json (F15).

Uso:
    uv run python scripts/gerar_readme.py              # reescreve os blocos do README.md
    uv run python scripts/gerar_readme.py --verificar  # falha se o README divergir dos JSON
    uv run python scripts/gerar_readme.py --saida outro.md

Cada bloco fica entre os marcadores <!-- gerado:NOME --> e <!-- /gerado:NOME -->.
O texto fora dos marcadores é escrito à mão; os números dentro deles nunca são.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NOMES_MODELOS = {
    "B0_prevalencia": ("B0 prevalência constante", "baseline"),
    "B1a_persistencia": ("B1a persistência (Quartzo em t continua)", "regra"),
    "B1b_menor_inde": ("B1b menor INDE primeiro", "regra"),
    "B2_logistica": ("B2 regressão logística", "baseline do gate"),
    "C1_rf_folha5_prof6": ("C1 Random Forest (folha 5, prof. 6)", "candidato"),
}
NOMES_FAIXAS = {"baixo": "baixa", "medio": "média", "alto": "alta"}
NOMES_CASOS = {
    "valido_perfil_intermediario": "perfil válido intermediário",
    "valido_perfil_risco_alto": "perfil válido de risco alto",
    "valido_perfil_risco_baixo": "perfil válido de risco baixo",
    "invalido_fora_da_faixa": "IDA fora da faixa 0 a 10",
    "invalido_pedra_inexistente": "Pedra inexistente",
    "invalido_texto_em_campo_numerico": "texto em campo numérico",
    "invalido_obrigatorio_ausente": "campo obrigatório ausente",
    "lote_misto": "lote com 2 válidos e 1 inválido",
    "requisicao_vazia": "requisição vazia",
}
OPERADORES = {">=": "≥", "<=": "≤", ">": ">", "==": "="}


def br(valor: float, casas: int = 1) -> str:
    texto = f"{float(valor):,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(valor: float, casas: int = 1) -> str:
    return f"{br(100 * float(valor), casas)}%"


def pontos(valor: float) -> str:
    """Variação em pontos percentuais com sinal explícito."""
    return f"{'+' if float(valor) >= 0 else '-'}{br(abs(float(valor)))} p.p."


def transicao(texto: str) -> str:
    return texto.replace("->", "→")


def ler(nome: str, raiz: Path = RAIZ) -> dict:
    return json.loads((raiz / "reports" / nome).read_text(encoding="utf-8"))


def bloco_dados(raiz: Path) -> str:
    q = ler("qualidade_dados.json", raiz)
    alvo = ler("analise_alvo.json", raiz)
    treino, teste = q["conjuntos"]["treino"], q["conjuntos"]["teste"]
    funil = q["funil_populacao"]
    r2 = [v["r2_regressao_linear"] for v in alvo["reconstrucao_inde_mesmo_ano"].values()]
    pv = alvo["alvos"]["H2_ponto_virada_t1"]["rotulos_preenchidos_por_ano"]
    qual = q["qualidade"]
    linhas = [
        ("Linhas da base harmonizada (abas 2022 a 2025)", br(qual["linhas_entrada"], 0)),
        ("Linhas em quarentena por regra crítica",
         f"{qual['linhas_quarentena']} (limite {pct(qual['limite_quarentena'], 0)})"),
        ("Pares (t, t+1) ligados entre anos", br(funil["pares_ligados"], 0)),
        ("Pares na população final", br(funil["apos_exigir_pedra_em_t1"], 0)),
        (f"Treino ({', '.join(transicao(t) for t in treino['transicoes'])})",
         f"{br(treino['linhas'], 0)} pares, {br(treino['estudantes'], 0)} estudantes, "
         f"{treino['positivos']} positivos ({pct(treino['prevalencia'])})"),
        (f"Teste fora do tempo ({', '.join(transicao(t) for t in teste['transicoes'])})",
         f"{br(teste['linhas'], 0)} pares, {teste['positivos']} positivos "
         f"({pct(teste['prevalencia'])})"),
        ("R² ao reconstruir o INDE pelos indicadores do mesmo ano",
         f"{br(min(r2), 3)} a {br(max(r2), 3)} (por isso o alvo é o ano seguinte)"),
        ("Ponto de Virada preenchido por ano (alvo H2)",
         ", ".join(f"{ano}: {n}" for ano, n in pv.items()) + " (H2 inviável)"),
    ]
    corpo = "\n".join(f"| {a} | {b} |" for a, b in linhas)
    return f"| Item | Valor |\n|---|---|\n{corpo}"


def bloco_modelos(raiz: Path) -> str:
    r = ler("relatorio_oficial.json", raiz)
    cabecalho = ("| Modelo | Papel | PR-AUC na validação cruzada | PR-AUC no teste (IC 95%) | "
                 "ROC-AUC | Recall no threshold | Precisão no threshold | "
                 "Recall nos 50 primeiros |\n|---|---|---|---|---|---|---|---|")
    linhas = []
    for chave, (nome, papel) in NOMES_MODELOS.items():
        t = r["teste"][chave]
        ic = t["ic_pr_auc"]
        intervalo = f"{br(ic['ic_inferior'], 3)} a {br(ic['ic_superior'], 3)}"
        linhas.append(
            f"| {nome} | {papel} | {br(r['cv'][chave]['pr_auc_media'], 3)} | "
            f"{br(ic['estimativa'], 3)} ({intervalo}) | "
            f"{br(t['ordenacao']['roc_auc'], 3)} | {br(t['threshold']['recall'], 3)} | "
            f"{br(t['threshold']['precisao'], 3)} | {br(t['recall_em_k']['50']['recall'], 2)} |")
    ganho = r["ganho_sobre_referencia"]
    prevalencia = r["teste"]["B2_logistica"]["ordenacao"]["prevalencia"]
    rodape = (f"\nPrevalência no teste: {pct(prevalencia)}. "
              f"Ganho de PR-AUC do candidato sobre a B2 no teste: {br(ganho['diferenca'], 3)} "
              f"(IC 95% de {br(ganho['ic_inferior'], 3)} a {br(ganho['ic_superior'], 3)}, "
              f"bootstrap pareado).")
    return cabecalho + "\n" + "\n".join(linhas) + "\n" + rodape


def _valor_criterio(c: dict) -> str:
    if isinstance(c["valor"], bool):
        return "sim" if c["valor"] else "não"
    return br(c["valor"], 3)


def _limite(c: dict) -> str:
    limite = c["limite"]
    texto = ("verdadeiro" if limite else "falso") if isinstance(limite, bool) else br(limite, 2)
    return f"{OPERADORES.get(c['operador'], c['operador'])} {texto}"


def bloco_gate(raiz: Path) -> str:
    r = ler("relatorio_oficial.json", raiz)
    decisao = r["decisao_gate"]
    b2 = {c["id"]: c for c in decisao["baseline_logistico"]["criterios"]}
    rf = {c["id"]: c for c in decisao["candidato"]["criterios"]}
    linhas = ["| Critério | O que mede | Limite | B2 regressão logística | C1 Random Forest |",
              "|---|---|---|---|---|"]
    for cid, c in rf.items():
        def celula(criterios: dict, cid: str = cid) -> str:
            if cid not in criterios:
                return "não se aplica"
            x = criterios[cid]
            return f"{_valor_criterio(x)} ({'aprovado' if x['aprovado'] else '**reprovado**'})"
        descricao = c["descricao"].split(";")[0]
        linhas.append(f"| {cid} | {descricao} | {_limite(c)} | {celula(b2)} | {celula(rf)} |")
    promovido = decisao["promovido"] or "nenhuma versão"
    linhas.append(
        f"\nGate versão {decisao['versao_gate']}. Versão promovida: **{promovido}**. "
        f"Reprovados: B2 em {', '.join(decisao['baseline_logistico']['reprovados'])}; "
        f"C1 em {', '.join(decisao['candidato']['reprovados'])}.")
    return "\n".join(linhas)


def bloco_endpoint(raiz: Path) -> str:
    s = ler("smoke_test_endpoint.json", raiz)
    linhas = ["| Caso | HTTP esperado | HTTP obtido | Conforme |", "|---|---|---|---|"]
    for caso in s["resultados"]:
        nome = NOMES_CASOS.get(caso["caso"], caso["caso"].replace("_", " "))
        linhas.append(f"| {nome} | {caso['status_esperado']} | "
                      f"{caso['status']} | {'sim' if caso['conforme'] else 'não'} |")
    linhas.append(f"\n{s['conformes']} de {s['casos']} casos conforme o esperado; latência "
                  f"mediana de {s['latencia_ms_mediana']} ms e máxima de {s['latencia_ms_max']} ms "
                  f"com o endpoint aquecido.")
    return "\n".join(linhas)


def bloco_operacao(raiz: Path) -> str:
    o = ler("operacao.json", raiz)
    lote = {linha["faixa_risco"]: int(linha["estudantes"]) for linha in o["lote"]}
    info = o["lote"][0]
    resumo = o["monitoramento"]["resumo"]
    real, sim = resumo["drift_real"]["previsoes"], resumo["drift_simulado"]["previsoes"]
    alertas: dict[str, dict[str, int]] = {}
    for a in o["alertas_ultima_execucao"]:
        alertas.setdefault(a["cenario"], {})[a["severidade"]] = int(a["alertas"])

    def resumo_alertas(cenario: str) -> str:
        sev = alertas.get(cenario, {})
        return f"{sum(sev.values())} ({sev.get('acao', 0)} ação, {sev.get('alerta', 0)} alerta)"

    primeira_app = o["chamadas_app"][0]["latencia_ms"] if o.get("chamadas_app") else None
    linhas = [
        "| Item | Valor |", "|---|---|",
        f"| Lote 2025 (versão {info['versao_modelo']}, alias `{info['alias']}`, gate "
        f"{info['gate_status']}) | {br(sum(lote.values()), 0)} estudantes: "
        + ", ".join(f"{br(lote[f], 0)} {NOMES_FAIXAS[f]}" for f in ("baixo", "medio", "alto")
                    if f in lote) + " |",
        f"| Features com drift forte (PSI ≥ 0,25) | "
        f"{len(resumo['drift_real']['features_em_acao'])} |",
        f"| Previsões acima do limiar: treino → lote 2025 | "
        f"{pct(real['proporcao_acima_limiar_referencia'])} → "
        f"{pct(real['proporcao_acima_limiar_atual'])} ({pontos(real['variacao_pp'])}) |",
        f"| Drift simulado: previsões acima do limiar | "
        f"{pct(sim['proporcao_acima_limiar_atual'])} ({pontos(sim['variacao_pp'])}) |",
        f"| Alertas da última execução | real: {resumo_alertas('real')}; simulado: "
        f"{resumo_alertas('simulado')} |",
    ]
    if primeira_app is not None:
        linhas.append(f"| Primeira chamada do App com o endpoint em scale-to-zero | "
                      f"{br(float(primeira_app) / 1000, 0)} s |")
    linhas += ["", "| Origem no log | Chamadas | Registros | Registros recusados | "
               "Latência mediana |", "|---|---|---|---|---|"]
    for item in o["log_inferencias"]:
        latencia = br(float(item["latencia_mediana_ms"]), 0)
        registros = br(int(item["registros"]), 0)
        linhas.append(f"| {item['origem']} | {item['chamadas']} | {registros} | "
                      f"{item['registros_com_erro']} | {latencia} ms |")
    return "\n".join(linhas)


BLOCOS = {
    "dados": bloco_dados,
    "modelos": bloco_modelos,
    "gate": bloco_gate,
    "endpoint": bloco_endpoint,
    "operacao": bloco_operacao,
}


def aplicar(texto: str, raiz: Path = RAIZ) -> str:
    """Substitui o conteúdo de cada bloco marcado pelo gerado a partir dos JSON."""
    for nome, gerar in BLOCOS.items():
        padrao = re.compile(rf"(<!-- gerado:{nome} -->\n)(?:.*?\n)?(<!-- /gerado:{nome} -->)",
                            re.S)
        if not padrao.search(texto):
            raise ValueError(f"marcador do bloco '{nome}' ausente no README")
        texto = padrao.sub(lambda m, g=gerar: m.group(1) + g(raiz) + "\n" + m.group(2), texto)
    return texto


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--readme", default=str(RAIZ / "README.md"))
    parser.add_argument("--saida", default=None, help="padrão: o próprio README")
    parser.add_argument("--verificar", action="store_true")
    args = parser.parse_args(argv)
    atual = Path(args.readme).read_text(encoding="utf-8")
    novo = aplicar(atual)
    if args.verificar:
        if novo != atual:
            print("README.md diverge de reports/*.json: rode scripts/gerar_readme.py")
            return 1
        print("README.md consistente com reports/*.json")
        return 0
    Path(args.saida or args.readme).write_text(novo, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
