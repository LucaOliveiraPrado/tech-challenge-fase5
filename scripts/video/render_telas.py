"""Renderiza os blocos com telas reais da Databricks: câmera, realce, rótulo e cursor no tempo da fala.

Uso: python render_telas.py <cenas_telas.json> <saida> [bloco ...]

Cada cena é uma tela capturada (telas/<nome>.png) ou um slide do deck. Os passos de uma tela
acontecem em palavras da fala (transcrição tratada): mover a câmera para um retângulo, realçar
uma área (com foco que escurece o resto), mostrar um rótulo e levar o cursor até um ponto,
com clique opcional. Grava um MP4 por cena e <saida>/<bloco>.json para o montador.
"""

import json
import subprocess
import sys
from pathlib import Path

import render_slides as rs
from playwright.sync_api import sync_playwright

VIDEO = rs.VIDEO
W, H = 1920, 1080
MOV_CAMERA, MOV_CURSOR = 0.7, 0.45
CURVA = "cubic-bezier(.45,0,.2,1)"
ZOOM_MAX = 1.6

CSS_TELA = """
html, body { margin: 0; background: #0E1626; }
#palco { width: 1920px; height: 1080px; overflow: hidden; position: relative; }
#camera { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; transform-origin: 0 0; }
#camera img { width: 1920px; height: 1080px; display: block; }
.caixa { position: absolute; box-sizing: border-box; border: 5px solid #E8A84C; border-radius: 12px;
         background: rgba(232,168,76,0.07); }
.caixa.foco { box-shadow: 0 0 0 4000px rgba(14,22,38,0.38), 0 0 18px 4px rgba(232,168,76,0.55); }
.rotulo { position: absolute; background: #E8A84C; color: #16233A; font: 700 30px 'Nunito Sans', Arial, sans-serif;
          padding: 10px 22px; border-radius: 999px; white-space: nowrap; box-shadow: 0 6px 18px rgba(0,0,0,0.25); }
.onda { position: absolute; width: 56px; height: 56px; margin: -28px 0 0 -28px; border-radius: 50%;
        border: 4px solid #E8A84C; box-sizing: border-box; }
#cursor { position: absolute; left: 0; top: 0; width: 34px; height: 34px; }
@keyframes entra-caixa { from { opacity: 0; transform: scale(1.06); } to { opacity: 1; transform: none; } }
@keyframes sai-caixa { from { opacity: 1; } to { opacity: 0; } }
@keyframes onda { from { opacity: 1; transform: scale(0.4); } to { opacity: 0; transform: scale(1.8); } }
"""

CURSOR_SVG = ("<svg id='cursor' viewBox='0 0 24 24'><path d='M3 2 L3 19 L7.5 14.8 L10.6 21.6 L13.6 20.3 "
              "L10.6 13.6 L16.6 13.6 Z' fill='#FFFFFF' stroke='#16233A' stroke-width='1.6' "
              "stroke-linejoin='round'/></svg>")


def camera_para(alvo) -> tuple[float, float, float]:
    """Escala e deslocamento para centralizar um retângulo [x, y, w, h] ou {centro, zoom}."""
    if alvo == "inteira" or alvo is None:
        return 1.0, 0.0, 0.0
    if isinstance(alvo, dict):
        s = alvo["zoom"]
        cx, cy = alvo["centro"]
    else:
        x, y, w, h = alvo
        s = max(1.0, min(W / (w * 1.15), H / (h * 1.15), ZOOM_MAX))
        cx, cy = x + w / 2, y + h / 2
    tx = min(0.0, max(W - W * s, W / 2 - s * cx))
    ty = min(0.0, max(H - H * s, H / 2 - s * cy))
    return s, tx, ty


