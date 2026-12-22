"""Tarefa 3 do pipeline: silver -> gold.

- base_modelagem: um par (t, t+1) por linha, features do ano t e alvo do ano t+1;
- lote_producao: estudantes do último ano no formato do contrato do endpoint,
  para a inferência em lote do próximo ciclo (sem rótulo).
"""

import argparse
import json

from passos_magicos import lakehouse as lh
from passos_magicos.features import FASE_MAX_ESCOLAR, carregar_config, montar_base_modelagem
from passos_magicos.ligacao import montar_pares, resumo_ligacao
from passos_magicos.predict import silver_para_contrato

parser = argparse.ArgumentParser()
parser.add_argument("--catalogo", default="workspace")
args = parser.parse_args()
cat = args.catalogo

cfg = carregar_config()
silver = lh.ler(f"{cat}.pm_silver.alunos_ano")
pares = montar_pares(silver)
base, funil = montar_base_modelagem(pares, cfg)
v_base = lh.gravar(base, f"{cat}.pm_gold.base_modelagem",
                   comentario=f"Features do ano t e alvo do ano t+1 (features v{cfg.versao})")

ultimo_ano = int(silver["ano"].max())
atual = silver[(silver["ano"] == ultimo_ano) & (silver["fase_equiv"] <= FASE_MAX_ESCOLAR)
               & silver["inde"].notna()].reset_index(drop=True)
lote = silver_para_contrato(atual)
lote.insert(0, "ra", atual["ra"].to_numpy())
lote.insert(1, "ano_referencia", ultimo_ano)
v_lote = lh.gravar(lote, f"{cat}.pm_gold.lote_producao",
                   comentario=f"Estudantes de {ultimo_ano} para prever {ultimo_ano + 1}")

por_transicao = base.groupby("transicao")[cfg.alvo].agg(["size", "sum"])
print("RESULTADO_GOLD=" + json.dumps({
    "funil": funil,
    "ligacao": resumo_ligacao(silver, pares),
    "pares_por_transicao": {t: {"pares": int(r["size"]), "positivos": int(r["sum"])}
                            for t, r in por_transicao.iterrows()},
    "versao_base_modelagem": v_base,
    "lote_producao": {"ano": ultimo_ano, "estudantes": int(len(lote)), "versao": v_lote},
}, ensure_ascii=False))
