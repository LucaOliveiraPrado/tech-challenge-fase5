"""Evidência da decisão D15: o critério A6 do gate v1 media ruído de avaliação.

Uso:
    uv run python scripts/analise_ruido_folds.py data/processed/base_modelagem.parquet [saida.json]

Usa SÓ o conjunto de treino. Mantém fixas as previsões fora da amostra da regressão
logística (B2) e sorteia 200 vezes como os estudantes são agrupados em 5 folds. Sem
nenhuma variação de modelo, o desvio entre folds mostra o ruído puro da avaliação
com cerca de 25 positivos por fold.
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedGroupKFold

from passos_magicos.features import carregar_config, folds_agrupados, separar_treino_teste
from passos_magicos.train import modelos_base, validar_cruzado

warnings.filterwarnings("ignore")
SORTEIOS = 200


def main(caminho: str, saida: str | None = None) -> None:
    cfg = carregar_config()
    treino, _ = separar_treino_teste(pd.read_parquet(caminho), cfg)  # teste não é lido
    y = treino[cfg.alvo].to_numpy()
    cv = validar_cruzado("B2_logistica", modelos_base(cfg)["B2_logistica"], treino, cfg,
                         folds_agrupados(treino, cfg))
    desvios, medias, positivos = [], [], []
    for semente in range(SORTEIOS):
        cv_sorteio = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=semente)
        pr = []
        for _, idx in cv_sorteio.split(treino, y, groups=treino[cfg.grupo]):
            pr.append(average_precision_score(y[idx], cv.oof[idx]))
            positivos.append(int(y[idx].sum()))
        desvios.append(float(np.std(pr, ddof=1)))
        medias.append(float(np.mean(pr)))
    relatorio = {
        "conjunto": "treino (2022->2023 e 2023->2024); teste não utilizado",
        "sorteios_de_folds": SORTEIOS,
        "positivos_por_fold_mediana": int(np.median(positivos)),
        "B2_desvio_entre_folds_observado": round(cv.pr_auc_desvio, 4),
        "B2_pr_auc_por_fold": [round(v, 3) for v in cv.pr_auc_folds],
        "ruido_desvio_entre_folds_mediana": round(float(np.median(desvios)), 4),
        "ruido_desvio_entre_folds_p10_p90": [round(float(np.quantile(desvios, q)), 4)
                                             for q in (0.1, 0.9)],
        "fracao_sorteios_que_passariam_no_A6_v1": round(float(np.mean(np.array(desvios) <= 0.08)),
                                                        3),
        "ruido_desvio_da_media_5_folds": round(float(np.std(medias, ddof=1)), 4),
    }
    texto = json.dumps(relatorio, ensure_ascii=False, indent=2)
    print(texto)
    if saida:
        Path(saida).write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