def keyframes(nome: str, eventos: list[tuple[float, str]], mov: float, duracao: float,
              antecipa: float = 0.0) -> tuple[str, list[tuple[float, float]]]:
    """Gera @keyframes que seguram cada valor e se movem em `mov` segundos a partir de t - antecipa."""
    pct = lambda t: f"{max(0.0, min(100.0, 100 * t / duracao)):.4f}%"  # noqa: E731
    quadros = [f"0% {{ {eventos[0][1]} }}"]
    janelas = []
    for i in range(1, len(eventos)):
        t, valor = eventos[i]
        inicio = max(0.0, t - antecipa)
        proximo = eventos[i + 1][0] - antecipa if i + 1 < len(eventos) else duracao
        fim = min(inicio + mov, max(inicio + 0.2, proximo - 0.05), duracao)
        quadros.append(f"{pct(inicio)} {{ {eventos[i - 1][1]} animation-timing-function: {CURVA}; }}")
        quadros.append(f"{pct(fim)} {{ {valor} }}")
        janelas.append((inicio, fim))
    quadros.append(f"100% {{ {eventos[-1][1]} }}")
    return f"@keyframes {nome} {{ {' '.join(quadros)} }}", janelas


def html_tela(tela: str, passos: list[dict], duracao: float) -> tuple[str, list[tuple[float, float]]]:
    imagem = (VIDEO / "telas" / f"{tela}.png").as_uri()
    janelas: list[tuple[float, float]] = []
    # câmera
    cam = [(0.0, "inteira")] + [(p["t"], p["camera"]) for p in passos if "camera" in p]
    eventos_cam = []
    for t, alvo in cam:
        s, tx, ty = camera_para(alvo)
        eventos_cam.append((t, f"transform: translate({tx:.1f}px, {ty:.1f}px) scale({s:.4f});"))
    css_cam, j = keyframes("cam", eventos_cam, MOV_CAMERA, duracao)
    janelas += j
    # cursor
    pontos = [(p["t"], p["cursor"], p.get("clique", False)) for p in passos if "cursor" in p]
    css_cur, html_extra = "", []
    if pontos:
        eventos_cur = [(0.0, "transform: translate(1560px, 940px);")] + [
            (t, f"transform: translate({x - 4:.0f}px, {y - 2:.0f}px);") for t, (x, y), _ in pontos]
        css_cur, j = keyframes("cur", eventos_cur, MOV_CURSOR, duracao, antecipa=0.3)
        janelas += j
        for t, (x, y), clique in pontos:
            if clique:
                tc = t + 0.15
                html_extra.append(f"<div class='onda' style='left:{x}px; top:{y}px; "
                                  f"animation: onda 500ms ease-out {tc:.3f}s both'></div>")
                janelas.append((tc, tc + 0.5))
    # realces e rótulos: cada um some quando o próximo do mesmo tipo aparece
    caixas = [p for p in passos if "caixa" in p]
    for i, p in enumerate(caixas):
        x, y, w, h = p["caixa"]
        fim = caixas[i + 1]["t"] if i + 1 < len(caixas) and not p.get("fica") else None
        anim = f"entra-caixa 300ms ease-out {p['t']:.3f}s both"
        janelas.append((p["t"], p["t"] + 0.3))
        if fim is not None:
            anim += f", sai-caixa 250ms ease-in {fim:.3f}s forwards"
            janelas.append((fim, fim + 0.25))
        classe = "caixa foco" if p.get("foco", True) else "caixa"
        html_extra.append(f"<div class='{classe}' style='left:{x - 8}px; top:{y - 8}px; width:{w + 16}px; "
                          f"height:{h + 16}px; animation: {anim}'></div>")
    for p in passos:
        if "rotulo" in p:
            r = p["rotulo"]
            html_extra.append(f"<div class='rotulo' style='left:{r['x']}px; top:{r['y']}px; "
                              f"animation: entra-caixa 300ms ease-out {p['t']:.3f}s both'>{r['texto']}</div>")
            janelas.append((p["t"], p["t"] + 0.3))
    cursor = CURSOR_SVG if pontos else ""
    estilo_cursor = (f"#cursor {{ animation: cur {duracao:.3f}s linear both; }}" if pontos else "")
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{rs.FONTES}">
<style>{CSS_TELA}\n{css_cam}\n{css_cur}\n#camera {{ animation: cam {duracao:.3f}s linear both; }}
{estilo_cursor}</style></head>
<body><div id="palco"><div id="camera"><img src="{imagem}">{''.join(html_extra)}{cursor}</div></div>
<script>document.body.dataset.cuesOk = '1';</script></body></html>"""
    return html, janelas


def renderizar(pagina, html: str, duracao: float, janelas, pasta: Path) -> Path:
    """Como em render_slides, mas com as janelas de movimento já calculadas."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "cena.html"
    arquivo.write_text(html, encoding="utf-8")
    pagina.goto(arquivo.as_uri(), wait_until="networkidle")
    pagina.evaluate("document.fonts.ready")
    pagina.wait_for_function("() => [...document.images].every(i => i.complete && i.naturalWidth > 0)")
    n = max(1, round(duracao * rs.FPS))
    quadros, ultimo = [], None
    for k in range(n):
        t = k / rs.FPS
        ativo = k == 0 or any(a - 1 / rs.FPS <= t <= b + 1 / rs.FPS for a, b in janelas)
        if ativo:
            pagina.evaluate(f"document.getAnimations().forEach(a => {{ a.pause(); a.currentTime = {t * 1000}; }})")
            ultimo = pasta / f"q{k:05d}.png"
            pagina.screenshot(path=str(ultimo))
        quadros.append(ultimo)
    linhas, atual, cont = [], quadros[0], 0
    for q in quadros + [None]:
        if q == atual:
            cont += 1
            continue
        linhas += [f"file '{atual.as_posix()}'", f"duration {cont / rs.FPS:.5f}"]
        atual, cont = q, 1
    linhas.append(f"file '{quadros[-1].as_posix()}'")
    lista = pasta / "lista.txt"
    lista.write_text("\n".join(linhas), encoding="utf-8")
    mp4 = pasta.with_suffix(".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                    "-vf", f"fps={rs.FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
                    "-crf", "16", "-t", f"{duracao:.3f}", str(mp4)], check=True)
    return mp4


