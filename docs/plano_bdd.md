# Plano BDD: Datathon Fase 5 (Passos Mágicos + Databricks)

Pós Tech FIAP, trilha AI Scientist. Autor: Luca Oliveira Prado.
Versão 0.4, 12/12/2026. Status:
- base baixada em `data/raw/` (fonte oficial: github.com/FIAP/Pos_Tech_DTAT, pasta "Fase 5/Datathon");
- **alvo decidido (D1: Pedra Quartzo em t+1)**, ver `docs/problema_e_alvo.md`;
- F1 concluída; F3 e F4 implementadas e testadas localmente (`docs/transformacoes.md`), faltando levar para tabelas Delta;
- F10 (gate) congelado na tag `gate-v1`; módulos de avaliação e treino prontos e testados com dados sintéticos;
- **F0 concluída**: workspace Free Edition criado, CLI autenticado, matriz em `docs/ambiente_databricks.md`;
- **M2 concluído (esqueleto ponta a ponta)**: pipeline bronze/silver/gold como job do bundle, modelo versão 1 no Unity Catalog, endpoint `radar-apoio-pedagogico` servindo, 9 de 9 casos do cliente conforme (`docs/deploy_e_consumo.md`);
- **M3 concluído (run oficial)**:
  - gate v2 (D15);
  - 12 modelos comparados e teste avaliado uma vez;
  - nenhuma versão aprovada: a B2, com PR-AUC 0,582, reprovou em A2 e A5;
  - endpoint em modo sombra (D16) e gate v3 pré-registrado (D17);
  - resultados em `docs/avaliacao_e_gate.md` e `docs/model_card.md`;
- **M4 concluído (consumo e monitoramento)**:
  - lote de 2025 em modo sombra;
  - log de inferências próprio, com lote, App e cliente gravando (D18);
  - App no Databricks Apps, testado no navegador (D19);
  - monitoramento com drift real e simulado (D20);
  - `docs/monitoring_plan.md`;
- **M5 em andamento (reprodutibilidade e documentação)**:
  - cenários BDD executáveis em `tests/features/` (pytest-bdd);
  - CI no GitHub Actions com ruff, pytest, conferência do README e gitleaks (D21);
  - README com mapas requisito → evidência e entregável → evidência, tabelas geradas de `reports/*.json` e passo a passo;
  - `docs/architecture.md`, `requirements.txt` e `scripts/databricks/preparar_workspace.py`;
  - o job `pipeline_completo` com dois comandos não foi criado: rodar o treino oficial de novo registraria novas versões, então o README lista os jobs em sequência;
  - falta o CI rodar no GitHub (depende do push);
- **M6 concluído (apresentação e vídeo, aprovado pelo usuário em 2026-12-16)**:
  - roteiro em `reports/roteiro_video.md`: 15 blocos e 583 palavras, perto de 3:45 no ritmo da gravação da Fase 4;
  - apresentação de 16 slides (problema, arquitetura, escolhas técnicas, avaliação, deploy, riscos e próximos passos), exportável em PDF;
  - voz gravada pelo usuário em 15 blocos, tratada (cliques de teclado removidos pelo detector de voz, 3 tentativas erradas cortadas, pausas pela pontuação, volume em -16 LUFS) e conferida por transcrição;
  - vídeo montado com 4:21: animações rápidas que começam antes da fala, 2,5 s de leitura depois da última animação de cada cena, slides animados e telas reais da Databricks (job, MLflow, Unity Catalog, endpoint, App e monitoramento) com zoom, realce e cursor, e dados pessoais borrados;
  - scripts de montagem em `scripts/video/`, para remontar se alguma fala for regravada;
  - PDF da apresentação (17 slides) gerado localmente a partir do deck;
- **M7 em andamento (entrega)**:
  - pacote em `entregavel/` (fora do git): vídeo, PDF e rascunho do TXT com link e minuto do vídeo para cada entregável;
  - falta: commit do M6, push da branch e das tags, PR para develop e release para main, release v1.0 com vídeo e PDF, repositório público (só com confirmação) e envio do TXT no FIAP ON.

> Este documento é o contrato de trabalho do projeto. Cada etapa vira uma
> **Funcionalidade** com cenários Dado/Quando/Então que funcionam como critério
> de aceite. Uma etapa só está pronta quando todos os cenários passam e a
> evidência de entrega existe. Os cenários marcados com `@automatizado` viram
> testes executáveis (pytest-bdd) no repositório.

---

## 1. Leitura do enunciado: o que realmente pesa

**Missão:** construir e implantar na Databricks um pipeline de ML reproduzível
que estime um resultado educacional, cobrindo o ciclo completo
dados → features → treino → avaliação → registro → deploy → inferência → monitoramento.

**Foco declarado: o deploy.** A entrega só está completa com evidência de uma
versão validada registrada e disponível para inferência.

### Critérios de avaliação e onde cada um é ganho

| Critério | Peso | Funcionalidades deste plano | Evidência principal |
|---|---|---|---|
| Problema, dados e desenho de validação | 15% | F1, F2, F3, F4, F5 | `docs/problema_e_alvo.md`, auditoria de vazamento, relatório de qualidade, validação out-of-time |
| Modelagem e avaliação | 20% | F6, F7 | 3 baselines + candidatos, IC bootstrap, threshold por custo, análise de erros e segmentos |
| MLflow, registro e versionamento | 15% | F8, F9 | runs comparáveis, modelo no Unity Catalog com assinatura e aliases, rastreio versão → run → commit → dados |
| **Deploy e consumo do modelo** | **25%** | F10, F11, F12 | endpoint REST servindo `@champion`, inferência válida e inválida, App de consumo |
| MLOps, monitoramento e reprodutibilidade | 15% | F10, F13, F15 | quality gate como código, testes, CI, Asset Bundle, job de drift |
| Impacto, comunicação e uso responsável | 10% | F14, F16, F17 | model card, LGPD/ECA, explicabilidade, apresentação e vídeo |

### Armadilhas que o enunciado repete (e que custam nota)

1. **Inventar rótulo** ou usar variável que só existe depois do momento da previsão (vazamento).
2. **Quality gate escolhido depois** de ver o resultado. Ele precisa ser definido *antes*.
3. **Alegar deploy em endpoint** sem ter feito. Se o recurso faltar, documentar e mostrar a alternativa.
4. Apresentar a previsão como **decisão** sobre o estudante. É sinal de apoio, nunca rótulo definitivo.
5. **Threshold sem justificativa** de falsos positivos e falsos negativos.
6. **Tokens, credenciais ou dados pessoais** no repositório ou no TXT.
7. Usar **dados sensíveis ou identificadores** como atalho preditivo. Demonstração com dados sintéticos.

---

## 2. Decisões de partida (hipóteses que os dados vão confirmar ou derrubar)

