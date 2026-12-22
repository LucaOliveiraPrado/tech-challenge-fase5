"""Trata a voz: tira cliques das pausas, remove tentativas erradas, encurta respiros e padroniza o volume.

Uso: python trata_voz.py <voz_bruta> <transcricao_bruta> <saida>

1. Trechos de fala pelo detector de voz (Silero VAD, do faster-whisper). Tudo fora deles vira
   silêncio: é assim que os cliques de teclado nas pausas somem.
2. Cada trecho é transcrito sozinho (o Whisper "limpa" repetições quando transcreve o bloco
   inteiro). Um trecho cujo texto se repete no começo de um dos dois trechos seguintes é uma
   tentativa errada: sai, e fica a última tentativa.
3. Pausas pela pontuação da transcrição do bloco: no máximo 0,70 s em fim de frase, 0,45 s em
   vírgula e 0,35 s no meio da frase; pausas menores ficam como estão.
4. Compressão leve e um ganho único para todos os blocos, até -16 LUFS.
"""

import difflib
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import VadOptions, get_speech_timestamps

SR, SR16 = 48000, 16000
ALVO_LUFS = -16.0
MAX_FRASE, MAX_VIRGULA, MAX_OUTRA = 0.70, 0.45, 0.35
INICIO, FIM = 0.12, 0.30
VAD = VadOptions(threshold=0.5, min_speech_duration_ms=150, min_silence_duration_ms=250, speech_pad_ms=100)


def ler(caminho: Path, sr: int) -> np.ndarray:
    bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", str(caminho), "-af", "highpass=f=70",
                            "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                           capture_output=True, check=True).stdout
    return np.frombuffer(bruto, dtype=np.float32).copy()


def palavras_norm(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in sem).split())


def tentativas_erradas(textos: list[str]) -> set[int]:
    """Índices dos trechos repetidos no começo de um dos dois trechos seguintes."""
    remover: set[int] = set()
    for i, texto in enumerate(textos):
        a = palavras_norm(texto)
        if len(a.split()) < 2:
            continue
        for j in (i + 1, i + 2):
            if j >= len(textos):
                break
            b = " ".join(palavras_norm(textos[j]).split()[: len(a.split()) + 1])
            if difflib.SequenceMatcher(None, a, b).ratio() >= 0.72:
                remover.update(range(i, j))
                break
    return remover


def pontuacao_antes(palavras: list[dict], t: float) -> str:
    """Pontuação da última palavra que começou antes de t (o Whisper estica o fim da palavra)."""
    anteriores = [p for p in palavras if p["inicio"] < t - 0.05]
    return anteriores[-1]["palavra"][-1:] if anteriores else ""


def processar(x48: np.ndarray, x16: np.ndarray, palavras: list[dict], modelo) -> tuple[np.ndarray, dict]:
    trechos = [(t["start"] / SR16, t["end"] / SR16) for t in get_speech_timestamps(x16, VAD)]
    textos = []
    for a, b in trechos:
        segs, _ = modelo.transcribe(x16[int(a * SR16): int(b * SR16)], language="pt", beam_size=5,
                                    condition_on_previous_text=False, without_timestamps=True)
        textos.append(" ".join(s.text.strip() for s in segs))
    fora = tentativas_erradas(textos)
    mantidos = [(a, b) for k, (a, b) in enumerate(trechos) if k not in fora]
    partes, pausas, t_novo = [], [], 0.0
    for k, (a, b) in enumerate(mantidos):
        if k == 0:
            pausa = INICIO
        else:
            gap = a - mantidos[k - 1][1]
            p = pontuacao_antes(palavras, mantidos[k - 1][1])
            teto = MAX_FRASE if p and p in ".?!" else MAX_VIRGULA if p and p in ",;:" else MAX_OUTRA
            pausa = min(gap, teto)
            pausas.append((round(gap, 2), round(pausa, 2)))
        t_novo += pausa
        partes.append((a, b, t_novo))
        t_novo += b - a
    total = t_novo + FIM
    y = np.zeros(int(total * SR) + 1, dtype=np.float32)
    rampa = int(0.008 * SR)
    for a, b, n in partes:
        seg = x48[int(a * SR): int(b * SR)].copy()
        if len(seg) > 2 * rampa:
            seg[:rampa] *= np.linspace(0, 1, rampa)
            seg[-rampa:] *= np.linspace(1, 0, rampa)
        i = int(n * SR)
        y[i: i + len(seg)] = seg
    return y, {"bruto": round(len(x48) / SR, 2), "tratado": round(total, 2), "pausas": pausas,
               "trechos": [{"inicio": round(a, 2), "fim": round(b, 2), "texto": t, "removido": k in fora}
                           for k, ((a, b), t) in enumerate(zip(trechos, textos, strict=True))]}


def loudness(caminho: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(caminho), "-af",
                        "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    return float(json.loads(r.stderr[r.stderr.rfind("{"): r.stderr.rfind("}") + 1])["input_i"])


def gravar_wav(y: np.ndarray, caminho: Path, filtro: str | None = None) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-"]
    if filtro:
        cmd += ["-af", filtro]
    subprocess.run(cmd + ["-c:a", "pcm_s16le", str(caminho)], input=y.tobytes(), check=True)


def main() -> None:
    entrada, transc, saida = map(Path, sys.argv[1:4])
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "_aux").mkdir(exist_ok=True)
    modelo = WhisperModel("medium", device="cpu", compute_type="int8")
    resumo, tratados = {}, {}
    for audio in sorted(entrada.glob("*.mp3")):
        palavras = json.loads((transc / f"{audio.stem}.json").read_text(encoding="utf-8"))["palavras"]
        y, est = processar(ler(audio, SR), ler(audio, SR16), palavras, modelo)
        tratados[audio.stem], resumo[audio.stem] = y, est
        removidos = [t["texto"] for t in est["trechos"] if t["removido"]]
        print(f"{audio.stem}: {est['bruto']:5.1f}s -> {est['tratado']:5.1f}s"
              + (f" | removido: {' / '.join(removidos)}" if removidos else ""), flush=True)
    comp = "acompressor=threshold=-24dB:ratio=2:attack=10:release=200:makeup=1"
    gravar_wav(np.concatenate(list(tratados.values())), saida / "_aux" / "junto.wav", comp)
    ganho = ALVO_LUFS - loudness(saida / "_aux" / "junto.wav")
    filtro = f"{comp},volume={ganho:.2f}dB,alimiter=limit=0.84:level=false"
    for nome, y in tratados.items():
        gravar_wav(y, saida / f"{nome}.wav", filtro)
    resumo["_ganho_db"] = round(ganho, 2)
    (saida / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(e["tratado"] for k, e in resumo.items() if not k.startswith("_"))
    print(f"total tratado: {total:.1f}s; ganho {ganho:.2f} dB")


if __name__ == "__main__":
    main()
