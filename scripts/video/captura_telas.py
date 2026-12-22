"""Captura as telas da Databricks no Chrome de gravação (já logado pelo usuário).

Uso: python captura_telas.py <host> <saida> [nome ...]

Conecta pelo DevTools local (127.0.0.1:9333) ao Chrome aberto com perfil separado, visita cada
página, faz as ações da cena, BORRA todo texto com e-mail, endereço de workspace ou URL de App,
e salva PNG 1920x1080 mais um JSON com a caixa de cada texto pedido (zoom, realce e cursor).
Nada é digitado em campo de login; a sessão é a que o usuário abriu.
"""

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

# Endereço do App fora do repositório: `databricks apps get radar-apoio-pedagogico` mostra a URL.
APP = os.environ.get("RADAR_APP_URL", "")

BORRAR = r"""(() => {
  const re = /@[a-z0-9-]+\.[a-z.]+|dbc-[0-9a-f]{8}-[0-9a-f]{4}|databricksapps\.com/i;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n, c = 0;
  while ((n = w.nextNode())) {
    if (re.test(n.textContent)) { n.parentElement.style.filter = 'blur(8px)'; c++; }
  }
  document.querySelectorAll('input, textarea').forEach(e => {
    if (re.test(e.value || '')) { e.style.filter = 'blur(8px)'; c++; }
  });
  return c;
})()"""


def esperar(pagina, segundos: float = 4) -> None:
    try:
        pagina.wait_for_load_state("networkidle", timeout=20000)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(segundos)


def tentar(acao) -> None:
    try:
        acao()
    except Exception as erro:  # noqa: BLE001
        print(f"    (ação ignorada: {type(erro).__name__})", flush=True)


def fechar_banner(p):
    """Fecha o aviso 'MLflow 3 is available' (o botão não tem rótulo acessível)."""
    tentar(lambda: p.evaluate("""() => {
      const t = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0
                 && e.textContent.trim() === 'MLflow 3 is available');
      let c = t; for (let i = 0; i < 6 && c; i++) { c = c.parentElement;
        const b = c && c.querySelector('button'); if (b) { b.click(); return true; } }
      return false; }"""))
    time.sleep(1)


def expandir_run_pai(p):
    p.get_by_text("oficial_gate_v2").first.wait_for(timeout=30000)
    fechar_banner(p)
    p.evaluate("""() => {
      const a = [...document.querySelectorAll('a, span')].find(e => e.textContent.trim() === 'oficial_gate_v2');
      let linha = a; for (let i = 0; i < 6 && linha; i++) linha = linha.parentElement;
      linha.querySelector('button').click(); }""")
    time.sleep(3)


def app_carregado(p):
    p.get_by_role("button", name="Estimar risco").wait_for(timeout=90000)
    time.sleep(2)


def app_perfil(p):
    app_carregado(p)
    p.get_by_role("combobox").first.click()
    p.get_by_role("option", name="Atenção maior").click()
    time.sleep(2)


def app_resultado(p):
    p.get_by_role("button", name="Estimar risco").click()
    p.get_by_text("Chance de Pedra Quartzo").wait_for(timeout=90000)
    time.sleep(1.5)
    p.get_by_text("O que mais pesou").scroll_into_view_if_needed()
    time.sleep(1)


def app_ida15(p):
    p.get_by_text("Testar entradas inválidas").click()
    time.sleep(1)
    p.get_by_role("button", name="IDA = 15").click()
    p.get_by_text("Registro inválido").wait_for(timeout=60000)
    time.sleep(1.5)
    p.get_by_text("Registro inválido").scroll_into_view_if_needed()


def app_abc(p):
    p.get_by_role("button", name="texto em campo numérico").click()
    p.get_by_text("HTTP 400").wait_for(timeout=60000)
    time.sleep(1.5)
    p.get_by_text("HTTP 400").scroll_into_view_if_needed()


def app_monitor(p):
    p.get_by_role("tab", name="Monitoramento").click()
    p.get_by_text("Chamadas registradas no log").wait_for(timeout=60000)
    time.sleep(2)