XF_BLOCO = 0.5  # transição entre blocos, feita na montagem


def pausas_na_voz(voz: Path, minimo: float = 0.12) -> list[tuple[float, float]]:
    """Silêncios da voz tratada (as pausas são silêncio digital depois do tratamento)."""
    import wave

    import numpy as np
    with wave.open(str(voz)) as w:
        sr, x = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    mudo = np.concatenate([[False], np.abs(x) <= 2, [False]])
    bordas = np.flatnonzero(np.diff(mudo.astype(np.int8)))
    return [(a / sr, b / sr) for a, b in zip(bordas[::2], bordas[1::2], strict=True)
            if (b - a) / sr >= minimo]


def fronteira(palavras: list[dict], chave: str, depois: float,
              pausas: list[tuple[float, float]]) -> tuple[float, bool]:
    """Troca de cena no meio do último silêncio antes da palavra-chave.

    Devolve o instante e se ali cabe pausa extra; sem silêncio por perto, a troca fica logo
    antes da palavra e a cena não ganha pausa (para nunca partir uma frase).
    """
    t = rs.achar(palavras, chave, depois)
    perto = [(a, b) for a, b in pausas if t - 0.9 <= b <= t + 0.05 and a >= depois]
    if perto:
        a, b = perto[-1]
        return (a + b) / 2, True
    return t - 0.25, False


