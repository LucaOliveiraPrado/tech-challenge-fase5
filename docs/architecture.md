# Arquitetura

Como a solução está montada na Databricks Free Edition, do arquivo original até o consumo
e o monitoramento. Os números de cada etapa ficam no README e em `reports/*.json`; este
documento descreve os componentes e por que estão assim.

## 1. Visão geral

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

## 2. Princípios

- **Uma lógica só.** Harmonização, qualidade, features, validação de entrada e previsão
  ficam no pacote `passos_magicos` (`src/`). O mesmo código roda nos testes locais, nos
  jobs serverless e dentro do modelo servido, empacotado como wheel pelo bundle (D6, D14).
- **Tudo como código.** Jobs e App estão declarados em `databricks.yml`; o que o bundle não
  declara (schemas, volume, experimento) é criado por
  `scripts/databricks/preparar_workspace.py`, que pode rodar de novo sem mudar nada.
- **Nada do ambiente no repositório.** O endereço do workspace vem do perfil do Databricks
  CLI (OAuth); o App recebe endpoint e SQL warehouse como recursos declarados.
- **Versões iguais nos dois lados.** O ambiente local trava as mesmas versões do serverless
  versão 4, para o modelo treinado abrir igual no job e no serving (D10).

## 3. Camadas de dados (Unity Catalog, catálogo `workspace`)

| Camada | Tabela | Conteúdo | Gravada por |
|---|---|---|---|
| raw | volume `pm_bronze.raw` | arquivo original da base PEDE | `preparar_workspace.py` |
| bronze | `pm_bronze.pede_2022` a `pede_2025` | cada aba como texto, sem colunas de nomes de pessoas | `01_bronze.py` |
| silver | `pm_silver.alunos_ano` | base harmonizada (uma linha por estudante e ano) | `02_silver.py` |
| silver | `pm_silver.quarentena` | registros com violação crítica, com o motivo | `02_silver.py` |
| gold | `pm_gold.base_modelagem` | features do ano t e alvo do ano t+1, por transição | `03_gold.py` |
| gold | `pm_gold.lote_producao` | último ano, no formato do contrato, para inferência em lote | `03_gold.py` |
| gold | `pm_gold.previsoes_lote` | previsões do lote com versão, status do gate e modo | `06_inferencia_lote.py` |
| monitor | `pm_monitor.qualidade_execucoes`, `qualidade_regras` | resultado das regras de qualidade a cada execução | `02_silver.py` |
| monitor | `pm_monitor.log_inferencias` | uma linha por registro enviado ao modelo (lote, App, cliente), sem RA | lote, App e cliente |
| monitor | `pm_monitor.metricas_drift`, `alertas`, `monitoramento_execucoes` | PSI, KS, alertas e resumo de cada execução | `07_monitoramento.py` |

Todas são Delta. O treino registra no MLflow a versão Delta da tabela gold que leu
(`mlflow.log_input`), então o run aponta para os dados exatos usados.

## 4. Jobs (Asset Bundle)

| Job | Tarefas | Papel |
|---|---|---|
| `pipeline_dados` | `bronze` → `silver` → `gold` | ingestão, harmonização, qualidade com quarentena e features sem vazamento |
| `treino_esqueleto` | `treinar` | esqueleto ponta a ponta do M2: B2 no treino, registrada sem alias de produção e sem tocar no teste (D13) |
| `treino_oficial` | `treinar_avaliar_promover` | 12 modelos na validação cruzada, teste avaliado uma vez, gate v2, registro e aliases |
| `operacao_sombra` | `inferencia_lote` → `monitoramento` | lote com a versão do alias `sombra` e monitoramento; agendado toda segunda às 7h, pausado pela cota |

Todos usam computação serverless (ambiente versão 4) com o wheel do projeto como dependência.

## 5. Modelo, registro e promoção

