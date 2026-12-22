# Radar de Apoio Pedagógico: MLOps na Databricks para a Passos Mágicos

Datathon da Fase 5 da Pós Tech FIAP (trilha AI Scientist). Pipeline de Machine Learning
reproduzível na **Databricks Free Edition**: dados, features, treino, avaliação, registro,
deploy, inferência e monitoramento, sobre a base PEDE da Associação Passos Mágicos.

[![CI](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/actions/workflows/ci.yml/badge.svg)](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/actions/workflows/ci.yml)

> **Situação em uma frase.** O pipeline roda de ponta a ponta na Databricks, mas o quality
> gate, congelado antes do treino, **não aprovou nenhuma versão**. Por isso a versão 1 está
> implantada no endpoint em **modo sombra** (alias `sombra`, sem `champion`): serve para
> demonstração e monitoramento, nunca para decidir sobre um estudante. O critério não foi
> mudado depois do teste; a correção está pré-registrada para a próxima avaliação (D16, D17).

## Sumário

1. [Problema](#1-problema)
2. [Arquitetura](#2-arquitetura)
3. [Resultados](#3-resultados)
4. [Deploy, consumo e monitoramento](#4-deploy-consumo-e-monitoramento)
5. [Mapa requisito → evidência](#5-mapa-requisito--evidência)
6. [Mapa entregável → evidência](#6-mapa-entregável--evidência)
7. [Como reproduzir](#7-como-reproduzir)
8. [Limitações do ambiente](#8-limitações-do-ambiente-databricks-free-edition)
9. [Uso responsável](#9-uso-responsável)
10. [Estrutura do repositório](#10-estrutura-do-repositório)
11. [Testes e CI](#11-testes-e-ci)

## 1. Problema

| Item | Definição |
|---|---|
| Objetivo | ajudar a coordenação pedagógica a escolher por onde começar o acompanhamento adicional |
| Alvo | `alvo_quartzo_t1`: o estudante termina o **ano seguinte** na Pedra Quartzo (INDE abaixo de 6,0) |
| Unidade de análise | estudante-ano (dados do fechamento do PEDE no ano t) |
| Momento da previsão | fechamento do ciclo avaliativo do ano t, para planejar o ano t+1 |
| População | estudantes em fase escolar (0 a 7) avaliados em t e em t+1, com ligação consistente entre anos |
| Validação | fora do tempo: treino em 2022→2023 e 2023→2024, teste em 2024→2025 (avaliado uma vez); validação cruzada agrupada por estudante dentro do treino |
| Uso | sinal de apoio para priorizar conversas, sempre com revisão humana |

Por que o ano seguinte: o INDE é uma soma ponderada dos indicadores do mesmo ano, então
prevê-lo no mesmo ano seria só reconstruir uma fórmula (veja o R² na tabela abaixo). O
alvo ligado ao Ponto de Virada foi investigado e rejeitado, porque o rótulo só existe em 2022.
Detalhes: [docs/problema_e_alvo.md](docs/problema_e_alvo.md),
[docs/auditoria_vazamento.md](docs/auditoria_vazamento.md) e a decisão D1.

<!-- gerado:dados -->
| Item | Valor |
|---|---|
| Linhas da base harmonizada (abas 2022 a 2025) | 4.092 |
| Linhas em quarentena por regra crítica | 0 (limite 5%) |
| Pares (t, t+1) ligados entre anos | 2.117 |
| Pares na população final | 1.980 |
| Treino (2022→2023, 2023→2024) | 1.228 pares, 809 estudantes, 123 positivos (10,0%) |
| Teste fora do tempo (2024→2025) | 752 pares, 100 positivos (13,3%) |
| R² ao reconstruir o INDE pelos indicadores do mesmo ano | 0,990 a 1,000 (por isso o alvo é o ano seguinte) |
| Ponto de Virada preenchido por ano (alvo H2) | 2022: 860, 2023: 0, 2024: 0, 2025: 0 (H2 inviável) |
<!-- /gerado:dados -->

## 2. Arquitetura

```mermaid
flowchart LR
    X[Base PEDE xlsx<br/>abas 2022 a 2025] -->|preparar_workspace.py| V[(Volume UC<br/>pm_bronze.raw)]
    subgraph J1[Job pipeline_dados]
        V --> B[(pm_bronze<br/>abas como texto, sem nomes)]
        B --> S[(pm_silver.alunos_ano<br/>e quarentena)]
        S --> G[(pm_gold.base_modelagem<br/>e lote_producao)]
    end
    subgraph J2[Job treino_oficial]
        G --> T[12 modelos<br/>CV agrupada por estudante]
        T --> TE[Teste 2024→2025<br/>avaliado uma vez]
        TE --> QG{Quality gate v2<br/>tag gate-v2}
    end
    T --> MF[MLflow<br/>run pai e filhos]
    QG --> R[Unity Catalog<br/>pm_ml.risco_quartzo_t1]
    R --> E[Model Serving<br/>radar-apoio-pedagogico]
    subgraph J3[Job operacao_sombra]
        R --> L[Inferência em lote<br/>pm_gold.previsoes_lote]
        L --> M[Monitoramento<br/>PSI, KS e drift simulado]
    end
    E --> APP[Databricks App<br/>Streamlit]
    E --> CLI[Cliente REST]
    APP --> LOG[(pm_monitor.log_inferencias)]
    CLI --> LOG
    L --> LOG
    M --> AL[(pm_monitor<br/>métricas e alertas)]
    AL --> APP
```

Tudo que roda na Databricks está declarado no Asset Bundle ([databricks.yml](databricks.yml)):
4 jobs e o App. O endereço do workspace vem do perfil do Databricks CLI, nunca do
repositório. Descrição completa em [docs/architecture.md](docs/architecture.md).

## 3. Resultados

Teste fora do tempo (2024→2025), avaliado uma única vez, depois do gate congelado
(`reports/relatorio_oficial.json`):

<!-- gerado:modelos -->
| Modelo | Papel | PR-AUC na validação cruzada | PR-AUC no teste (IC 95%) | ROC-AUC | Recall no threshold | Precisão no threshold | Recall nos 50 primeiros |
|---|---|---|---|---|---|---|---|
| B0 prevalência constante | baseline | 0,100 | 0,133 (0,110 a 0,158) | 0,500 | 0,000 | 0,000 | 0,01 |
| B1a persistência (Quartzo em t continua) | regra | 0,188 | 0,286 (0,213 a 0,370) | 0,633 | 0,290 | 0,659 | 0,29 |
| B1b menor INDE primeiro | regra | 0,388 | 0,529 (0,438 a 0,632) | 0,871 | 0,400 | 0,580 | 0,33 |
| B2 regressão logística | baseline do gate | 0,444 | 0,582 (0,495 a 0,671) | 0,868 | 0,520 | 0,510 | 0,32 |
| C1 Random Forest (folha 5, prof. 6) | candidato | 0,406 | 0,527 (0,442 a 0,621) | 0,851 | 0,460 | 0,500 | 0,29 |

Prevalência no teste: 13,3%. Ganho de PR-AUC do candidato sobre a B2 no teste: -0,055 (IC 95% de -0,094 a -0,015, bootstrap pareado).
<!-- /gerado:modelos -->

A métrica principal é a PR-AUC, porque as classes são desbalanceadas e o que importa é a
qualidade do topo da lista. O threshold minimiza o custo com um falso negativo valendo 3
falsos positivos (deixar de acompanhar quem precisava pesa mais que uma conversa a mais).
A análise de erros (quem o modelo não vê e por quê), o recall por segmento, a calibração, o IC
por bootstrap e os estudantes não vistos no treino estão em
[docs/avaliacao_e_gate.md](docs/avaliacao_e_gate.md). As telas da Databricks e os gráficos do
run estão em [docs/evidencias/](docs/evidencias/README.md).

### Quality gate

Critérios definidos em [config/quality_gate.yaml](config/quality_gate.yaml), versionados com
as tags `gate-v1` (antes de qualquer treino) e `gate-v2` (antes do teste, D15):

<!-- gerado:gate -->
| Critério | O que mede | Limite | B2 regressão logística | C1 Random Forest |
|---|---|---|---|---|
| A1 | PR-AUC no teste de pelo menos 2 vezes a prevalência do teste | ≥ 2,00 | 4,374 (aprovado) | 3,961 (aprovado) |
| A2 | recall no threshold escolhido | ≥ 0,60 | 0,520 (**reprovado**) | 0,460 (**reprovado**) |
| A3 | precisão no threshold de pelo menos 1,5 vez a prevalência do teste | ≥ 1,50 | 3,834 (aprovado) | 3,760 (aprovado) |
| A4 | Brier skill score positivo (melhor calibrado que a prevalência constante) | > 0,00 | 0,284 (aprovado) | 0,231 (aprovado) |
| A5 | menor recall entre segmentos com pelo menos 10 positivos no teste | ≥ 0,50 | 0,455 (**reprovado**) | 0,432 (**reprovado**) |
| A6 | desvio padrão da PR-AUC média entre 5 repetições da validação cruzada agrupada (sementes diferentes) | ≤ 0,03 | 0,020 (aprovado) | 0,014 (aprovado) |
| A7 | testes de contrato (assinatura e entrada inválida) aprovados | = verdadeiro | sim (aprovado) | sim (aprovado) |
| S1 | ganho de PR-AUC no teste sobre o melhor entre B1b e B2, com IC 95% pareado acima de zero | ≥ 0,02 | não se aplica | -0,055 (**reprovado**) |

Gate versão 2. Versão promovida: **nenhuma versão**. Reprovados: B2 em A2, A5; C1 em A2, A5, S1.
<!-- /gerado:gate -->

A B2 ordena bem, mas no threshold de menor custo o recall (geral e entre as meninas) ficou
abaixo do mínimo; a Random Forest também não superou a B2 com significância. Nada foi
promovido. O que mudou para a próxima avaliação está pré-registrado em
[docs/quality_gate_v3_proposta.yaml](docs/quality_gate_v3_proposta.yaml) (D17).

### Rastreabilidade

| O que | Onde |
|---|---|
| Experimento | `/Shared/passos-magicos/risco-quartzo-t1` (run pai com um filho por modelo) |
| Run oficial | `1c6440b21227437c9403eb7ca9601a29`, com tags `git_sha`, versão Delta dos dados, versão das features e do gate, e `mlflow.log_input` da tabela gold |
| Modelo registrado | `workspace.pm_ml.risco_quartzo_t1`: v1 B2 (alias `sombra`), v2 Random Forest (alias `challenger`), v3 demonstração de reprovação; nenhum `champion` |
| Assinatura | 19 campos de entrada (12 obrigatórios) e 7 de saída; contrato em [docs/deploy_e_consumo.md](docs/deploy_e_consumo.md) |
| Código | hash do pacote gravado no run e conferido no commit do run oficial |

## 4. Deploy, consumo e monitoramento

- **Endpoint REST** `radar-apoio-pedagogico` (Model Serving, CPU, scale-to-zero), servindo a
  versão 1 em modo sombra. Entrada inválida é tratada em duas camadas: a assinatura do MLflow
  recusa tipo errado com HTTP 400; o wrapper devolve erro por registro (HTTP 200, sem
  previsão) para valor fora da faixa ou Pedra inexistente, sem derrubar o lote.
- **Cliente** [scripts/cliente_inferencia.py](scripts/cliente_inferencia.py): casos válidos
  e inválidos pela API REST, autenticado pelo perfil do CLI.
- **App** `radar-apoio-pedagogico` (Databricks Apps, Streamlit, código em [app/](app/)):
  consulta de perfis sintéticos com a explicação dos fatores, botões de entrada inválida,
  lote agregado com supressão de grupos menores que 5, monitoramento e uso responsável. O
  aviso de "não aprovado pelo gate" fica sempre no topo.
- **Lote** (job `operacao_sombra`): previsões para os estudantes de 2025, marcadas com a
  versão, o status do gate e o modo.
- **Monitoramento**: PSI por feature com faixa própria para ausentes, PSI das previsões e
  um cenário de drift simulado que precisa disparar alerta em toda execução
  ([docs/monitoring_plan.md](docs/monitoring_plan.md)).

Teste do endpoint (`reports/smoke_test_endpoint.json`):

<!-- gerado:endpoint -->
| Caso | HTTP esperado | HTTP obtido | Conforme |
|---|---|---|---|
| perfil válido intermediário | 200 | 200 | sim |
| perfil válido de risco alto | 200 | 200 | sim |
| perfil válido de risco baixo | 200 | 200 | sim |
| IDA fora da faixa 0 a 10 | 200 | 200 | sim |
| Pedra inexistente | 200 | 200 | sim |
| texto em campo numérico | 400 | 400 | sim |
| campo obrigatório ausente | 400 | 400 | sim |
| lote com 2 válidos e 1 inválido | 200 | 200 | sim |
| requisição vazia | 400 | 400 | sim |

9 de 9 casos conforme o esperado; latência mediana de 259 ms e máxima de 320 ms com o endpoint aquecido.
<!-- /gerado:endpoint -->

Operação e monitoramento (`reports/operacao.json`):

<!-- gerado:operacao -->
| Item | Valor |
|---|---|
| Lote 2025 (versão 1, alias `sombra`, gate reprovado) | 1.062 estudantes: 643 baixa, 153 média, 266 alta |
| Features com drift forte (PSI ≥ 0,25) | 8 |
| Previsões acima do limiar: treino → lote 2025 | 13,5% → 25,1% (+11,5 p.p.) |
| Drift simulado: previsões acima do limiar | 43,6% (+30,1 p.p.) |
| Alertas da última execução | real: 18 (9 ação, 9 alerta); simulado: 19 (13 ação, 6 alerta) |
| Primeira chamada do App com o endpoint em scale-to-zero | 33 s |

| Origem no log | Chamadas | Registros | Registros recusados | Latência mediana |
|---|---|---|---|---|
| app | 6 | 6 | 3 | 168 ms |
| cliente | 9 | 11 | 6 | 305 ms |
| lote | 1 | 1.062 | 0 | 273 ms |
<!-- /gerado:operacao -->

## 5. Mapa requisito → evidência

| Requisito do enunciado | Onde está a prova |
|---|---|
| 1. Definição do problema e do alvo | [docs/problema_e_alvo.md](docs/problema_e_alvo.md), [docs/auditoria_vazamento.md](docs/auditoria_vazamento.md), D1 a D3, seção 1 acima |
| 2. Qualidade e preparação dos dados | [src/passos_magicos/quality.py](src/passos_magicos/quality.py) (24 regras), [docs/transformacoes.md](docs/transformacoes.md), `reports/qualidade_dados.json`, tabelas `pm_silver.quarentena` e `pm_monitor.qualidade_*`, D8 |
| 3. Baseline e comparação de modelos | 4 baselines e 8 candidatos em [src/passos_magicos/train.py](src/passos_magicos/train.py), validação em D4, tabela da seção 3, [docs/avaliacao_e_gate.md](docs/avaliacao_e_gate.md) |
| 4. Experimentos com MLflow | experimento e run oficial da seção 3, [pipelines/05_treino_oficial.py](pipelines/05_treino_oficial.py), [src/passos_magicos/tracking.py](src/passos_magicos/tracking.py) |
| 5. Registro e versionamento | `workspace.pm_ml.risco_quartzo_t1` com assinatura e aliases, [docs/model_card.md](docs/model_card.md), D11 |
| 6. Quality gate definido antes | [config/quality_gate.yaml](config/quality_gate.yaml), tags `gate-v1` e `gate-v2`, [src/passos_magicos/gate.py](src/passos_magicos/gate.py), D9, D15, D16, D17 |
| 7. Deploy e inferência (válida e inválida) | endpoint e teste da seção 4, [docs/deploy_e_consumo.md](docs/deploy_e_consumo.md); nenhuma versão foi aprovada, então a implantada está em modo sombra e declarada como tal |
| 8. Consumo demonstrável | [app/app.py](app/app.py), [scripts/cliente_inferencia.py](scripts/cliente_inferencia.py), D19 |
| 9. Monitoramento e governança | [docs/monitoring_plan.md](docs/monitoring_plan.md), [config/monitoramento.yaml](config/monitoramento.yaml), [pipelines/07_monitoramento.py](pipelines/07_monitoramento.py), [docs/model_card.md](docs/model_card.md), D18, D20 |
| 10. Reprodutibilidade sem credenciais | seção 7, [databricks.yml](databricks.yml), [uv.lock](uv.lock) e [requirements.txt](requirements.txt), CI com gitleaks (seção 11) |

## 6. Mapa entregável → evidência

| Entregável | Onde está |
|---|---|
| 01. Repositório GitHub | este repositório, com o passo a passo da seção 7 |
| 02. Pipeline de dados e features | [pipelines/01_bronze.py](pipelines/01_bronze.py) a [03_gold.py](pipelines/03_gold.py), [src/passos_magicos/](src/passos_magicos/), `reports/qualidade_dados.json`, [docs/transformacoes.md](docs/transformacoes.md) |
| 03. Experimentos MLflow | experimento da seção 3; [telas do MLflow e gráficos do run](docs/evidencias/README.md#entregável-03-experimentos-no-mlflow), `reports/relatorio_oficial.json` |
| 04. Modelo registrado | seção 3 (rastreabilidade), [telas do Unity Catalog](docs/evidencias/README.md#entregáveis-04-e-05-modelo-registrado-e-gate), [docs/model_card.md](docs/model_card.md) |
| 05. Quality gate documentado | [docs/avaliacao_e_gate.md](docs/avaliacao_e_gate.md), seção 3 |
| 06. Deploy e inferência | seção 4, [tela do endpoint](docs/evidencias/README.md#entregável-06-endpoint), [docs/deploy_e_consumo.md](docs/deploy_e_consumo.md), `reports/smoke_test_endpoint.json` |
| 07. Aplicação ou cliente de consumo | [app/](app/), [telas do App](docs/evidencias/README.md#entregável-07-app), [scripts/cliente_inferencia.py](scripts/cliente_inferencia.py) |
| 08. Monitoramento e governança | [docs/monitoring_plan.md](docs/monitoring_plan.md), [docs/model_card.md](docs/model_card.md), `reports/operacao.json` |
| 09. Relatório técnico e apresentação | [Apresentacao_Datathon_Fase5.pdf](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/releases/download/v1.0/Apresentacao_Datathon_Fase5.pdf), na [release v1.0](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/releases/tag/v1.0) |
| 10. Vídeo demonstrativo | [Video_Datathon_Fase5.mp4](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/releases/download/v1.0/Video_Datathon_Fase5.mp4), na [release v1.0](https://github.com/LucaOliveiraPrado/tech-challenge-fase5/releases/tag/v1.0); roteiro em [reports/roteiro_video.md](reports/roteiro_video.md) |

Todas as decisões técnicas, com problema, alternativas, decisão e evidência, estão em
[reports/decisoes_tecnicas.md](reports/decisoes_tecnicas.md) (D1 a D21). O plano de trabalho
em BDD está em [docs/plano_bdd.md](docs/plano_bdd.md).

## 7. Como reproduzir

### 7.1 Local, sem Databricks (o que o CI faz)

Requisitos: [uv](https://docs.astral.sh/uv/) e git. O uv instala o Python 3.12 do
`.python-version` e as versões travadas, iguais às do ambiente serverless (D10).

```powershell
git clone https://github.com/LucaOliveiraPrado/tech-challenge-fase5.git
cd tech-challenge-fase5
uv sync --locked
uv run ruff check .
uv run pytest -q
uv run python scripts/gerar_readme.py --verificar
```

Os testes usam só dados sintéticos. Para rodar a preparação com a base real, baixe os
arquivos da pasta oficial da FIAP (github.com/FIAP/Pos_Tech_DTAT, "Fase 5/Datathon") para
`data/raw/`, que fica fora do git:

```powershell
uv run python scripts/preparar_dados.py "data/raw/BASE DE DADOS PEDE - DATATHON.xlsx"
```

### 7.2 Na Databricks Free Edition

Requisitos: conta na Free Edition, [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/install)
e a base em `data/raw/`. Troque `meu-perfil` pelo nome que quiser dar ao perfil do CLI.

```powershell
# 1. Login pelo navegador (OAuth; nenhum token em arquivo do projeto)
databricks auth login --host https://<seu-workspace>.cloud.databricks.com --profile meu-perfil

# 2. Schemas pm_*, volume com a base e experimento MLflow (idempotente)
uv run python scripts/databricks/preparar_workspace.py --perfil meu-perfil --base "data/raw/BASE DE DADOS PEDE - DATATHON.xlsx"

# 3. Pacote, jobs e App como código
databricks bundle deploy -p meu-perfil
databricks bundle run pipeline_dados -p meu-perfil
databricks bundle run treino_oficial -p meu-perfil

# 4. Endpoint: só uma versão aprovada recebe o alias champion; sem aprovação, a B2 vai em modo sombra
uv run python scripts/deploy_endpoint.py --perfil meu-perfil --alias champion
uv run python scripts/modo_sombra.py --perfil meu-perfil --versao <versão da B2>
uv run python scripts/deploy_endpoint.py --perfil meu-perfil --versao <versão da B2>

# 5. Lote e monitoramento, App e permissões mínimas do App
databricks bundle run operacao_sombra -p meu-perfil
databricks bundle run radar_app -p meu-perfil
uv run python scripts/conceder_permissoes_app.py --perfil meu-perfil

# 6. Cliente REST (casos válidos e inválidos, gravando no log) e evidências
uv run python scripts/cliente_inferencia.py --perfil meu-perfil --registrar-log
uv run python scripts/exportar_evidencias.py --perfil meu-perfil --saida reports/operacao.json
uv run python scripts/gerar_readme.py
```

O passo 4 usa o primeiro comando quando o gate aprova uma versão e os outros dois quando não
aprova (situação atual). O `relatorio_oficial.json` é um artefato do run oficial no MLflow;
copie-o para `reports/` antes de rodar `modo_sombra.py`. Os scripts Python que chamam a
Databricks autenticam pelo perfil do CLI; no Windows, defina `DATABRICKS_CLI_PATH` com o
caminho do `databricks.exe` se ele não estiver no PATH.

## 8. Limitações do ambiente (Databricks Free Edition)

| Recurso | Situação | O que fizemos |
|---|---|---|
| Model Serving com modelo próprio | disponível (CPU, scale-to-zero) | endpoint real; a primeira chamada depois de inatividade leva dezenas de segundos |
| Inference tables / AI Gateway | indisponível ("not currently supported") | log próprio em `pm_monitor.log_inferencias`, gravado por lote, App e cliente (D18) |
| Databricks Apps | disponível, com parada automática | reiniciar com `databricks bundle run radar_app`; consentimento OAuth no primeiro acesso |
| Lakehouse Monitoring e dashboards AI/BI | não testados | job próprio de PSI e KS e aba de monitoramento no App (D20) |
| Computação | só serverless, com cota diária | jobs pequenos e agendamento do monitoramento pausado |
| Clusters clássicos | indisponíveis | tudo em serverless |

Matriz completa, com a evidência de cada teste: [docs/ambiente_databricks.md](docs/ambiente_databricks.md).

## 9. Uso responsável

- A previsão é um **sinal para iniciar uma conversa**, não diagnóstico nem decisão.
- Usos proibidos: punir, excluir do programa, negar ou retirar bolsa, rotular publicamente,
  decidir sem revisão humana, usar fora da população de treino.
- Os fatores devolvidos são associações do modelo, não causas.
- Privacidade (LGPD e ECA): a base não é versionada; nomes de estudantes e avaliadores são
  descartados já na camada bronze; RA não entra no log, no App nem no repositório; as
  demonstrações usam perfis sintéticos; o lote aparece só agregado.
- Equidade: o recall entre as meninas ficou abaixo do mínimo, e esse é um dos motivos da
  reprovação no gate.

Detalhes em [docs/model_card.md](docs/model_card.md).

## 10. Estrutura do repositório

| Estrutura sugerida no enunciado | Onde está aqui |
|---|---|
| `notebooks/01_data_quality_and_features` | [pipelines/01_bronze.py](pipelines/01_bronze.py), [02_silver.py](pipelines/02_silver.py), [03_gold.py](pipelines/03_gold.py) (tarefas do job `pipeline_dados`) |
| `notebooks/02_train_and_evaluate` | [pipelines/05_treino_oficial.py](pipelines/05_treino_oficial.py) (job `treino_oficial`) |
| `notebooks/03_register_and_inference` | [pipelines/05_treino_oficial.py](pipelines/05_treino_oficial.py) (registro), [scripts/deploy_endpoint.py](scripts/deploy_endpoint.py), [pipelines/06_inferencia_lote.py](pipelines/06_inferencia_lote.py) |
| `src/data.py`, `features.py`, `train.py`, `predict.py` | [src/passos_magicos/](src/passos_magicos/), com os mesmos nomes e também `quality.py`, `evaluate.py`, `gate.py`, `monitor.py` |
| `tests/test_input_validation.py` | [tests/test_predict.py](tests/test_predict.py) e [tests/features/consumo.feature](tests/features/consumo.feature) |
| `docs/architecture.md`, `model_card.md`, `monitoring_plan.md` | [docs/](docs/) |
| `requirements.txt` | [requirements.txt](requirements.txt), gerado do [uv.lock](uv.lock) |

Os pipelines são scripts Python executados como tarefas de job serverless (D14): o mesmo
código roda local, no job e no serving, sem copiar lógica entre notebooks.

## 11. Testes e CI

- `tests/test_*.py`: testes unitários com dados sintéticos (dados, qualidade, features,
  treino, avaliação, gate, contrato, monitoramento e App).
- `tests/features/*.feature`: cenários BDD em português, executados com pytest-bdd, que
  seguem os critérios de aceite do [plano](docs/plano_bdd.md): qualidade e privacidade,
  vazamento, quality gate, contrato de entrada, drift simulado e segurança do repositório.
- [.github/workflows/ci.yml](.github/workflows/ci.yml): ruff, pytest (unitários e BDD),
  consistência do README com `reports/*.json` e gitleaks em todo o histórico, a cada push e
  pull request.
- Os números das tabelas deste README são gerados por
  [scripts/gerar_readme.py](scripts/gerar_readme.py) a partir de `reports/*.json`; o CI
  falha se o README divergir.
