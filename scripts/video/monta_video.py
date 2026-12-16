"""Monta o vídeo: cenas animadas, transições, voz tratada (com as pausas de leitura) e fades.

Uso: python monta_video.py <pasta das cenas> <saida.mp4>

Lê <pasta>/<bloco>.json (cenas e durações planejadas pelo render_telas.py) e voz_final/<bloco>.wav.
Cenas do mesmo bloco se sobrepõem 0,4 s; blocos, 0,5 s. O áudio de cada bloco começa exatamente
no início do seu vídeo.
"""

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

VIDEO = Path(os.environ.get("VIDEO_TRABALHO", Path(__file__).resolve().parents[1]))
FPS, SR = 30, 48000
XF_CENA, XF_BLOCO = 0.4, 0.5


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def encadear(entradas: list[Path], duracoes: list[float], xf: float, saida: Path) -> None:
    """Junta vídeos com esmaecimento cruzado de xf segundos entre eles."""
    if len(entradas) == 1:
        ff("-i", str(entradas[0]), "-c", "copy", str(saida))
        return
    args, grafo, ultimo, acumulado = [], [], "[0:v]", duracoes[0]
    for e in entradas:
        args += ["-i", str(e)]
    for k in range(1, len(entradas)):
        rotulo = f"[x{k}]"
        grafo.append(f"{ultimo}[{k}:v]xfade=transition=fade:duration={xf}:offset={acumulado - xf:.3f}{rotulo}")
        acumulado += duracoes[k] - xf
        ultimo = rotulo
    ff(*args, "-filter_complex", ";".join(grafo), "-map", ultimo, "-r", str(FPS), "-c:v", "libx264",
       "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(saida))


def ler_wav(caminho: Path) -> np.ndarray:
    with wave.open(str(caminho)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)


def main() -> None:
    cenas_dir, saida = Path(sys.argv[1]), Path(sys.argv[2])
    pasta = VIDEO / "montagem"
    pasta.mkdir(exist_ok=True)
    blocos = sorted(p.stem for p in (VIDEO / "voz_final").glob("bloco*.wav"))
    videos, duracoes = [], []
    for bloco in blocos:
        cenas = json.loads((cenas_dir / f"{bloco}.json").read_text(encoding="utf-8"))
        durs = [c["duracao"] for c in cenas]
        destino = pasta / f"{bloco}.mp4"
        encadear([cenas_dir / c["arquivo"] for c in cenas], durs, XF_CENA, destino)
        dur = sum(durs) - XF_CENA * (len(durs) - 1)
        voz = len(ler_wav(VIDEO / "voz_final" / f"{bloco}.wav")) / SR
        if voz > dur:
            raise RuntimeError(f"{bloco}: a voz ({voz:.2f}s) passa do vídeo ({dur:.2f}s)")
        videos.append(destino)
        duracoes.append(dur)
        extra = sum(c.get("extra", 0) for c in cenas)
        print(f"{bloco}: {dur:6.2f}s" + (f" (+{extra:.2f}s de leitura)" if extra > 0.01 else ""), flush=True)
    so_video = pasta / "_video.mp4"
    encadear(videos, duracoes, XF_BLOCO, so_video)
    total = sum(duracoes) - XF_BLOCO * (len(duracoes) - 1)
    trilha = np.zeros(int(total * SR) + SR, dtype=np.float32)
    inicio = 0.0
    for bloco, dur in zip(blocos, duracoes, strict=True):
        a = ler_wav(VIDEO / "voz_final" / f"{bloco}.wav")
        i = int(round(inicio * SR))
        trilha[i: i + len(a)] += a
        inicio += dur - XF_BLOCO
    with wave.open(str(pasta / "_voz.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(trilha[: int(total * SR)], -32768, 32767).astype(np.int16).tobytes())
    ff("-i", str(so_video), "-i", str(pasta / "_voz.wav"),
       "-vf", f"fade=t=in:st=0:d=0.6,fade=t=out:st={total - 1.2:.3f}:d=1.2",
       "-af", f"afade=t=out:st={total - 0.6:.3f}:d=0.6",
       "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart",
       "-t", f"{total:.3f}", str(saida))
    print(f"vídeo: {saida} ({total:.1f}s)")


if __name__ == "__main__":
    main()
