# Evidências da execução na Databricks

O workspace da Databricks Free Edition é privado. Por isso, as telas ficam aqui, junto com
os gráficos gerados pelo run oficial. As telas são quadros do vídeo de demonstração
([release v1.0](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/releases/tag/v1.0)):
o destaque em laranja e o escurecimento vêm da edição, e o e-mail do autor e o endereço do
workspace estão borrados. As duas telas de métricas do MLflow foram capturadas depois, em
22/12/2026, dos mesmos runs.

As telas do endpoint e do App mostram o estado na data da gravação, não um serviço mantido no
ar. Para recriá-los, siga a seção 7 do [README](../../README.md).

## Entregável 02: pipeline de dados

Job `pipeline_dados`, com as tarefas `bronze`, `silver` e `gold` concluídas.

![Job pipeline_dados](telas/01_job_pipeline_dados.jpg)

## Entregável 03: experimentos no MLflow

Run oficial `oficial_gate_v2` com um run filho por modelo: 4 baselines (B0 a B2), 8 candidatos
(C1 e C2) e a demonstração de reprovação (D). Os dois runs em vermelho são tentativas do
esqueleto que falharam antes da versão 1.

![Experimento no MLflow](telas/02_mlflow_experimento.jpg)

Rastreabilidade do run: ID, versão Delta da tabela de treino, commit do código (`git_sha`),
hash do pacote, versão do gate e artefatos.

![Run oficial](telas/03_mlflow_run_oficial.jpg)

Parâmetros da rodada:

![Parâmetros do run](telas/04_mlflow_parametros.jpg)

Comparação dos quatro baselines com o Random Forest candidato, no teste fora do tempo: a B2 tem a
maior PR-AUC (0,582) e o maior recall no threshold (0,52).

![Comparação das métricas no MLflow](telas/13_mlflow_comparacao.jpg)

Run filho da B2, com métricas e parâmetros:

![Run da B2](telas/14_mlflow_run_b2.jpg)

As métricas também estão no artefato `relatorio_oficial.json`, copiado para
[reports/relatorio_oficial.json](../../reports/relatorio_oficial.json). A comparação completa
está em [avaliacao_e_gate.md](../avaliacao_e_gate.md). Gráficos que o próprio run gravou:

| Gráfico | Arquivo |
|---|---|
| Comparação dos modelos | [run_oficial_comparacao_modelos.png](run_oficial_comparacao_modelos.png) |
| Curvas precisão x recall | [run_oficial_curvas_pr.png](run_oficial_curvas_pr.png) |
| Calibração | [run_oficial_calibracao.png](run_oficial_calibracao.png) |
| Importância das features | [run_oficial_importancia.png](run_oficial_importancia.png) |
| Matriz de confusão do candidato C1 | [run_oficial_matriz_confusao_C1_rf_folha5_prof6.png](run_oficial_matriz_confusao_C1_rf_folha5_prof6.png) |

## Entregáveis 04 e 05: modelo registrado e gate

`workspace.pm_ml.risco_quartzo_t1` no Unity Catalog: três versões, com os critérios reprovados
nas tags, os aliases `sombra` e `challenger` e nenhum `champion`.

![Modelo registrado](telas/05_modelo_registrado.jpg)

Versão 1, a servida no endpoint, com o run de origem, a assinatura e `gate_status: reprovado`:

![Versão 1 do modelo](telas/06_modelo_versao_1.jpg)

## Entregável 06: endpoint

`radar-apoio-pedagogico` no Model Serving, servindo a versão 1 com 100% do tráfego.

![Endpoint](telas/07_endpoint.jpg)

Entradas e saídas reais dos 9 casos de teste:
[reports/smoke_test_endpoint.json](../../reports/smoke_test_endpoint.json).

## Entregável 07: App

Perfil sintético "Atenção maior": probabilidade, faixa, fatores que mais pesaram e o aviso de
que não é decisão.

![Previsão no App](telas/08_app_previsao.jpg)

Valor fora da faixa (IDA = 15): erro no registro, sem previsão.

![Valor fora da faixa](telas/09_app_valor_fora_da_faixa.jpg)

Texto em campo numérico: o endpoint recusa com HTTP 400.

![Texto em campo numérico](telas/10_app_texto_em_numero.jpg)

## Entregável 08: monitoramento

Job `operacao_sombra`, com a inferência em lote e o monitoramento:

![Job operacao_sombra](telas/11_job_operacao_sombra.jpg)

Drift real, drift simulado e chamadas registradas. O número de chamadas do App é maior que o de
`reports/operacao.json` porque a tela foi gravada depois da exportação.

![Monitoramento no App](telas/12_app_monitoramento.jpg)