def planejar(cenas: list[dict], palavras: list[dict], voz: Path) -> list[dict]:
    """Tempo de cada cena: o da fala, ou mais, para sobrar LEITURA segundos após a última animação.

    O tempo a mais vira silêncio inserido na voz, num silêncio que já existia (troca de slide)
    ou depois da última frase do bloco, então a fala nunca é acelerada nem partida.
    """
    dur_voz = rs.duracao_wav(voz)
    pausas = pausas_na_voz(voz)
    inicios, estica = [0.0], []
    for c in cenas[:-1]:
        t, ok = fronteira(palavras, c["ate"], inicios[-1], pausas)
        inicios.append(t)
        estica.append(ok)
    estica.append(True)
    fins = inicios[1:] + [dur_voz + rs.CAUDA]
    plano = []
    for i, (c, ini, fim) in enumerate(zip(cenas, inicios, fins, strict=True)):
        ultima = i == len(cenas) - 1
        natural = fim - ini + (0 if ultima else rs.XF_CENA)
        item = {"cena": c, "ini": ini, "fim": fim}
        if "slide" in c:
            item["cues"] = [(sel, max(0.0, rs.quando(esp, palavras, ini)), ef[0] if ef else "entra")
                            for sel, esp, *ef in c.get("cues", [])]
            fim_anim = max((t + rs.DUR[e] for _, t, e in item["cues"]), default=0.0)
        else:
            item["passos"] = [{**p, "t": max(0.0, rs.quando(p["quando"], palavras, ini))}
                              for p in c.get("passos", [])]
            _, janelas = html_tela(c["tela"], item["passos"], natural)
            fim_anim = max((b for _, b in janelas), default=0.0)
        sobreposicao = XF_BLOCO if ultima else rs.XF_CENA
        desejada = max(natural, fim_anim + rs.LEITURA + sobreposicao)
        item["duracao"] = desejada if estica[i] else natural
        item["extra"] = item["duracao"] - natural
        plano.append(item)
    return plano


def voz_com_pausas(origem: Path, destino: Path, plano: list[dict]) -> None:
    """Insere o silêncio extra de cada cena no ponto em que a cena termina na fala."""
    import wave

    import numpy as np
    with wave.open(str(origem)) as w:
        sr, x = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    partes = []
    for i, item in enumerate(plano):
        a = int(round(item["ini"] * sr))
        b = int(round(plano[i + 1]["ini"] * sr)) if i + 1 < len(plano) else len(x)
        partes += [x[a:b], np.zeros(int(round(item["extra"] * sr)), dtype=np.int16)]
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.concatenate(partes).tobytes())


def main() -> None:
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    saida = Path(sys.argv[2])
    pedidos = sys.argv[3:] or list(cfg)
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(rs.CHROME))
        pagina = nav.new_page(viewport={"width": W, "height": H})
        for bloco in pedidos:
            palavras = json.loads((VIDEO / "transcricao_tratada" / f"{bloco}.json")
                                  .read_text(encoding="utf-8"))["palavras"]
            voz = VIDEO / "voz_tratada" / f"{bloco}.wav"
            plano = planejar(cfg[bloco], palavras, voz)
            voz_com_pausas(voz, VIDEO / "voz_final" / f"{bloco}.wav", plano)
            resumo = []
            for i, item in enumerate(plano):
                c, dur = item["cena"], item["duracao"]
                nome = c.get("tela") or c.get("slide")
                pasta = saida / f"{bloco}_{i}_{nome}"
                if "slide" in c:
                    mp4 = rs.renderizar(pagina, rs.html_cena(c["slide"], item["cues"]), dur, item["cues"], pasta)
                else:
                    html, janelas = html_tela(c["tela"], item["passos"], dur)
                    mp4 = renderizar(pagina, html, dur, janelas, pasta)
                resumo.append({"arquivo": mp4.name, "duracao": round(dur, 3), "extra": round(item["extra"], 3)})
                print(f"{bloco} cena {i} ({nome}): {dur:5.2f}s"
                      + (f" (+{item['extra']:.2f}s de leitura)" if item["extra"] > 0.01 else ""), flush=True)
            (saida / f"{bloco}.json").write_text(json.dumps(resumo, indent=1), encoding="utf-8")
        nav.close()


if __name__ == "__main__":
    main()