| Tema | Hipótese inicial | Como será confirmada |
|---|---|---|
| Unidade de análise | **aluno-ano** (RA, ano t) | estrutura da base após harmonização (F2) |
| Momento da previsão | **fechamento do ciclo avaliativo do ano t**, para planejar o acompanhamento do ano t+1 | todas as features precisam existir nesse momento (auditoria F1) |
| População | alunos avaliados em t que também foram avaliados em t+1 (rótulo observável) | contagem de pares por transição; atrito documentado |
| Alvo H1 (escolhido) | **Pedra Quartzo em t+1** (INDE abaixo de 6,0 no ano seguinte): 123 positivos no treino, 100 no teste; "queda de Pedra" rejeitada por regressão à média | decidido na D1 (`reports/decisoes_tecnicas.md`) |
| Alvo H2 | ~~atingir o Ponto de Virada em t+1~~ **inviável**: "Atingiu PV" só está preenchido em 2022 (100% nulo em 2023, 2024 e 2025) | registrar como alvo investigado e rejeitado, com o número, na D1 |
| Alvo H3 | regressão do **INDE em t+1** com priorização por queda prevista | usado se H1 e H2 falharem nos critérios |
| Plano de contingência | **priorização não preditiva** transparente (score de atenção com regras documentadas) | só se nenhum alvo for defensável |
| Validação | **out-of-time**: a base tem 4 anos (2022 a 2025), logo 3 transições; treina em 2022→2023 e 2023→2024 e testa em 2024→2025 se a ligação de 2025 for confiável; dentro do treino, `StratifiedGroupKFold` por RA | F2 (ligação) e F5 |

### 2.1 Achados da primeira inspeção da base (11/12/2026)

| Achado | Consequência no plano |
|---|---|
| 4 abas: PEDE2022 (860 alunos, 42 colunas), PEDE2023 (1014, 48), PEDE2024 (1156, 50), PEDE2025 (1062, 51) | 3 transições possíveis em vez de 1 ou 2; validação out-of-time mais forte |
| RA consistente de 2022 a 2024: 600 RAs em comum em 2022→2023 e 765 em 2023→2024, com 99% de concordância no ano de nascimento | ligação por RA válida nessas transições |
| **RAs renumerados em 2025**: 621 RAs coincidem com 2024, mas só 6,3% têm o mesmo ano de nascimento | ligar 2024→2025 pelo RA juntaria alunos diferentes; tentar ligação determinística (data de nascimento + gênero + INDE 24 e Pedra 24, que existem na aba 2025) aceitando só pares únicos; se não for confiável, 2025 vira o "lote de produção" para inferência em lote e monitoramento de drift |
| "Atingiu PV", "Indicado", "Rec Av1..4", "Rec Psicologia", "Destaque *", Cg/Cf/Ct só existem em 2022 | H2 inviável; essas colunas não entram como features (não existem nos outros anos) |
| Pedra Quartzo por ano: 132 (2022), 72 (2023), 112 (2024), 125 (2025) | H1 só com "Quartzo em t+1" pode ter poucos positivos; medir também "queda de Pedra" e a composição das duas |
| Distribuição de Pedra sobe ao longo dos anos (Topázio: 130 em 2022, 340 em 2025) e a FIAP publicou um "doc cálculo antigo" | possível mudança no cálculo do INDE entre anos; ler os dois documentos PEDE e checar consistência do alvo antes de aceitar H1 |
| Problemas de qualidade: Idade gravada como data em 2023; "INCLUIR" como Pedra em 38 linhas de 2024; INDE 2024 como texto; Fase em formatos diferentes (7, "FASE 1", "1A"); gênero como Menina/Menino e Feminino/Masculino; Ágata e Agata; colunas de histórico duplicadas e vazias | entram na F3 como regras e na harmonização da F2 |
| Aba 2025 traz **primeiros nomes reais dos avaliadores**; abas 2024 e 2025 trazem o nome da escola | colunas descartadas já na camada silver; nunca aparecem no repositório, no App ou no vídeo |

**Por que prever t+1 e não o ano corrente:** o INDE é uma combinação ponderada
dos indicadores do mesmo ano (IAN, IDA, IEG, IAA, IPS, IPP, IPV) e a Pedra é
uma faixa do INDE. Prever INDE ou Pedra do mesmo ano a partir dos indicadores do
mesmo ano é reconstruir uma fórmula, não aprender nada. A F1 prova isso
reconstruindo o INDE com R² próximo de 1 e usa essa prova como justificativa do
desenho.

---

## 3. Arquitetura alvo

```mermaid
flowchart LR
    A[Base PEDE + dicionário<br/>arquivo original] -->|upload| V[(Volume UC<br/>raw)]
    V --> B[(Bronze Delta<br/>1 tabela por ano)]
    B -->|harmonização + validação| S[(Silver Delta<br/>alunos_ano)]
    S -->|regras críticas| Q[(Quarentena)]
    S --> G[(Gold Delta<br/>features t + alvo t+1)]
    G --> T[Treino + avaliação<br/>baselines e candidatos]
    T --> M[MLflow<br/>experimentos]
    M --> R[Unity Catalog<br/>Model Registry]
    R --> QG{Quality gate<br/>critérios prévios}
    QG -->|aprovado: @champion| E[Model Serving<br/>endpoint REST]
    QG -->|reprovado| X[mantém versão atual]
    R --> BT[Job de inferência<br/>em lote]
    E --> APP[Databricks App<br/>Streamlit]
    E --> CLI[Cliente Python / curl]
    APP --> L[(Log de inferências<br/>Delta)]
    BT --> P[(Gold previsoes)]
    L --> MON[Job de monitoramento<br/>qualidade + drift PSI]
    P --> MON
    MON --> D[Dashboard + alertas]
```

Tudo que roda no Databricks é declarado num **Databricks Asset Bundle**
(`databricks.yml`), então o pipeline inteiro é reproduzido com dois comandos:
`databricks bundle deploy` e `databricks bundle run pipeline_completo`.

---

## 4. Ferramentas (todas gratuitas)

| Camada | Ferramenta | Uso | Observação |
|---|---|---|---|
| Plataforma | **Databricks Free Edition** | notebooks serverless, Delta, Unity Catalog, MLflow, Model Serving, Jobs, Apps | limites confirmados na doc oficial (ver seção 8) |
| Automação Databricks | **Databricks CLI + Asset Bundles + databricks-sdk** | eu crio tabelas, jobs, endpoint e app por código | login OAuth feito por você no navegador; nenhum token em arquivo do repo |
| Linguagem e ambiente | Python 3.11+, **uv**, `requirements.txt` gerado do `uv.lock` | ambiente local idêntico ao do job | uv já instalado na sua máquina |
| Dados | pandas, PySpark (no Databricks), openpyxl | ingestão e harmonização | |
| Validação de dados | **pandera** (ou checagens próprias em PySpark) | tipos, nulos, faixas, domínios, duplicidade | relatório em Delta e JSON |
| Modelagem | scikit-learn, **LightGBM**, Optuna (orçamento pequeno) | baselines, candidatos, calibração | se o PyPI estiver bloqueado no serverless: `HistGradientBoostingClassifier` do scikit-learn |
| Explicabilidade | **SHAP** (contribuições nativas do LightGBM no serving) | fatores globais e por previsão | |
| Rastreamento | **MLflow 3** (nativo no Databricks) | params, métricas, artefatos, datasets, modelo com assinatura | |
| Registro | **Unity Catalog Model Registry** | versões, aliases `@challenger` e `@champion`, linhagem | |
| Deploy | **Model Serving** (CPU, serverless, scale-to-zero) + job de inferência em lote | endpoint REST + lista priorizada | plano B: API FastAPI local carregando o modelo do registro, documentada como tal |
| Consumo | **Databricks App em Streamlit** + script cliente + notebook + curl | interface leve que explica a previsão | limite de 3 apps e 24h de execução por start |
| Monitoramento | tabela Delta de logs, job agendado de **PSI/KS**, dashboard AI/BI (ou notebook) | drift, qualidade, operação | Lakehouse Monitoring se o Free Edition liberar |
| Qualidade de código | **pytest**, **pytest-bdd**, ruff, pre-commit, **gitleaks** | testes, lint, bloqueio de segredos | |
| CI | **GitHub Actions** | lint + testes com dados sintéticos a cada PR | gh já autenticado na conta LucaOliveiraPrado |
| Diagramas | Mermaid | arquitetura no README | renderiza no GitHub |
| Apresentação | python-pptx / PowerPoint → PDF | relatório técnico e slides | |
| Vídeo | **ffmpeg**, faster-whisper (GPU local), Playwright (gravação de tela), voz do Windows para cronometrar o roteiro | gravação das telas, sincronia com sua voz, legenda, montagem | ffmpeg já instalado |

