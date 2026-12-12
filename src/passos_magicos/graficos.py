"""Gráficos de avaliação registrados como artefatos no MLflow (F6, F7)."""

from __future__ import annotations

import numpy as np


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def curvas_pr(y, probabilidades: dict[str, np.ndarray], prevalencia: float):
    from sklearn.metrics import average_precision_score, precision_recall_curve

    plt = _plt()
    fig, ax = plt.subplots(figsize=(7, 5))
    for nome, p in probabilidades.items():
        precisao, recall, _ = precision_recall_curve(y, p)
        ax.plot(recall, precisao, label=f"{nome} (PR-AUC {average_precision_score(y, p):.3f})")
    ax.axhline(prevalencia, color="gray", linestyle=":", label=f"aleatório ({prevalencia:.3f})")
    ax.set_xlabel("Recall (estudantes em risco encontrados)")
    ax.set_ylabel("Precisão (sinalizados que estavam em risco)")
    ax.set_title("Curvas precisão x recall no teste fora do tempo (2024 para 2025)")
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    return fig


def calibracao(y, probabilidades: dict[str, np.ndarray], n_faixas: int = 8):
    from sklearn.calibration import calibration_curve

    plt = _plt()
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot([0, 1], [0, 1], color="gray", linestyle=":", label="calibração perfeita")
    for nome, p in probabilidades.items():
        real, prevista = calibration_curve(y, p, n_bins=n_faixas, strategy="quantile")
        ax.plot(prevista, real, marker="o", label=nome)
    ax.set_xlabel("Probabilidade prevista")
    ax.set_ylabel("Proporção real de Quartzo em t+1")
    ax.set_title("Calibração no teste fora do tempo")
    ax.legend(fontsize=8)
    fig.tight_layout()
    return fig


def matriz_confusao(metricas_threshold: dict, titulo: str):
    plt = _plt()
    m = np.array([[metricas_threshold["vn"], metricas_threshold["fp"]],
                  [metricas_threshold["fn"], metricas_threshold["vp"]]])
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    ax.imshow(m, cmap="Blues")
    rotulos = [["verdadeiro negativo", "falso positivo"], ["falso negativo", "verdadeiro positivo"]]
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{m[i, j]}\n{rotulos[i][j]}", ha="center", va="center", fontsize=9,
                    color="white" if m[i, j] > m.max() / 2 else "black")
    ax.set_xticks([0, 1], ["previsto sem risco", "previsto em risco"])
    ax.set_yticks([0, 1], ["real sem risco", "real em risco"])
    ax.set_title(titulo, fontsize=10)
    fig.tight_layout()
    return fig


def comparacao_cv(resultados: dict[str, tuple[float, float]], teste: dict[str, float]):
    plt = _plt()
    nomes = list(resultados)
    medias = [resultados[n][0] for n in nomes]
    desvios = [resultados[n][1] for n in nomes]
    fig, ax = plt.subplots(figsize=(9, 5))
    y = np.arange(len(nomes))
    ax.barh(y, medias, xerr=desvios, color="#9db4d6", label="validação cruzada (média e desvio)")
    for i, n in enumerate(nomes):
        if n in teste:
            ax.plot(teste[n], i, "D", color="#c0392b",
                    label="teste fora do tempo" if i == min(
                        k for k, m in enumerate(nomes) if m in teste) else None)
    ax.set_yticks(y, nomes, fontsize=8)
    ax.set_xlabel("PR-AUC")
    ax.set_title("Baselines e candidatos")
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    return fig


def importancia(nomes: list[str], valores: np.ndarray, desvios: np.ndarray, titulo: str):
    plt = _plt()
    ordem = np.argsort(valores)
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.barh(np.array(nomes)[ordem], valores[ordem], xerr=desvios[ordem], color="#7fa37f")
    ax.set_xlabel("Queda média de PR-AUC ao embaralhar a feature")
    ax.set_title(titulo, fontsize=10)
    fig.tight_layout()
    return fig
