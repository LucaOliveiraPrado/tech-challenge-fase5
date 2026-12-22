"""Renderiza as cenas de slide do vídeo, com cada elemento entrando no tempo da fala.

Uso: python render_slides.py <cenas.json> <saida> [bloco ...]

Para cada bloco, lê a transcrição tratada (tempo por palavra) e o WAV tratado, monta as
cenas de slide em um Chromium (1920x1080), anima cada elemento a partir da palavra-chave e
grava um MP4 por cena, com a lista de durações em <saida>/<bloco>.json.
"""

import json
import subprocess
import sys
import unicodedata
from pathlib import Path

from playwright.sync_api import sync_playwright

VIDEO = Path(__import__("os").environ.get("VIDEO_TRABALHO", Path(__file__).resolve().parents[1]))
DECK = VIDEO.parent / "deck" / "project"
# O chrome.exe do Playwright desta máquina está corrompido ("configuração lado a lado");
# o headless shell da mesma versão funciona para renderizar.
CHROME = (Path.home() / "AppData/Local/ms-playwright/chromium_headless_shell-1248"
          / "chrome-headless-shell-win64/chrome-headless-shell.exe")
FPS = 30
DUR = {"entra": 0.45, "realce": 0.8, "surge": 0.5}
ANTECIPA = 0.6  # a animação começa antes da palavra: a informação já está na tela quando é dita
LEITURA = 2.5  # segundos de leitura depois da última animação de cada cena
CAUDA = 0.8  # tempo extra no fim do bloco, antes da transição
XF_CENA = 0.4  # esmaecimento cruzado entre cenas do mesmo bloco (a cena anterior dura isso a mais)
BLOBS = {"/_blob/49a00feab272219d47456d3b7c276b51": VIDEO / "assets" / "curvas_pr.png"}
FONTES = ("https://fonts.googleapis.com/css2?family=Domine:wght@400..700"
          "&family=Nunito+Sans:wght@400;600;700&display=swap")


def icone(svg: str) -> str:
    dados = svg.replace('"', "'").replace("#", "%23")
    return f'url("data:image/svg+xml;utf8,{dados}")'


_T = "fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'"
ICONES = {
    "Lock": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><rect x='5' y='11' width='14' height='10' rx='2'/><path d='M8 11V7a4 4 0 0 1 8 0v4'/></svg>",
    "Settings": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><circle cx='12' cy='12' r='3'/><path d='M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1'/></svg>",
    "CheckCircle": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><circle cx='12' cy='12' r='9'/><path d='M8 12.5l2.7 2.7L16 9.8'/></svg>",
    "Link": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><path d='M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1'/><path d='M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1'/></svg>",
    "Users": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><circle cx='9' cy='8' r='3.5'/><path d='M2.5 20a6.5 6.5 0 0 1 13 0'/><path d='M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14a6.5 6.5 0 0 1 3.5 6'/></svg>",
    "Code": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><path d='M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16'/></svg>",
    "Database": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_T}><ellipse cx='12' cy='5' rx='8' ry='3'/><path d='M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5'/><path d='M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'/></svg>",
}

CSS_VIDEO = """
html, body { margin: 0; padding: 0; background: #16233A; }
p, h1, h2, h3, ul, ol, table { margin: 0; }
section { width: 1920px; height: 1080px; position: relative; overflow: hidden; }
aside { display: none; }
table { border-collapse: collapse; }
.tabela th, .tabela td { padding: 0.35em 0.6em; border-bottom: 2px solid #E3DACA; }
.tabela tr:first-child th { border-bottom: 2px solid #C9BEA9; }
x-icon { display: block; background-color: currentColor; -webkit-mask-size: contain;
         -webkit-mask-repeat: no-repeat; -webkit-mask-position: center; }
x-shape { display: block; }
x-shape[kind="arrow-right"] { clip-path: polygon(0 35%, 60% 35%, 60% 0, 100% 50%, 60% 100%, 60% 65%, 0 65%); }
@keyframes v-entra { from { opacity: 0; transform: translateY(32px); } to { opacity: 1; transform: none; } }
@keyframes v-surge { from { opacity: 0; } to { opacity: 1; } }
@keyframes v-realce {
  0% { box-shadow: 0 0 0 0 rgba(232,168,76,0); }
  35% { box-shadow: 0 0 0 10px rgba(232,168,76,0.95); }
  100% { box-shadow: 0 0 0 6px rgba(232,168,76,0.85); } }
@keyframes v-linha { 0% { background-color: rgba(232,168,76,0); }
  35% { background-color: rgba(232,168,76,0.75); } 100% { background-color: rgba(232,168,76,0.45); } }
"""