TELAS = {
    "job_dados": {"url": "/jobs/1003627889579442/runs/188826838008487",
                  "textos": ["bronze", "silver", "gold", "Succeeded"]},
    "experimento": {"url": "/ml/experiments/2359636149600868", "acao": expandir_run_pai,
                    "textos": ["oficial_gate_v2", "B2_logistica", "C1_rf_folha5_prof6", "B0_prevalencia"]},
    "run_oficial": {"url": "/ml/experiments/2359636149600868/runs/1c6440b21227437c9403eb7ca9601a29",
                    "acao": fechar_banner,
                    "textos": ["git_sha", "versao_gate", "hash_pacote", "versao_dados_delta", "Parameters", "Metrics"]},
    "modelo": {"url": "/explore/data/models/workspace/pm_ml/risco_quartzo_t1",
               "textos": ["Version 1", "Version 2", "Version 3", "sombra", "challenger", "radar-apoio-"]},
    "modelo_v1": {"url": "/explore/data/models/workspace/pm_ml/risco_quartzo_t1/version/1",
                  "textos": ["sombra", "gate_status", "Signature", "Input", "Output", "Source run"]},
    "endpoint": {"url": "/ml/endpoints/radar-apoio-pedagogico",
                 "textos": ["Ready", "Version 1", "Scaled to zero", "status: sombra"]},
    "job_operacao": {"url": "/jobs/279704773041/runs/767281530499914",
                     "textos": ["inferencia_lote", "monitoramento", "Succeeded"]},
    "app_perfil": {"url": APP, "absoluta": True, "acao": app_perfil, "espera": 1,
                   "textos": ["Atenção maior", "Estimar risco", "Versão 1 em modo sombra"]},
    "app_resultado": {"continua": True, "acao": app_resultado, "espera": 0.5,
                      "textos": ["Chance de Pedra Quartzo", "88,5%", "Alta", "O que mais pesou",
                                 "Sinal de apoio"]},
    "app_ida15": {"continua": True, "acao": app_ida15, "espera": 0.5,
                  "textos": ["IDA = 15", "Registro inválido"]},
    "app_abc": {"continua": True, "acao": app_abc, "espera": 0.5,
                "textos": ["texto em campo numérico", "HTTP 400", "Invalid input"]},
    "app_monitor": {"continua": True, "acao": app_monitor, "espera": 0.5,
                    "textos": ["Features com drift forte", "25,1%", "43,6%", "Chamadas registradas no log"]},
}


def caixas(pagina, textos: list[str]) -> dict:
    saida = {}
    for t in textos:
        try:
            saida[t] = pagina.get_by_text(t, exact=False).first.bounding_box(timeout=1500)
        except Exception:  # noqa: BLE001
            saida[t] = None
    return saida


def main() -> None:
    host, saida = sys.argv[1].rstrip("/"), Path(sys.argv[2])
    pedidas = sys.argv[3:] or list(TELAS)
    saida.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        nav = pw.chromium.connect_over_cdp("http://127.0.0.1:9333")
        ctx = nav.contexts[0]
        pagina = next((p for p in ctx.pages if p.url.startswith("http")), None) or ctx.new_page()
        pagina.set_viewport_size({"width": 1920, "height": 1080})
        for nome in pedidas:
            tela = TELAS[nome]
            if not tela.get("continua"):
                url = tela["url"] if tela.get("absoluta") else host + tela["url"]
                pagina.goto(url, wait_until="domcontentloaded")
                esperar(pagina, 3)
            if "acao" in tela:
                tela["acao"](pagina)
            time.sleep(tela.get("espera", 3))
            borrados = pagina.evaluate(BORRAR)
            time.sleep(0.3)
            pagina.screenshot(path=str(saida / f"{nome}.png"))
            info = {"caixas": caixas(pagina, tela["textos"]), "borrados": borrados}
            (saida / f"{nome}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
            achados = sum(1 for c in info["caixas"].values() if c)
            print(f"{nome}: {achados}/{len(tela['textos'])} textos, {borrados} trechos borrados",
                  flush=True)


if __name__ == "__main__":
    main()