---

## 5. Funcionalidades (BDD)

Convenções dos cenários: "eu" é o Claude executando; "você" é o Luca.
Valores numéricos marcados como *proposta* são fixados com dado real antes do
treino e registrados no log de decisões (`reports/decisoes_tecnicas.md`, D1..Dn).

---

### F0. Ambiente verificado e repositório seguro

- **Critério:** suporte a todos (pré-requisito). **Requisitos:** 10 e observação sobre o ambiente.
- **Ferramentas:** Databricks Free Edition, Databricks CLI, gh, uv, gitleaks.
- **Evidência:** `docs/ambiente_databricks.md` (matriz de capacidades com captura de tela), seção "Limitações do ambiente" no README.

```gherkin
# language: pt
Funcionalidade: Ambiente de trabalho verificado e reproduzível
  Como cientista de dados do projeto
  Quero saber exatamente o que o Databricks Free Edition permite
  Para planejar o deploy sem prometer o que o ambiente não entrega

  Cenário: Workspace autenticado sem expor credenciais
    Dado que você criou a conta no Databricks Free Edition
    E que eu instalei o Databricks CLI
    Quando você concluir o login com "databricks auth login" no navegador
    Então "databricks current-user me" retorna o seu usuário
    E nenhum token aparece em arquivo versionado ou no histórico do git

  Esquema do Cenário: Matriz de capacidades do workspace
    Dado o workspace autenticado
    Quando eu executar o teste mínimo de "<recurso>"
    Então o status (disponível, limitado ou indisponível) é registrado em docs/ambiente_databricks.md com captura
    E se estiver indisponível o "<plano_b>" é ativado e declarado no README

    Exemplos:
      | recurso                          | plano_b                                                         |
      | Unity Catalog: schema e volume   | arquivos do workspace + tabelas Delta gerenciadas               |
      | MLflow experimentos              | sem alternativa: bloqueante, escalar para você                  |
      | Registro de modelos no UC        | registro MLflow disponível no workspace                         |
      | Model Serving CPU modelo próprio | API FastAPI local carregando o modelo do registro + lote        |
      | Inference tables / AI Gateway    | log próprio em Delta gravado pelo App e pelo cliente            |
      | Databricks Apps                  | Streamlit local consumindo o endpoint                           |
      | Jobs com agendamento             | notebook orquestrador com dbutils.notebook.run                  |
      | Asset Bundles pelo CLI           | importação de notebooks + criação de job pelo SDK               |
      | Lakehouse Monitoring             | job próprio de PSI/KS + tabela de métricas                      |
      | Dashboard AI/BI                  | gráficos no notebook e aba de monitoramento no App              |
      | pip install do PyPI no serverless| somente scikit-learn nativo (HistGradientBoosting)              |
      | Secrets                          | variáveis de ambiente locais e recursos declarados no App       |

  Cenário: Ambiente local reproduzível
    Dado um clone limpo do repositório
    Quando executar "uv sync" e "uv run pytest"
    Então todos os testes passam sem acesso à base real, usando dados sintéticos

  @automatizado
  Cenário: Repositório bloqueia dados reais e segredos
    Dado o .gitignore cobrindo data/, .env, .databrickscfg e arquivos xlsx/csv da base
    Quando alguém tentar commitar um token ou um arquivo da base original
    Então o pre-commit com gitleaks e o CI reprovam o commit
```

---

### F1. Definição do problema e do alvo

- **Critério:** Problema, dados e validação (15%). **Requisito 1.**
- **Ferramentas:** notebook de EDA no Databricks, pandas, dicionário de dados.
- **Evidência:** `docs/problema_e_alvo.md`, `docs/auditoria_vazamento.md`, decisão D1 com números reais.

```gherkin
# language: pt
Funcionalidade: Problema de ML coerente com a estrutura real dos dados
  Como cientista de dados da Passos Mágicos
  Quero um alvo observável, bem definido e com exemplos suficientes
  Para que o modelo apoie o acompanhamento sem inventar rótulos

  Cenário: Documento do problema completo
    Dado o dicionário de dados e a base harmonizada
    Quando eu escrever docs/problema_e_alvo.md
    Então ele contém objetivo, variável-alvo, população, unidade de análise, momento da previsão, hipótese de uso e limitações do dataset

  Esquema do Cenário: Escolha do alvo por critérios objetivos
    Dado o alvo candidato "<alvo>"
    Quando eu medir observabilidade, número de positivos, prevalência por ano, consistência da definição entre anos e alinhamento ao uso
    Então o alvo só é aceito se for observado diretamente na base, tiver pelo menos 100 positivos no treino e 40 no teste (proposta) e a mesma definição em todos os anos
    E o resultado da medição entra na decisão D1, aceito ou rejeitado

    Exemplos:
      | alvo                                             |
      | H1 risco em t+1 (Pedra Quartzo ou piora)         |
      | H2 atingir Ponto de Virada em t+1                |
      | H3 INDE em t+1 (regressão + priorização)         |

  Cenário: Nenhum alvo é defensável
    Dado que H1, H2 e H3 falharam nos critérios
    Quando eu documentar a limitação
    Então proponho uma priorização não preditiva com regras transparentes e explico por que não há modelo supervisionado

  @automatizado
  Cenário: Auditoria de vazamento por coluna
    Dado a lista completa de colunas da base
    Quando eu classificar cada coluna como "disponível em t", "existe só em t+1", "derivada do alvo" ou "identificador/sensível"
    Então apenas colunas "disponível em t" entram nas features
    E um teste automatizado falha se uma coluna proibida entrar no conjunto de features

  Cenário: Prova de que prever o ano corrente seria trivial
    Dado que o INDE é uma combinação ponderada dos indicadores do mesmo ano
    Quando eu reconstruir o INDE a partir dos indicadores do mesmo ano
    Então o R² próximo de 1 fica registrado como justificativa para prever t+1

  Cenário: Atrito entre anos não vira rótulo inventado
    Dado alunos presentes em t e ausentes em t+1
    Quando eu medir a taxa de atrito por fase
    Então ela é reportada como limitação e possível viés de seleção
    Mas a ausência não é rotulada como evasão, porque a base não define esse evento
```

---

### F2. Ingestão e camadas de dados no Databricks

- **Critério:** Problema, dados e validação (15%). **Requisito 2, entregável 02.**
- **Ferramentas:** Volume do Unity Catalog, PySpark, Delta Lake, `config/mapa_colunas.yaml`.
- **Evidência:** notebook `01_data_quality_and_features`, tabelas listadas no README, captura do Catalog Explorer.