# Monta a lista de animações de cada elemento (um elemento pode entrar e depois ser realçado).
# Dentro de uma função: a mesma página recebe várias cenas, e um `const` global na segunda carga
# daria "already declared" e deixaria a cena sem as animações.
JS_CUES = """(() => {
const cues = __CUES__;
document.querySelectorAll('.entra').forEach(e => e.classList.remove('entra'));
const dur = {entra: 450, surge: 500, realce: 800};
const porElemento = new Map();
for (const [sel, t, efeito] of cues) {
  const alvos = document.querySelectorAll(sel);
  if (!alvos.length) throw new Error('seletor sem elemento: ' + sel);
  alvos.forEach(el => {
    const linha = el.tagName === 'TR';
    (linha ? [...el.children] : [el]).forEach(x => {
      if (!porElemento.has(x)) porElemento.set(x, []);
      const nome = linha && efeito === 'realce' ? 'v-linha' : 'v-' + efeito;
      const curva = efeito === 'entra' ? 'cubic-bezier(.2,.7,.2,1)' : 'ease-out';
      porElemento.get(x).push(`${nome} ${dur[efeito]}ms ${curva} ${t}s both`);
    });
  });
}
porElemento.forEach((lista, el) => { el.style.animation = lista.join(', '); });
document.body.dataset.cuesOk = String(porElemento.size);
})();
"""


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower().strip(".,?!;:\"'()")


def achar(palavras: list[dict], chave: str, depois: float) -> float:
    alvo = normalizar(chave)
    for p in palavras:
        if p["inicio"] >= depois - 0.01 and normalizar(p["palavra"]).startswith(alvo):
            return p["inicio"]
    raise ValueError(f"palavra '{chave}' não encontrada depois de {depois:.2f}s")


def quando(espec: str, palavras: list[dict], inicio_cena: float) -> float:
    """'@1.2' = segundos desde o início da cena; 'palavra' ou 'palavra+0.8' = tempo da fala."""
    if espec.startswith("@"):
        return float(espec[1:])
    chave, _, ajuste = espec.partition("+")
    return achar(palavras, chave, inicio_cena) - inicio_cena + (float(ajuste) if ajuste else 0) - ANTECIPA


