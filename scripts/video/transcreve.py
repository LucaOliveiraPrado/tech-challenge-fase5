"""Transcreve cada bloco com tempo por palavra (faster-whisper, CPU) e grava JSON.

Uso: python transcreve.py <pasta de áudio> <pasta de saída> [modelo]
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def ler_16k(caminho: Path) -> np.ndarray:
    """Decodifica com o ffmpeg (o PyAV instalado não aceita a chamada do faster-whisper)."""
    bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", str(caminho), "-f", "f32le", "-ac", "1",
                            "-ar", "16000", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(bruto, dtype=np.float32).copy()

entrada, saida = Path(sys.argv[1]), Path(sys.argv[2])
modelo_nome = sys.argv[3] if len(sys.argv) > 3 else "medium"
saida.mkdir(parents=True, exist_ok=True)
modelo = WhisperModel(modelo_nome, device="cpu", compute_type="int8")
PROMPT = ("Passos Mágicos, Databricks, INDE, Pedra Quartzo, PR-AUC, MLflow, Unity Catalog, "
          "challenger, champion, gate, endpoint, REST, Model Serving, drift, IDA, App, inference tables.")

for audio in sorted(list(entrada.glob("*.mp3")) + list(entrada.glob("*.wav"))):
    segmentos, _ = modelo.transcribe(ler_16k(audio), language="pt", word_timestamps=True,
                                     initial_prompt=PROMPT, beam_size=5, vad_filter=False)
    palavras = []
    texto = []
    for s in segmentos:
        texto.append(s.text.strip())
        for w in s.words:
            palavras.append({"palavra": w.word.strip(), "inicio": round(w.start, 3),
                             "fim": round(w.end, 3), "prob": round(w.probability, 3)})
    (saida / f"{audio.stem}.json").write_text(
        json.dumps({"texto": " ".join(texto), "palavras": palavras}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"{audio.stem}: {' '.join(texto)}", flush=True)