```gherkin
# language: pt
Funcionalidade: Dados brutos e preparados separados em tabelas Delta
  Como responsável pelo pipeline
  Quero ingestão rastreável e harmonização determinística
  Para que qualquer pessoa reproduza as mesmas tabelas

  Contexto:
    Dado o arquivo original da base no volume "raw" do Unity Catalog

  Cenário: Ingestão na camada bronze
    Quando a tarefa "ingestao" rodar
    Então existe uma tabela Delta bronze por ano com as colunas originais
    E cada linha tem _arquivo_origem, _aba e _ingestao_ts
    E a contagem de linhas de cada tabela é igual à do arquivo original

  Cenário: Harmonização na camada silver
    Dado que os nomes das colunas variam entre os anos
    Quando a tarefa "harmonizacao" aplicar o mapa de colunas versionado
    Então a tabela silver alunos_ano fica em formato longo, uma linha por (ra, ano), com tipos e nomes padronizados

  Cenário: Ligação entre anos sem juntar alunos diferentes
    Dado que o RA é consistente de 2022 a 2024 e foi renumerado em 2025
    Quando a tarefa "ligacao" montar os pares (t, t+1)
    Então 2022→2023 e 2023→2024 são ligados pelo RA, com checagem de ano de nascimento e gênero
    E 2024→2025 só é ligado por data de nascimento, gênero e INDE 24 quando o par for único
    E a taxa de pares ligados, ambíguos e descartados fica no relatório de qualidade
    Mas se a ligação de 2025 não for confiável, 2025 é usado só como lote de produção, sem rótulo

  @automatizado
  Cenário: Pipeline idempotente
    Quando a ingestão e a harmonização rodarem duas vezes seguidas
    Então o número de linhas não muda e não há duplicatas

  Cenário: Versão dos dados rastreável
    Quando o treino ler a tabela gold
    Então a versão Delta da tabela é registrada no run do MLflow
```

---

### F3. Qualidade e preparação dos dados

- **Critério:** Problema, dados e validação (15%). **Requisito 2.**
- **Ferramentas:** pandera ou checagens PySpark, Delta, JSON de relatório.
- **Evidência:** tabela `pm_monitor.qualidade_relatorio`, `reports/qualidade_dados.json`, `docs/transformacoes.md`.

```gherkin
# language: pt
Funcionalidade: Verificações de qualidade antes do treino
  Como cientista de dados
  Quero barrar registros inválidos e documentar cada transformação
  Para que o modelo não aprenda com erro de digitação ou inconsistência

  @automatizado
  Esquema do Cenário: Regras de qualidade
    Dado a tabela silver alunos_ano
    Quando a verificação "<verificacao>" rodar com a regra "<regra>"
    Então violações de severidade "<severidade>" são tratadas conforme a política

    Exemplos:
      | verificacao          | regra                                                    | severidade  |
      | tipos                | indicadores numéricos, fase e ano inteiros               | crítica     |
      | duplicidade          | (ra, ano) único                                          | crítica     |
      | faixas plausíveis    | indicadores entre 0 e 10, idade entre 5 e 30             | crítica     |
      | domínio              | Pedra em Quartzo, Ágata, Ametista ou Topázio; fase válida| crítica     |
      | nulos                | percentual de nulos por coluna e por ano                 | alerta      |
      | consistência         | INDE igual à fórmula do dicionário com tolerância 0,01   | alerta      |
      | distribuição do alvo | prevalência do alvo por ano e por fase                   | informativa |
      | datas corrompidas    | idade gravada como data (aba 2023) recalculada pela data de nascimento | alerta |
      | valores fora do domínio | Pedra "INCLUIR" (aba 2024) tratada como ausente      | alerta      |
      | categorias           | gênero, Pedra, fase e instituição normalizados por mapa versionado | alerta |

  Cenário: Política para violações críticas
    Dado registros que violam uma regra crítica
    Quando a validação terminar
    Então eles vão para a tabela de quarentena com o motivo
    E o pipeline para se a quarentena passar de 5% das linhas (proposta)

  Cenário: Transformações documentadas
    Quando eu tratar nulos, padronizar categorias ou converter tipos
    Então cada transformação aparece em docs/transformacoes.md com motivo e impacto em número de linhas
```

---

### F4. Engenharia de features sem vazamento

- **Critério:** Problema, dados e validação (15%). **Arquitetura: feature engineering.**
- **Ferramentas:** scikit-learn `Pipeline` + `ColumnTransformer`, tabela gold Delta.
- **Evidência:** `src/features.py`, `config/features.yaml`, teste `test_features_sem_vazamento.py`.

```gherkin
# language: pt
Funcionalidade: Features construídas só com informação do ano t
  Como cientista de dados
  Quero transformações reproduzíveis e idênticas no treino e no serving
  Para evitar vazamento e divergência entre treino e produção

  Cenário: Montagem do par features t e alvo t+1
    Dado a tabela silver validada
    Quando a tarefa "features" juntar o ano t com o ano t+1 pelo RA
    Então a tabela gold tem as features do ano t e apenas o alvo do ano t+1

  Cenário: Features permitidas
    Então entram indicadores do ano t, Pedra t em escala ordinal, fase t, defasagem t, anos no programa, notas por disciplina t, recomendações t e variações t-1 para t quando existirem
    E a ausência de histórico gera uma flag explícita em vez de valor inventado

  @automatizado
  Cenário: Features proibidas
    Então RA, nome e qualquer coluna do ano t+1 ficam fora das features
    E atributos sensíveis como gênero ficam fora das features e só são usados na auditoria de equidade

  @automatizado
  Cenário: Pré-processamento ajustado só no treino
    Dado o pipeline de pré-processamento com imputação, flags de ausência, one-hot e escala
    Quando o pipeline for ajustado
    Então ele vê apenas dados de treino
    E o mesmo objeto é salvo dentro do modelo registrado, de modo que o serving aplica a mesma transformação
```

---

### F5. Desenho de validação

- **Critério:** Problema, dados e validação (15%). **Diretrizes de modelagem.**
- **Ferramentas:** scikit-learn (`StratifiedGroupKFold`), split temporal próprio.
- **Evidência:** seção "Validação" em `docs/problema_e_alvo.md`, diagrama do split, métricas por subconjunto.

```gherkin
# language: pt
Funcionalidade: Validação que respeita tempo e estudante
  Como avaliador do modelo
  Quero métricas que representem o uso real no próximo ciclo
  Para não apresentar resultado otimista demais

  Cenário: Teste fora do tempo
    Dado os pares de transição disponíveis
    Quando eu separar os dados
    Então o treino usa as transições mais antigas e o teste usa a transição mais recente
    E o conjunto de teste é avaliado uma única vez, depois da escolha do modelo e do threshold

  Cenário: Validação cruzada agrupada por estudante
    Dado o conjunto de treino
    Quando eu ajustar hiperparâmetros e threshold
    Então uso StratifiedGroupKFold com 5 folds agrupado por RA
    E nenhum estudante aparece ao mesmo tempo em treino e validação de um mesmo fold

  Cenário: Robustez para estudantes novos
    Quando eu avaliar no teste
    Então reporto as métricas também no subconjunto de estudantes que não aparecem no treino
```

---

### F6. Baselines, candidatos e métricas

- **Critério:** Modelagem e avaliação (20%). **Requisito 3.**
- **Ferramentas:** scikit-learn, LightGBM, Optuna, MLflow.
- **Evidência:** notebook `02_train_and_evaluate`, `reports/metricas.json`, tabela comparativa no README (números lidos do JSON).