def html_cena(slide: str, cues: list[tuple[str, float, str]]) -> str:
    corpo = (DECK / "slides" / f"{slide}.html").read_text(encoding="utf-8")
    for blob, arquivo in BLOBS.items():
        corpo = corpo.replace(blob, arquivo.as_uri())
    css_deck = (DECK / "deck.css").read_text(encoding="utf-8")
    css_icones = "\n".join(
        f'x-icon[name="{n}"] {{ -webkit-mask-image: {icone(s)}; }}' for n, s in ICONES.items())
    script = JS_CUES.replace("__CUES__", json.dumps([[sel, round(t, 3), ef] for sel, t, ef in cues]))
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{FONTES}">
<style>{css_deck}\n{CSS_VIDEO}\n{css_icones}</style></head>
<body>{corpo}
<script>{script}</script></body></html>"""


def renderizar(pagina, html: str, duracao: float, cues, pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    # abrir de arquivo (e não por set_content) para as imagens file:// carregarem
    arquivo = pasta / "cena.html"
    arquivo.write_text(html, encoding="utf-8")
    pagina.goto(arquivo.as_uri(), wait_until="networkidle")
    pagina.evaluate("document.fonts.ready")
    pagina.wait_for_function("() => [...document.images].every(i => i.complete && i.naturalWidth > 0)")
    # trava de segurança: a cena só segue se o script das animações rodou
    if cues and not pagina.evaluate("document.body.dataset.cuesOk"):
        raise RuntimeError(f"animações não aplicadas em {pasta.name}")
    janelas = [(t, t + DUR[e]) for _, t, e in cues]
    n = max(1, round(duracao * FPS))
    quadros, ultimo = [], None
    for k in range(n):
        t = k / FPS
        ativo = k == 0 or any(a - 1 / FPS <= t <= b + 1 / FPS for a, b in janelas)
        if ativo:
            pagina.evaluate(f"document.getAnimations().forEach(a => {{ a.pause(); a.currentTime = {t * 1000}; }})")
            ultimo = pasta / f"q{k:05d}.png"
            pagina.screenshot(path=str(ultimo))
        quadros.append(ultimo)
    lista = pasta / "lista.txt"
    linhas, atual, cont = [], quadros[0], 0
    for q in quadros + [None]:
        if q == atual:
            cont += 1
            continue
        linhas += [f"file '{atual.as_posix()}'", f"duration {cont / FPS:.5f}"]
        atual, cont = q, 1
    linhas.append(f"file '{quadros[-1].as_posix()}'")
    lista.write_text("\n".join(linhas), encoding="utf-8")
    mp4 = pasta.with_suffix(".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                    "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
                    "-crf", "16", "-t", f"{duracao:.3f}", str(mp4)], check=True)
    return mp4


def duracao_wav(caminho: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "csv=p=0", str(caminho)], capture_output=True, text=True, check=True)
    return float(r.stdout)


def main() -> None:
    cenas_cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    saida = Path(sys.argv[2])
    pedidos = sys.argv[3:] or [b for b, c in cenas_cfg.items() if all("slide" in x for x in c)]
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME))
        pagina = nav.new_page(viewport={"width": 1920, "height": 1080})
        for bloco in pedidos:
            palavras = json.loads((VIDEO / "transcricao_tratada" / f"{bloco}.json")
                                  .read_text(encoding="utf-8"))["palavras"]
            fim_bloco = duracao_wav(VIDEO / "voz_tratada" / f"{bloco}.wav") + CAUDA
            cenas = cenas_cfg[bloco]
            inicios = [0.0]
            for c in cenas[:-1]:
                inicios.append(achar(palavras, c["ate"], inicios[-1]) - 0.25)
            fins = inicios[1:] + [fim_bloco]
            # a cena que não é a última se estende sob o esmaecimento da seguinte
            fins = [f + (XF_CENA if i < len(cenas) - 1 else 0) for i, f in enumerate(fins)]
            resumo = []
            for i, (c, ini, fim) in enumerate(zip(cenas, inicios, fins, strict=True)):
                cues = [(sel, max(0.0, quando(esp, palavras, ini)), ef[0] if ef else "entra")
                        for sel, esp, *ef in c.get("cues", [])]
                mp4 = renderizar(pagina, html_cena(c["slide"], cues), fim - ini, cues,
                                 saida / f"{bloco}_{i}_{c['slide']}")
                resumo.append({"arquivo": mp4.name, "inicio": round(ini, 3), "duracao": round(fim - ini, 3)})
                print(f"{bloco} cena {i} ({c['slide']}): {ini:6.2f}s a {fim:6.2f}s, {len(cues)} animações",
                      flush=True)
            (saida / f"{bloco}.json").write_text(json.dumps(resumo, indent=1), encoding="utf-8")
        nav.close()


if __name__ == "__main__":
    main()