- **Experimento** `/Shared/passos-magicos/risco-quartzo-t1`: um run pai por rodada e um run
  filho por modelo, com parâmetros, métricas de validação e teste, gráficos, relatório JSON,
  hash do pacote e commit do código.
- **Registro** `workspace.pm_ml.risco_quartzo_t1` com assinatura (entrada e saída) e tags
  `gate_status`, `versao_gate` e `run_oficial`.
- **Aliases:** `champion` só para a versão aprovada pelo gate; `challenger` para o melhor
  candidato reprovado; `sombra` para a versão servida sem aprovação (situação atual, D16).
- **Gate como código:** `config/quality_gate.yaml` (tags `gate-v1` e `gate-v2`) e
  `src/passos_magicos/gate.py`, que decide a promoção a partir das métricas medidas.

## 6. Serving e consumo

```mermaid
sequenceDiagram
    participant U as Pessoa ou sistema
    participant A as App ou cliente
    participant E as Endpoint radar-apoio-pedagogico
    participant W as Wrapper pyfunc
    participant L as pm_monitor.log_inferencias
    U->>A: perfil do estudante
    A->>E: POST /invocations (dataframe_records)
    E->>E: assinatura do MLflow (tipos e obrigatórios)
    alt tipo errado ou campo obrigatório ausente
        E-->>A: HTTP 400, nada é previsto
    else entrada no formato certo
        E->>W: registros
        W->>W: valida faixas e domínios por registro
        W-->>A: HTTP 200, previsão ou erro por registro
    end
    A->>L: INSERT parametrizado (sem RA)
    A-->>U: probabilidade, faixa, fatores e aviso
```

- **Endpoint** de Model Serving em CPU com scale-to-zero, servindo uma versão fixa do registro
  (`scripts/deploy_endpoint.py`).
- **Wrapper** `ModeloRiscoQuartzo` (`src/passos_magicos/predict.py`): valida cada registro,
  calcula as features como no treino, prevê, classifica em faixas e explica os fatores pela
  troca de cada feature pelo valor típico do treino (D11, D12).
- **App** Streamlit no Databricks Apps (`app/`): usa o service principal do App com
  permissão mínima (CAN_QUERY no endpoint, CAN_USE no warehouse, SELECT nas tabelas de
  previsão e monitoramento, MODIFY só no log), aplicada por `scripts/conceder_permissoes_app.py`.
- **Cliente** `scripts/cliente_inferencia.py`: casos válidos e inválidos pela API REST, como
  um sistema externo faria.

## 7. Monitoramento

O job `operacao_sombra` compara o lote atual com o treino: PSI por feature (com faixa própria
para ausentes) e KS, PSI das probabilidades e variação da proporção acima do limiar. Um
cenário sintético deslocado roda junto em toda execução, para provar que o alerta dispara.
Limites em `config/monitoramento.yaml`; plano completo em `docs/monitoring_plan.md` (D20).

## 8. Segurança e privacidade

- A base não é versionada (`.gitignore`) e nunca entra no CI; os testes usam dados sintéticos.
- Nomes de estudantes e avaliadores são descartados na bronze; escola e campos de um ano só,
  na silver. RA fica só em tabelas internas, nunca no log, no App ou no repositório.
- Login por OAuth no CLI; nenhum token em arquivo. O CI roda gitleaks em todo o histórico
  com regras extras para endereço de workspace, URL de App e token da Databricks.
- O App mostra o lote só em agregados, com supressão de grupos menores que 5.

## 9. Limitações que moldaram a arquitetura

| Limitação do Free Edition | Efeito no desenho |
|---|---|
| Inference tables indisponíveis | log próprio gravado por lote, App e cliente (D18) |
| Só computação serverless, com cota diária | jobs pequenos e agendamento pausado |
| Apps param depois de um tempo | reinício por `databricks bundle run radar_app` |
| Lakehouse Monitoring e dashboards não testados | job próprio de drift e aba de monitoramento no App |

Detalhes e evidência de cada teste em `docs/ambiente_databricks.md`.