```gherkin
# language: pt
Funcionalidade: Comparação honesta entre referência e candidatos
  Como cientista de dados
  Quero saber quanto o modelo ganha sobre abordagens simples
  Para justificar a complexidade e a escolha final

  Esquema do Cenário: Modelos treinados e comparados
    Dado o mesmo split e as mesmas features
    Quando eu treinar "<modelo>" do tipo "<tipo>"
    Então suas métricas de validação cruzada e de teste ficam registradas no MLflow

    Exemplos:
      | modelo                                              | tipo       |
      | B0 classe majoritária / prevalência                 | baseline   |
      | B1 regra de persistência (risco em t prevê t+1)     | baseline   |
      | B2 regressão logística regularizada                 | baseline   |
      | C1 Random Forest                                    | candidato  |
      | C2 LightGBM com busca Optuna de até 50 tentativas   | candidato  |

  Cenário: Métrica principal justificada
    Dado que a classe de interesse é minoritária e perder um aluno em risco custa mais que uma conversa extra
    Então a métrica principal é PR-AUC
    E as complementares são recall e precisão no threshold, F2, ROC-AUC, Brier e recall@K

  Esquema do Cenário: Threshold escolhido por custo, não por conveniência
    Dado as previsões fora da amostra da validação cruzada
    Quando o custo de um falso negativo for "<razao>" vezes o de um falso positivo
    Então registro o threshold de menor custo esperado, a quantidade de alunos sinalizados e o recall

    Exemplos:
      | razao |
      | 1     |
      | 2     |
      | 3     |
      | 5     |

  Cenário: Capacidade da ONG
    Dado que a ONG consegue acompanhar K alunos extras por ciclo
    Quando eu ordenar os alunos pela probabilidade prevista
    Então informo quantos alunos em risco estão entre os K primeiros, para K em 25, 50 e 100

  Cenário: Incerteza das métricas
    Quando eu avaliar no teste
    Então cada métrica tem intervalo de confiança de 95% por bootstrap
    E a diferença entre candidato e melhor baseline tem IC por bootstrap pareado

  Cenário: Probabilidades calibradas
    Quando eu medir Brier e a curva de calibração
    Então, se a calibração for ruim, aplico calibração isotônica ou sigmoide ajustada só no treino
    E a saída é comunicada em faixas de risco (baixo, médio, alto) com a probabilidade ao lado
```

---

### F7. Análise de erros e explicabilidade

- **Critério:** Modelagem e avaliação (20%) e Uso responsável (10%).
- **Ferramentas:** SHAP, matplotlib, MLflow artifacts.
- **Evidência:** `reports/analise_erros.md`, gráficos como artefatos do run.

```gherkin
# language: pt
Funcionalidade: Entender onde o modelo erra e por quê
  Como cientista de dados
  Quero que uma métrica agregada não esconda erros relevantes
  Para comunicar limites com honestidade

  Cenário: Quem o modelo deixa passar
    Dado a matriz de confusão no threshold escolhido
    Quando eu analisar os falsos negativos
    Então descrevo o perfil agregado deles e uma hipótese para cada padrão encontrado

  Cenário: Desempenho por segmento só quando há base
    Dado os segmentos fase, tipo de instituição de ensino e gênero (este só para auditoria)
    Quando um segmento tiver pelo menos 30 exemplos no teste
    Então reporto recall, precisão e PR-AUC do segmento e a diferença para o geral
    Mas segmentos menores aparecem como "amostra insuficiente" em vez de número enganoso

  Cenário: Explicação global e local
    Quando eu calcular valores SHAP
    Então existe um gráfico global de importância e direção
    E cada previsão servida traz os 3 fatores que mais pesaram, em linguagem simples
```

---

### F8. Experimentos com MLflow

- **Critério:** MLflow, registro e versionamento (15%). **Requisito 4, entregável 03.**
- **Ferramentas:** MLflow 3 no Databricks.
- **Evidência:** link do experimento, capturas da tela de comparação, `reports/experimentos.json`.

```gherkin
# language: pt
Funcionalidade: Todo experimento é rastreável e comparável
  Como avaliador
  Quero saber qual run originou o modelo escolhido
  Para reproduzir o resultado sem depender de memória

  @automatizado
  Cenário: Conteúdo mínimo de cada run
    Quando um modelo for treinado
    Então o run registra parâmetros, métricas de validação e teste, curvas PR e ROC, matriz de confusão, curva de calibração e lista de features
    E as tags git_sha, versao_dados_delta, versao_features e versao_gate
    E o dataset de entrada via mlflow.log_input

  Cenário: Comparação organizada
    Então cada rodada completa é um run pai "comparacao_modelos" com um run filho por modelo
    E a tela de comparação do MLflow mostra baseline e candidatos lado a lado

  Cenário: Rastreio de ponta a ponta
    Dado a versão do modelo com alias champion
    Quando eu consultar o run de origem
    Então chego ao commit do código, à versão Delta dos dados e à versão do gate usadas
```

---

### F9. Registro e versionamento

- **Critério:** MLflow, registro e versionamento (15%). **Requisito 5, entregável 04.**
- **Ferramentas:** Unity Catalog Model Registry, MLflow `infer_signature`.
- **Evidência:** captura do modelo no Catalog Explorer com versões, aliases, assinatura e linhagem; contrato de entrada e saída no README.

```gherkin
# language: pt
Funcionalidade: Modelo registrado com identificação inequívoca
  Como responsável pelo deploy
  Quero saber exatamente qual versão está em produção e com qual contrato
  Para promover e reverter com segurança

  Cenário: Registro com assinatura
    Quando o melhor candidato for registrado no Unity Catalog
    Então a versão tem assinatura de entrada e saída, exemplo de entrada, requisitos de pacotes e descrição
    E recebe o alias "challenger"

  Cenário: Contrato documentado
    Então nome do modelo, versão, campos de entrada com tipos e faixas e campos de saída estão no README e no model card

  Cenário: Linhagem visível
    Quando eu abrir o modelo no Catalog Explorer
    Então a linhagem liga a versão à tabela gold usada no treino
```

---

### F10. Quality gate

- **Critério:** MLOps (15%) e Deploy (25%). **Requisito 6, entregável 05.**
- **Ferramentas:** `config/quality_gate.yaml`, `src/gate.py`, MLflow, UC aliases.
- **Evidência:** commit do YAML anterior ao treino, `reports/quality_gate.json`, tag `gate_status` na versão do modelo, demonstração de reprovação.

**Critérios congelados em 12/12/2026** (`config/quality_gate.yaml`, tag `gate-v1`,
antes de qualquer treino; justificativa na D9). Eles substituem a proposta inicial:
com a prevalência real conhecida, os limites passaram a ser relativos a ela, e o
gate ganhou uma regra explícita de promoção.

| # | Critério | Regra congelada |
|---|---|---|
| A1 | Poder de ordenação | PR-AUC no teste de pelo menos 2 vezes a prevalência do teste |
| A2 | Sensibilidade operacional | recall no threshold (escolhido na validação, custo FN = 3 × FP) de pelo menos 0,60 |
| A3 | Precisão útil | precisão no threshold de pelo menos 1,5 vez a prevalência |
| A4 | Calibração | Brier skill score positivo (melhor que a prevalência constante) |
| A5 | Equidade | menor recall entre segmentos com pelo menos 10 positivos no teste de pelo menos 0,50 |
| A6 | Estabilidade (v2) | desvio padrão da PR-AUC média entre 5 repetições da validação cruzada de no máximo 0,03. No v1 era o desvio entre folds de no máximo 0,08, trocado na D15 porque media o sorteio dos folds |
| A7 | Contrato | testes de assinatura e de entrada inválida aprovados |
| S1 | Superioridade | ganho de PR-AUC de pelo menos 0,02 sobre o melhor entre B1b e B2, com IC 95% pareado acima de zero |

