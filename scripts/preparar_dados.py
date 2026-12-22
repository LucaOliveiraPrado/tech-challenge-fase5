"""Pipeline local de preparação: harmonização -> qualidade -> ligação -> base de modelagem.

Uso:
    uv run python scripts/preparar_dados.py "data/raw/BASE DE DADOS PEDE - DATATHON.xlsx"
        [--relatorios reports] [--dados data/processed]

Gera:
- <relatorios>/qualidade_dados.json: regras, quarentena, anomalias da origem, ligação,
  funil da população e prevalência do alvo por conjunto.
- <dados>/base_modelagem.parquet e <dados>/quarentena.parquet (fora do git).

No Databricks, as mesmas funções rodam nos notebooks e gravam tabelas Delta.
"""

from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

from passos_magicos.data import carregar_abas, harmonizar
from passos_magicos.features import carregar_config, montar_base_modelagem, separar_treino_teste
from passos_magicos.ligacao import montar_pares, resumo_ligacao
from passos_magicos.quality import anomalias_brutas, exigir_aprovacao, verificar

warnings.filterwarnings("ignore")


def resumo_conjunto(df, cfg) -> dict:
    return {
        "linhas": int(len(df)),
        "estudantes": int(df[cfg.grupo].nunique()),
        "positivos": int(df[cfg.alvo].sum()),
        "prevalencia": round(float(df[cfg.alvo].mean()), 4),
        "transicoes": sorted(df["transicao"].unique().tolist()),
    }


def cobertura_features(df, cfg) -> dict:
    return {
        c: round(float(df[c].notna().mean()), 4) for c in cfg.colunas
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("--relatorios", default="reports")
    parser.add_argument("--dados", default="data/processed")
    args = parser.parse_args()

    cfg = carregar_config()
    abas = carregar_abas(args.base)
    harmonizada = harmonizar(abas)
    qualidade = exigir_aprovacao(verificar(harmonizada))
    pares = montar_pares(qualidade.limpo)
    base, funil = montar_base_modelagem(pares, cfg)
    treino, teste = separar_treino_teste(base, cfg)

    n_aval = {
        ano: {
            ("ausente" if k != k else str(int(k))): int(v)
            for k, v in g["n_avaliacoes"].value_counts(dropna=False).sort_index().items()
        }
        for ano, g in harmonizada.groupby("ano")
    }
    relatorio = {
        "versao_features": cfg.versao,
        "qualidade": qualidade.relatorio,
        "anomalias_na_origem": anomalias_brutas(abas),
        "ligacao": resumo_ligacao(qualidade.limpo, pares),
        "funil_populacao": funil,
        "conjuntos": {"treino": resumo_conjunto(treino, cfg), "teste": resumo_conjunto(teste, cfg)},
        "cobertura_features": {
            "treino": cobertura_features(treino, cfg), "teste": cobertura_features(teste, cfg),
        },
        "n_avaliacoes_por_ano": {str(k): v for k, v in n_aval.items()},
    }

    saida_rel = Path(args.relatorios)
    saida_rel.mkdir(parents=True, exist_ok=True)
    (saida_rel / "qualidade_dados.json").write_text(
        json.dumps(relatorio, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    saida_dados = Path(args.dados)
    saida_dados.mkdir(parents=True, exist_ok=True)
    base.to_parquet(saida_dados / "base_modelagem.parquet", index=False)
    qualidade.quarentena.to_parquet(saida_dados / "quarentena.parquet", index=False)

    print(json.dumps({
        "qualidade_aprovada": qualidade.relatorio["aprovado"],
        "quarentena": qualidade.relatorio["linhas_quarentena"],
        "treino": relatorio["conjuntos"]["treino"],
        "teste": relatorio["conjuntos"]["teste"],
        "n_avaliacoes_por_ano": relatorio["n_avaliacoes_por_ano"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
