"""Mede ruído, nível de fala e pausas de cada bloco de voz."""

import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 48000
QUADRO = 0.02  # 20 ms


def ler(caminho: Path) -> np.ndarray:
    bruto = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(caminho), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(bruto, dtype=np.float32)


def rms_db(x: np.ndarray) -> np.ndarray:
    n = int(SR * QUADRO)
    q = len(x) // n
    blocos = x[: q * n].reshape(q, n)
    return 20 * np.log10(np.sqrt((blocos ** 2).mean(axis=1)) + 1e-9)


def pausas(db: np.ndarray, limiar: float, minimo: float = 0.3) -> list[tuple[float, float]]:
    silencio = db < limiar
    saida, inicio = [], None
    for i, s in enumerate(silencio):
        if s and inicio is None:
            inicio = i
        if not s and inicio is not None:
            if (i - inicio) * QUADRO >= minimo:
                saida.append((inicio * QUADRO, (i - inicio) * QUADRO))
            inicio = None
    if inicio is not None:
        saida.append((inicio * QUADRO, (len(silencio) - inicio) * QUADRO))
    return saida


for caminho in sorted(Path(sys.argv[1]).glob("*.mp3")):
    x = ler(caminho)
    db = rms_db(x)
    ruido, fala = np.percentile(db, 10), np.percentile(db, 95)
    limiar = max(ruido + 10, fala - 35)
    p = pausas(db, limiar)
    internas = [d for t, d in p if 0 < t and t + d < len(db) * QUADRO - 0.05]
    print(f"{caminho.stem}: dur {len(x)/SR:5.1f}s ruido {ruido:6.1f} dB fala {fala:6.1f} dB pico "
          f"{20*np.log10(np.abs(x).max()+1e-9):5.1f} dB | inicio {p[0][1] if p and p[0][0]==0 else 0:.2f}s "
          f"| pausas internas: {' '.join(f'{d:.2f}' for d in internas)}")