Regra de promoção, nesta ordem:
1. O candidato vira champion se atender A1 a A7 e S1.
2. Senão, a regressão logística (B2) vira champion se atender A1 a A7.
3. Senão, nada é promovido.

```gherkin
# language: pt
Funcionalidade: Promoção só com critérios definidos antes
  Como responsável pela governança do modelo
  Quero que a promoção dependa de regras fixadas antes do resultado
  Para que a escolha não seja feita por conveniência

  Cenário: Critérios congelados antes do treino
    Dado o arquivo config/quality_gate.yaml
    Quando ele for commitado e marcado com a tag "gate-v1"
    Então a data do commit é anterior a todos os runs de treino do experimento oficial

  @automatizado
  Cenário: Candidato aprovado
    Dado um candidato que atende A1 a A7 e S1
    Quando o gate rodar
    Então o relatório JSON lista cada critério com valor medido, limite e resultado
    E a versão recebe a tag gate_status=aprovado e o alias "champion"

  @automatizado
  Cenário: Candidato reprovado
    Dado um candidato propositalmente fraco
    Quando o gate rodar
    Então a versão recebe gate_status=reprovado com os critérios que falharam
    E o alias "champion" continua apontando para a versão anterior

  Cenário: Mudança de critério
    Quando um critério precisar mudar
    Então nasce "gate-v2" com justificativa registrada no log de decisões
    Mas nunca com base no resultado do conjunto de teste
```

---

### F11. Deploy e inferência

- **Critério:** Deploy e consumo (25%). **Requisito 7, entregável 06.**
- **Ferramentas:** Model Serving (CPU, Small, scale-to-zero), wrapper `mlflow.pyfunc` com validação pydantic, Databricks Jobs.
- **Evidência:** captura do endpoint "Ready" servindo a versão champion, entrada e saída reais de teste, teste de entrada inválida, `reports/smoke_test_endpoint.json`.

```gherkin
# language: pt
Funcionalidade: Versão aprovada disponível para inferência
  Como sistema da ONG que planeja o acompanhamento
  Quero enviar dados de um aluno e receber um sinal de risco interpretável
  Para priorizar conversas pedagógicas

  Contexto:
    Dado o endpoint "radar-apoio-pedagogico" servindo a versão com alias champion

  Cenário: Inferência válida com saída interpretável
    Quando eu enviar um registro válido de perfil sintético
    Então a resposta traz probabilidade_risco, faixa_risco, os 3 principais fatores, versao_modelo e um aviso de uso responsável
    E a resposta chega em menos de 1 segundo com o endpoint aquecido (proposta)

  @automatizado
  Esquema do Cenário: Entrada inválida tratada sem derrubar o serviço
    Quando eu enviar um registro com "<problema>"
    Então recebo um erro claro indicando o campo e o motivo
    E nenhum stack trace ou dado interno aparece na resposta

    Exemplos:
      | problema                         |
      | campo obrigatório ausente        |
      | texto em campo numérico          |
      | indicador fora da faixa 0 a 10   |
      | fase inexistente                 |
      | lista de registros vazia         |

  Cenário: Lote com registros mistos
    Quando eu enviar um lote com registros válidos e inválidos
    Então os válidos recebem previsão e os inválidos recebem erro individual

  Cenário: Rollback de versão
    Quando o alias champion voltar para a versão anterior
    Então o endpoint passa a servir essa versão e a troca fica registrada

  Cenário: Inferência em lote para o ciclo
    Quando o job "inferencia_lote" rodar sobre a tabela gold do último ano
    Então a tabela gold previsoes recebe probabilidade, faixa, versão do modelo e data de execução

  Cenário: Plano B se Model Serving não estiver disponível
    Dado que a matriz da F0 marcou Model Serving como indisponível
    Então sirvo o modelo do registro por uma API FastAPI local e pelo job em lote
    E o README declara explicitamente que não houve deploy em endpoint Databricks
```

---

### F12. Consumo demonstrável

- **Critério:** Deploy e consumo (25%). **Requisito 8, entregável 07.**
- **Ferramentas:** Databricks App em Streamlit, `scripts/cliente_inferencia.py`, notebook `03_register_and_inference`, curl.
- **Evidência:** link e capturas do App, saída do script, exemplo curl no README.

```gherkin
# language: pt
Funcionalidade: Aplicação que consome e explica a previsão
  Como coordenação pedagógica da ONG
  Quero ver o sinal de risco explicado em linguagem simples
  Para usar como ponto de partida de uma conversa, nunca como veredito

  Cenário: Consulta pelo App
    Dado o App "Radar de Apoio Pedagógico" publicado no Databricks
    Quando eu preencher um perfil sintético e enviar
    Então vejo a faixa de risco, a probabilidade com sua incerteza e os fatores principais em português simples
    E vejo o aviso de que a previsão é um sinal de apoio e não substitui a avaliação humana

  Cenário: Formulário inválido
    Quando eu enviar um valor fora da faixa
    Então o App mostra a mensagem de erro devolvida pela validação, sem quebrar

  Cenário: Consumo por código
    Quando eu rodar o script cliente com um arquivo JSON de exemplo
    Então ele autentica pelo perfil do Databricks CLI, chama o endpoint e imprime a resposta formatada

  Cenário: Cada chamada fica registrada
    Quando o App ou o cliente fizer uma chamada
    Então a tabela de log de inferências recebe id, data, versão do modelo, entradas, saída, latência e status

  Cenário: Limite de execução do App
    Dado que o Free Edition para o App após 24 horas
    Então o README explica como reiniciar e o App é reiniciado antes da gravação do vídeo
```

---

### F13. Monitoramento

- **Critério:** MLOps (15%). **Requisito 9, entregável 08.**
- **Ferramentas:** tabelas Delta de log, job agendado de monitoramento, PSI/KS, dashboard.
- **Evidência:** `docs/monitoring_plan.md`, tabela `pm_monitor.metricas_drift`, captura do dashboard, simulação de drift com alerta disparado.

```gherkin
# language: pt
Funcionalidade: Sinais de mudança de dados e degradação
  Como responsável pela operação do modelo
  Quero saber quando os dados mudaram ou o modelo piorou
  Para reavaliar ou retreinar no momento certo

  Esquema do Cenário: Métricas acompanhadas
    Quando o job de monitoramento rodar
    Então ele calcula "<metrica>" e compara com o limite "<limite>"

    Exemplos:
      | metrica                                   | limite                              |
      | PSI por feature contra a referência       | alerta acima de 0,10, ação acima de 0,25 |
      | proporção de alunos em faixa alta         | variação acima de 10 pontos         |
      | taxa de entradas inválidas                | acima de 5%                          |
      | taxa de erro e latência p95 do endpoint   | acima de 1% ou de 2 segundos        |
      | PR-AUC e recall realizados com rótulo real| queda acima de 0,05 contra o teste  |

  Cenário: Drift simulado dispara alerta
    Dado um lote sintético com distribuição deslocada de propósito
    Quando o job de monitoramento rodar sobre ele
    Então o alerta de drift aparece na tabela de métricas e no dashboard

  Cenário: Rótulo com atraso
    Dado que o rótulo real só chega na avaliação do ano seguinte
    Então o plano descreve como juntar previsões e rótulos e quando o desempenho real é medido

  Cenário: Política de retreino
    Então o plano define gatilhos (drift de ação, queda de desempenho, nova base anual) e exige que o novo modelo passe pelo mesmo quality gate
```

---

### F14. Governança, privacidade e uso responsável

- **Critério:** Impacto, comunicação e uso responsável (10%). **Requisito 9.**
- **Ferramentas:** model card, permissões do Unity Catalog, dados sintéticos.
- **Evidência:** `docs/model_card.md`, seção de governança no `monitoring_plan.md`, slides de uso responsável.

```gherkin
# language: pt
Funcionalidade: Uso responsável de dados de crianças e adolescentes
  Como equipe que trabalha com dados de estudantes em vulnerabilidade
  Quero limites de uso claros e proteção de dados
  Para que o modelo ajude sem rotular nem expor ninguém

  Cenário: Dados pessoais protegidos
    Então nenhum dado identificável vai para o repositório, para o App ou para o vídeo
    E as demonstrações usam perfis sintéticos
    E o model card cita LGPD, em especial o tratamento de dados de crianças e adolescentes, e o ECA

  @automatizado
  Cenário: Colunas com nomes reais descartadas na entrada
    Dado que a aba 2025 traz primeiros nomes reais dos avaliadores e as abas 2024 e 2025 trazem o nome da escola
    Quando a camada silver for gerada
    Então essas colunas não existem em nenhuma tabela silver ou gold
    E um teste falha se alguma delas reaparecer

  Cenário: Limites de uso explícitos
    Então o model card lista usos pretendidos (priorizar conversas e apoio) e usos proibidos (punir, excluir, negar bolsa ou decidir sem revisão humana)

  Cenário: Incerteza comunicada
    Então toda saída mostra faixa, probabilidade e aviso, e o App nunca exibe a previsão como decisão

  Cenário: Correlação não é causalidade
    Então os fatores explicados são descritos como associações do modelo, não como causas do risco
```

---

### F15. Reprodutibilidade e MLOps

- **Critério:** MLOps (15%). **Requisito 10, entregável 01.**
- **Ferramentas:** GitHub, GitHub Actions, Asset Bundle, uv, pytest, pytest-bdd, ruff.
- **Evidência:** README com passo a passo, CI verde, `databricks.yml`, `requirements.txt`.

Estrutura do repositório (a sugerida pelo enunciado, com extras):

```
tech-challenge-fase5/
├── README.md                 mapa "requisito → evidência", passo a passo, limitações
├── databricks.yml            Asset Bundle: jobs, endpoint, app
├── notebooks/
│   ├── 00_ambiente_e_capacidades
│   ├── 01_data_quality_and_features
│   ├── 02_train_and_evaluate
│   ├── 03_register_and_inference
│   └── 04_monitoring
├── src/passos_magicos/       data.py, quality.py, features.py, train.py, evaluate.py, gate.py, predict.py, monitor.py
├── app/                      Databricks App (Streamlit) + app.yaml
├── config/                   mapa_colunas.yaml, features.yaml, quality_gate.yaml
├── scripts/                  cliente_inferencia.py, gerar_dados_sinteticos.py
├── tests/                    unitários + features/*.feature (pytest-bdd)
├── docs/                     architecture.md, model_card.md, monitoring_plan.md, problema_e_alvo.md, ...
├── reports/                  métricas e relatórios gerados (JSON/MD), decisoes_tecnicas.md
└── requirements.txt          gerado do uv.lock
```

```gherkin
# language: pt
Funcionalidade: Outra pessoa reproduz a solução
  Como avaliador
  Quero rodar o projeto seguindo o README
  Para confirmar que os resultados não dependem da máquina do autor

  Cenário: Pipeline inteiro com dois comandos
    Dado um workspace Databricks autenticado e a base no volume raw
    Quando eu rodar "databricks bundle deploy" e "databricks bundle run pipeline_completo"
    Então ingestão, qualidade, features, treino, gate, registro, deploy e inferência em lote executam em sequência

  @automatizado
  Cenário: CI a cada pull request
    Quando um PR for aberto
    Então o GitHub Actions roda ruff, pytest e os cenários pytest-bdd com dados sintéticos
    E o merge só acontece com CI verde

  @automatizado
  Cenário: Números do README vêm dos relatórios
    Então as tabelas de métricas do README são geradas a partir de reports/*.json
    E um teste falha se o README divergir do JSON

  Cenário: Execução determinística
    Então seeds fixas, versões de pacotes travadas e versão Delta dos dados garantem o mesmo resultado ao reexecutar
```

---

### F16. Documentação, relatório técnico e apresentação

- **Critério:** Impacto e comunicação (10%) e todos os demais. **Entregável 09.**
- **Ferramentas:** Markdown, Mermaid, python-pptx/PowerPoint, exportação PDF.
- **Evidência:** README, pasta `docs/`, `reports/decisoes_tecnicas.md`, PDF da apresentação.

```gherkin
# language: pt
Funcionalidade: Avaliador encontra cada prova em segundos
  Como avaliador
  Quero um mapa de onde está cada requisito
  Para não precisar procurar evidência

  Cenário: README como índice de evidências
    Então o README tem a tabela "Requisito → onde está a prova" cobrindo os 10 requisitos e os 10 entregáveis

  Cenário: Log de decisões técnicas
    Então cada decisão relevante (alvo, split, métrica, threshold, modelo, gate, deploy) aparece como D1..Dn com problema, alternativas, decisão e evidência

  Cenário: Apresentação objetiva
    Então o PDF cobre problema, arquitetura, escolhas técnicas, avaliação, deploy, riscos e próximos passos, sem jargão desnecessário
```

---

### F17. Vídeo demonstrativo (até 5 minutos)

- **Critério:** Impacto e comunicação (10%) e prova de Deploy (25%). **Entregável 10.**
- **Ferramentas:** roteiro em Markdown, voz do Windows para cronometrar, faster-whisper (timestamps por palavra), Playwright ou ffmpeg para gravar telas, ffmpeg para montar.
- **Evidência:** MP4 com até 5:00, publicado na release do GitHub e linkado no TXT.

Fluxo combinado: **eu escrevo o roteiro → você grava a voz → eu gravo as telas, sincronizo com a sua fala e monto o vídeo.**
Toda a produção acontece aqui no Claude Code, como na Fase 4 (lá a voz foi
cortada por frases com script próprio): sem editor externo nem serviço pago.
Os scripts de gravação e montagem ficam em `scripts/video/`, então o vídeo pode
ser remontado se alguma fala for regravada.

```gherkin
# language: pt
Funcionalidade: Vídeo que prova o pipeline funcionando no Databricks
  Como avaliador
  Quero ver pipeline, experimentos, modelo registrado e inferência no ambiente implantado
  Para confirmar que o deploy é real

  Cenário: Roteiro com tempo controlado
    Quando eu escrever reports/roteiro_video.md
    Então cada cena tem a fala, o que aparece na tela e a duração alvo
    E a duração medida com a voz pt-BR do Windows fica abaixo de 4:45

  Cenário: Gravação da voz
    Dado o roteiro aprovado por você
    Quando você gravar a narração e me enviar o arquivo
    Então eu transcrevo com timestamps, corto pausas e erros e separo a fala por cena

  Cenário: Gravação das telas
    Dado o seu login no Databricks feito por você no navegador de gravação
    Quando eu gravar cada cena em 1920x1080
    Então aparecem: job do pipeline executando, comparação de runs no MLflow, modelo no Unity Catalog com aliases, quality gate, endpoint pronto, inferência válida e inválida no App e o dashboard de monitoramento

  Cenário: Montagem sincronizada
    Quando eu montar o vídeo com ffmpeg
    Então cada trecho de tela acompanha a fala correspondente, com destaques e legendas
    E o áudio é normalizado e o arquivo final tem no máximo 5:00 verificado por ffprobe

  Cenário: Pessoa do grupo no vídeo
    Dado que o enunciado pede pelo menos uma pessoa do grupo
    Então o vídeo tem a sua voz do início ao fim
    E um trecho curto de webcam na abertura, se você topar gravar
```

---

### F18. Entrega

- **Critério:** todos. **Entregáveis obrigatórios (arquivo TXT).**
- **Evidência:** `entregavel/LEIA-ME.txt` e pacote final.

```gherkin
# language: pt
Funcionalidade: Pacote de entrega completo e sem segredos
  Como aluno
  Quero que o avaliador encontre os 10 entregáveis a partir de um único TXT
  Para não perder ponto por evidência faltando

  Cenário: TXT com links e evidências
    Então o TXT lista os 10 itens (repositório, pipeline, MLflow, modelo registrado, gate, deploy, cliente, monitoramento, relatório, vídeo) com link e onde olhar

  @automatizado
  Cenário: Nenhuma credencial na entrega
    Quando eu varrer o TXT e o repositório com gitleaks
    Então nenhum token, senha ou chave é encontrado

  Cenário: Repositório público só com a sua autorização
    Dado o repositório privado durante o desenvolvimento
    Quando tudo estiver pronto
    Então eu peço sua confirmação antes de torná-lo público e publicar a release com vídeo e PDF
```

---

## 6. O que vamos fazer além do mínimo (para buscar nota máxima)

| Extra | Critério que fortalece |
|---|---|
| Prova numérica de que prever o ano corrente é trivial (reconstrução do INDE) | Problema e validação |
| Validação out-of-time + grupos por RA + métricas em estudantes não vistos | Problema e validação |
| Três baselines, incluindo uma regra de negócio de persistência | Modelagem |
| IC por bootstrap pareado e gate baseado no IC, não só na média | Modelagem e MLOps |
| Threshold por custo com análise de sensibilidade e recall@K pela capacidade da ONG | Modelagem e impacto |
| Calibração e faixas de risco | Modelagem e uso responsável |
| Explicação SHAP devolvida pelo próprio endpoint | Deploy e impacto |
| Gate como código, congelado por commit e tag, com demonstração de reprovação | MLOps e registro |
| Aliases champion/challenger, linhagem no UC e demonstração de rollback | Registro e deploy |
| Deploy duplo: endpoint REST e job em lote | Deploy |
| App dentro do Databricks + script cliente + curl | Consumo |
| Cenários BDD executáveis (pytest-bdd) e CI no GitHub Actions | MLOps |
| Asset Bundle: pipeline inteiro reproduzido com dois comandos | Reprodutibilidade |
| Drift simulado que dispara alerta de verdade | Monitoramento |
| Números do README gerados de JSON com teste de consistência | Reprodutibilidade |
| Model card, LGPD/ECA, usos proibidos | Uso responsável |
| Log de decisões técnicas D1..Dn | Comunicação |

---

## 7. Ordem de execução

A estratégia é **esqueleto ponta a ponta primeiro**: colocar um modelo simples
registrado e servido no endpoint logo no início, para tirar o risco do item de
maior peso (deploy, 25%), e só depois sofisticar a modelagem.

| Marco | Conteúdo | Funcionalidades | Pronto quando |
|---|---|---|---|
| M0 | Ambiente, repositório, matriz de capacidades | F0 | matriz preenchida e CI rodando |
| M1 | Ingestão, qualidade, EDA, escolha do alvo | F1, F2, F3 | D1 registrada com números |
| M2 | Esqueleto ponta a ponta com baseline B2 até o endpoint | F4, F9, F11 (versão mínima) | uma inferência real pelo endpoint |
| M3 | Gate congelado, modelagem completa, análise de erros | F5, F6, F7, F8, F10 | champion aprovado pelo gate |
| M4 | App, cliente, lote, monitoramento, governança | F11, F12, F13, F14 | drift simulado dispara alerta |
| M5 | Bundle, testes BDD, README, docs, apresentação | F15, F16 | clone limpo reproduz tudo |
| M6 | Roteiro, sua gravação, montagem do vídeo | F17 | MP4 com até 5:00 |
| M7 | TXT, revisão final, repositório público | F18 | entrega enviada |

As datas entram aqui quando soubermos o prazo de entrega.

---

## 8. Riscos e planos B

| Risco | Impacto | Mitigação |
|---|---|---|
| Free Edition não expõe Model Serving para modelo próprio | alto (25% da nota) | testar no M0; plano B documentado (API local + lote) sem alegar endpoint |
| Cota diária do Free Edition estourada (o workspace desliga até o dia seguinte) | médio | treinar localmente o que for pesado, jobs pequenos, endpoint com scale-to-zero, agendamentos pausados após a demonstração |
| Saída para internet restrita no serverless (PyPI) | médio | usar o que já vem no runtime; plano com HistGradientBoosting |
| Alvo com poucos positivos ou definição mudando entre anos | alto | critérios objetivos da F1, H2/H3 e priorização não preditiva |
| Poucos dados (uma ou duas transições) | médio | modelos simples, regularização, IC por bootstrap, tuning com orçamento pequeno |
| App para após 24h | baixo | reiniciar antes da gravação; documentado no README |
| Vazamento sutil via colunas derivadas | alto | auditoria por coluna + teste automatizado |
| Dados pessoais vazarem para o repositório ou vídeo | alto | gitleaks, .gitignore, dados sintéticos nas demos |

Limites oficiais do Free Edition relevantes ao plano (doc da Databricks):
somente computação serverless; limite de endpoints ativos de Model Serving, sem
GPU e sem inferência em lote via serving; até 3 Apps, cada um parando após 24h;
até 5 tarefas de job simultâneas; um SQL warehouse 2X-Small; internet de saída
restrita a domínios confiáveis; estourar a cota desliga a computação pelo resto
do dia. O documento não fala de Lakehouse Monitoring, inference tables nem
Asset Bundles, por isso esses itens são testados no M0.
Fonte: https://docs.databricks.com/aws/en/getting-started/free-edition-limitations

---

## 9. Definição de pronto global

- Todos os cenários deste documento passam (os `@automatizado` no CI).
- Toda decisão relevante está em D1..Dn com evidência numérica.
- Todo número citado no README, nos slides e no vídeo vem de um JSON gerado.
- Nenhum segredo ou dado pessoal no repositório, no TXT, no App ou no vídeo.
- O avaliador chega a qualquer evidência a partir do TXT em até dois cliques.

---

## 10. O que depende de você

1. ~~Base de dados e dicionário~~: feito em 11/12/2026 a partir do link do
   GitHub da FIAP na página 9 do PDF (base, dicionário antigo e os dois
   documentos "PEDE: Pontos importantes").
2. **Prazo de entrega** e forma de envio.
3. **Conta no Databricks Free Edition** (o cadastro é seu) e o login do CLI, que
   é um clique no navegador quando eu rodar `databricks auth login`.
4. Confirmar se o grupo é só você (como na Fase 4).
5. Materiais extras da fase, se existirem: aulas de Databricks, orientações dos
   professores, FAQ ou avisos sobre a versão da base.
6. Na reta final: aprovar o roteiro, gravar a voz e, se topar, um trecho curto
   de webcam para a abertura.
