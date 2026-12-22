# Decisões técnicas

Formato: problema, alternativas, decisão e evidência. Números de
`reports/analise_alvo.json`.

## D1. Alvo: Pedra Quartzo no ano seguinte

- **Problema:** o enunciado pede um alvo observável, bem definido e com exemplos suficientes, e sugere investigar o Ponto de Virada.
- **Alternativas:** H1a Quartzo em t+1; H1b queda de Pedra; H1c Quartzo ou queda; H2 Ponto de Virada em t+1; H3 INDE em t+1 (regressão).
- **Decisão:** H1a, `alvo_quartzo_t1`.
- **Evidência:**
  - 123 positivos no treino e 100 no teste; o critério fixado antes da medição era 100 e 40.
  - Cortes fixos de Pedra (6, 7 e 8) nos três anos-alvo.
  - H2 sem nenhum rótulo em 2023, 2024 e 2025.
  - H1b dominada por regressão à média: 91 das 247 quedas de 2024→2025 vieram de Topázio.
  - A regra de persistência tem recall de só 25% a 33%, então há espaço real para um modelo.

## D2. Ligação 2024→2025 por chave determinística

- **Problema:** os RAs foram renumerados em 2025. Só 6,3% dos 621 RAs coincidentes têm o mesmo ano de nascimento.
- **Alternativas:**
  - ignorar 2025;
  - ligar pelo RA, o que juntaria estudantes diferentes;
  - ligação probabilística;
  - chave determinística com pares únicos.
- **Decisão:** chave data de nascimento + gênero + INDE 2024 (a aba 2025 traz o INDE 2024 de cada estudante), aceitando só pares únicos dos dois lados.
- **Evidência:**
  - 752 de 754 ligados.
  - Ano de ingresso, que não está na chave, confere em 99,7%.
  - Pedra 2024 confere em 100%.
  - Nenhuma fase regride.

## D3. População: estudantes em fase escolar com ligação consistente

- **Problema:** universitários e formados têm outra fórmula de INDE; há pares com cadastro divergente.
- **Decisão:** fase equivalente de 0 a 7 em t, INDE presente em t, Pedra presente em t+1, e ano de nascimento e gênero iguais entre t e t+1.
- **Evidência:** funil de 2.117 para 1.980 pares; 20 pares descartados por cadastro divergente.

## D4. Validação fora do tempo com folds agrupados por estudante

- **Problema:** evitar resultado otimista e respeitar a estrutura temporal e por estudante.
- **Alternativas:** split aleatório; k-fold simples; split temporal.
- **Decisão:**
  - treino em 2022→2023 e 2023→2024;
  - teste único em 2024→2025;
  - `StratifiedGroupKFold` por estudante dentro do treino.
- **Evidência:** o teste em 2025 tem prevalência maior (13,3%) e queda média de 0,22 no INDE, o que permite medir a generalização para um ano que mudou.

## D5. Fase harmonizada na estrutura 2022 a 2024

- **Problema:** as fases foram renumeradas em 2025 (por exemplo, a Fase 1 de 2024 virou Fase 2).
- **Decisão:** converter a fase de 2025 para a estrutura antiga pelo mapa oficial do documento PEDE 2025 (`FASE_2025_PARA_ANTIGA` em `src/passos_magicos/data.py`).
- **Evidência:** nenhuma fase regride nos 752 pares de 2024→2025 depois da conversão.

## D6. Lógica de dados em pandas, compartilhada entre local, Databricks e serving

- **Problema:** a mesma transformação precisa rodar no desenvolvimento local, nos notebooks do Databricks e na inferência, sem divergência entre treino e produção.
- **Alternativas:**
  - reescrever tudo em PySpark;
  - manter duas implementações (Spark e pandas);
  - uma implementação em pandas, com Spark só para leitura e gravação Delta.
- **Decisão:** uma implementação em pandas no pacote `passos_magicos`. O Spark lê e grava as tabelas Delta.
- **Evidência:** a base inteira tem 4.092 linhas (estudante-ano), então pandas cabe com folga no serverless. Os mesmos testes cobrem os três caminhos.

## D7. Conjunto de features e exclusões

- **Problema:** escolher entradas disponíveis no momento da previsão e estáveis entre anos.
- **Decisão:** 21 features do ano t (`config/features.yaml`, versão 1). Ficaram fora:
  - `n_avaliacoes`;
  - gênero (usado só na auditoria);
  - ano;
  - identificadores;
  - campos que só existem em 2022.

  A instituição entra apenas como `escola_publica`.
- **Evidência:**
  - `n_avaliacoes` mudou de estrutura: 2 a 4 em 2022 e 2023; 127 zeros em 2024; 6 para os 1.032 alunos com valor em 2025. Seria drift disfarçado de sinal.
  - As categorias de instituição passam de 3 (2022) para até 8 nos anos seguintes; a distinção pública ou não é a única estável.
  - A cobertura de `inde_ano_anterior` é de 35,1% no treino e 66,2% no teste. Por isso, a modelagem fará uma ablação com e sem as features de histórico.

## D8. Política de qualidade: quarentena para erro crítico, correção só determinística

- **Problema:** decidir o que bloquear, o que corrigir e o que apenas registrar.
- **Decisão:**
  - violação de tipo, chave, domínio ou faixa vai para a quarentena, e o pipeline para se ela passar de 5%;
  - valores até 0,01 acima de 10 são limitados a 10;
  - divergências de fórmula são registradas sem alterar o dado oficial.
- **Evidência:**
  - 0 linhas em quarentena;
  - 122 IAA (2024) e 26 IPV (2023) limitados;
  - 47 INDE de 2023 divergentes da fórmula, mantidos;
  - IAN 100% coerente com a regra da defasagem.

## D9. Quality gate congelado antes do treino, com regra de promoção explícita

- **Problema:** o enunciado exige critérios definidos previamente e proíbe escolher o modelo de maior resultado por conveniência.
- **Alternativas:**
  - limites absolutos fixos, como os da proposta inicial (recall de pelo menos 0,70);
  - limites relativos à prevalência;
  - só comparar candidato e baseline.
- **Decisão:** `config/quality_gate.yaml` versão 1, commitado com a tag `gate-v1` antes de qualquer run de treino.
  - Sete critérios absolutos (A1 a A7), com limites relativos à prevalência do teste.
  - Um critério de superioridade (S1) com IC pareado.
  - Política de promoção: candidato com superioridade, senão a regressão logística, senão nenhum.
- **Evidência:**
  - A prevalência real (10,0% no treino e 13,3% no teste) só ficou conhecida depois da EDA; limites relativos evitam um gate trivial ou impossível.
  - Com 100 positivos no teste, um ganho só conta se o IC pareado for positivo.
  - O caminho de fallback garante que, sem ganho estatístico, vai para produção o modelo mais simples que passa nos critérios absolutos.
  - Nove testes cobrem aprovação, fallback, reprovação total, métrica ausente e limites exatos (`tests/test_gate.py`).

## D10. Versões locais travadas nas do Databricks serverless

- **Problema:** o modelo é serializado com scikit-learn. Treinar numa versão e servir em outra pode quebrar a leitura ou mudar resultados.
- **Alternativas:**
  - usar as versões mais novas localmente (scikit-learn 1.10);
  - instalar versões novas no Databricks;
  - travar o ambiente local no ambiente serverless versão 4.
- **Decisão:** travar no `pyproject.toml` as versões medidas no job de capacidades: scikit-learn 1.6.1, pandas 2.2.3, numpy 2.1.3, pyarrow 19.0.1, MLflow 2.22.0, lightgbm 4.7.0, openpyxl 3.1.5 e pyyaml 6.0.2, com Python 3.12.
- **Evidência:**
  - job `f0-teste-capacidades` (`docs/ambiente_databricks.md`);
  - depois da troca, `reports/analise_alvo.json` e `reports/qualidade_dados.json` foram regenerados idênticos, byte a byte, e os 54 testes passam.

## D11. Contrato de entrada legível, validado em duas camadas

- **Problema:** outro sistema precisa enviar dados de um estudante e receber uma resposta interpretável, com tratamento claro de entrada inválida.
- **Alternativas:**
  - expor as 21 features internas;
  - expor um contrato em termos da ONG (fase, Pedra como texto, indicadores) e calcular as features no próprio modelo.
- **Decisão:** contrato com 19 campos (`CONTRATO_ENTRADA` em `predict.py`), 12 obrigatórios. A validação acontece em duas camadas:
  - a assinatura do MLflow barra tipo errado ou campo obrigatório ausente (HTTP 400);
  - o wrapper valida faixas e domínios e devolve erro por registro (HTTP 200), sem derrubar o resto do lote.

  As features são calculadas pela mesma lógica do treino.
- **Evidência:** 16 testes em `tests/test_predict.py`. Um deles prova que as features calculadas pelo contrato são idênticas às do pipeline de treino.

## D12. Explicação por substituição pelo perfil típico, sem dependência extra no serving

- **Problema:** cada previsão precisa dizer o que pesou, para a equipe não receber só um número.
- **Alternativas:**
  - SHAP (não vem no ambiente serverless e pesa no endpoint);
  - coeficientes (só servem para modelo linear);
  - substituição de cada feature pela mediana do treino.
- **Decisão:** substituição pela mediana, agnóstica ao modelo. O efeito de cada feature é quanto a probabilidade cai quando ela volta ao valor típico. O endpoint devolve os 3 maiores efeitos, descritos como associações do modelo, não como causas.
- **Evidência:** `fatores_que_aumentam_risco` em `predict.py`; a referência é a mediana do treino, gravada nos metadados do modelo.

## D13. Esqueleto ponta a ponta antes da modelagem completa, sem tocar no teste

- **Problema:** deploy e consumo valem 25% e dependem de recursos do Free Edition que só se confirmam na prática.
- **Decisão:** antes da comparação de modelos, publicar a regressão logística treinada só com o treino. Isso inclui registro no Unity Catalog (versão 1, `gate_status = nao_avaliado`, sem alias de produção), endpoint de serving e cliente.
- **Evidência:**
  - o teste fora do tempo não é lido no modo `esqueleto` de `pipelines/04_treinar.py`;
  - o run registra a tag `teste_fora_do_tempo_avaliado = nao`.

## D14. Pipeline como Asset Bundle com scripts Python e pacote wheel

- **Problema:** reproduzir o pipeline sem passos manuais na interface.
- **Alternativas:**
  - notebooks rodados à mão;
  - jobs criados pela interface;
  - Asset Bundle versionado.
- **Decisão:** `databricks.yml` declara os jobs `pipeline_dados` (bronze → silver → gold) e `treino_esqueleto`.
  - As tarefas são scripts em `pipelines/` que importam o pacote do projeto, empacotado como wheel no próprio deploy.
  - A raiz do bundle fica em `/Workspace/Shared/passos-magicos` para não expor o e-mail do autor nos caminhos. O workspace Free Edition tem um único usuário.
- **Evidência:** `bundle deploy` criou os 2 jobs. O `pipeline_dados` rodou em 149 s com os mesmos números do processamento local (4.092 linhas na silver, 1.980 pares, 123 e 100 positivos).

## D15. Gate v2: o critério de estabilidade passa a medir o modelo, não o sorteio dos folds

- **Problema:** no esqueleto (só treino), a regressão logística teve desvio de PR-AUC entre folds de 0,131, acima do limite de 0,08 do A6 do gate v1. Foi preciso saber se isso era instabilidade do modelo ou ruído da avaliação.
- **Medição, só com o treino** (`scripts/analise_ruido_folds.py` → `reports/ruido_folds.json`):
  - mantendo fixas as previsões fora da amostra e sorteando 200 vezes os 5 folds, o desvio entre folds fica em 0,095 na mediana (p10 0,054; p90 0,138), sem nenhuma variação de modelo;
  - só 36,5% dos sorteios passariam no limite de 0,08;
  - com cerca de 25 positivos por fold, o A6 v1 media a sorte do sorteio;
  - o ruído da PR-AUC média dos 5 folds é de 0,011.
- **Alternativas:**
  - manter o v1, com nenhum modelo promovido por acaso e sem versão validada para a entrega;
  - aumentar o limite do mesmo critério;
  - medir a estabilidade da média.
- **Decisão (com aprovação do autor):** gate v2 com tag `gate-v2`, commitado antes do run oficial.
  - Só o A6 mudou: o desvio padrão da PR-AUC média entre 5 repetições da validação cruzada agrupada (sementes 0 a 4), com o modelo re-treinado em cada repetição, deve ser de no máximo 0,03, cerca de 3 vezes o ruído medido da média.
  - Todos os outros critérios e a política de promoção continuam iguais.
- **Evidência:**
  - o teste fora do tempo não tinha sido lido por nenhum código quando a mudança foi feita;
  - a única informação usada foi o treino.

## D16. Run oficial: nenhuma versão promovida; endpoint em modo sombra

- **Problema:** no run oficial (`1c6440b21227437c9403eb7ca9601a29`, gate v2), a regressão logística foi a melhor no teste (PR-AUC 0,582), mas reprovou em A2 (recall 0,52 contra 0,60) e A5 (recall nas meninas 0,455 contra 0,50). O candidato Random Forest reprovou em A2, A5 e S1 (ganho de -0,055, com IC todo negativo).
- **Alternativas:**
  - mudar os critérios e reavaliar no mesmo teste;
  - promover por exceção;
  - manter a reprovação.
- **Decisão (com aprovação do autor):** manter a reprovação. Nenhum alias `champion`.
  - A versão 1 é o mesmo modelo da B2 avaliada: mesma versão Delta, threshold 0,223932 e PR-AUC de validação 0,444036, conferidos por `scripts/modo_sombra.py`.
  - Ela continua no endpoint em modo sombra, com alias `sombra`, tags `gate_status = reprovado` e `modo = sombra`, e o endpoint marcado como `status = sombra-nao-aprovado-pelo-gate`.
- **Evidência:** `docs/avaliacao_e_gate.md` e `reports/relatorio_oficial.json`. O enunciado pede "justificativa para promover ou rejeitar a versão candidata" e proíbe promover por conveniência.

## D17. Gate v3 pré-registrado para a próxima avaliação independente

- **Problema:** o threshold de menor custo e o recall mínimo do A2 eram incoerentes. Isso já aparecia no treino (recall fora da amostra de 0,53 no esqueleto) e só foi percebido depois do teste.
- **Decisão:** registrar agora, sem aplicar a nenhum resultado existente, o gate v3 (`docs/quality_gate_v3_proposta.yaml`), válido só para a transição 2025→2026:
  - threshold de menor custo com recall mínimo de 0,65 fora da amostra;
  - pré-checagem de A2 e A5 no treino antes do run oficial;
  - treino com as três transições disponíveis.
- **Evidência:** o arquivo não é lido pelo código atual; o teste 2024→2025 não será usado para promover nenhuma versão.

## D18. Log de inferências próprio (plano B do Free Edition)

- **Problema:** monitorar exige registrar entradas, saídas e latência de cada chamada. As inference tables do Model Serving não estão disponíveis no Free Edition ("not currently supported for this endpoint type", em `scripts/ativar_log_endpoint.py`).
- **Decisão:** tabela `pm_monitor.log_inferencias`, com uma linha por registro enviado.
  - O lote grava direto pelo Spark.
  - App e cliente gravam por `INSERT` parametrizado no SQL warehouse (`log_inferencias.montar_insert`); nenhum valor é concatenado no SQL.
  - O RA não entra no log.
- **Evidência:**
  - 1.062 linhas do lote na primeira execução;
  - as três origens gravando na mesma tabela (`reports/operacao.json`): lote com 1.062 registros, App com 6 chamadas (3 registros recusados) e cliente com 9 chamadas e 11 registros (6 recusados);
  - teste de que um texto malicioso vira parâmetro e nunca SQL (`tests/test_monitor.py`).

## D19. App no Databricks Apps, sem depender do pacote, com menor privilégio

- **Problema:** o enunciado pede um cliente ou interface leve que consuma a previsão e a explique, sem apresentá-la como decisão.
- **Decisão:** App Streamlit declarado no bundle, com os recursos endpoint (CAN_QUERY) e SQL warehouse (CAN_USE).
  - Ele lê o contrato de `app/contrato.json`, gerado do código e verificado por teste.
  - Mostra sempre o status do gate.
  - No lote, exibe só agregados, com supressão de grupos menores que 5.
  - O service principal só tem SELECT nas tabelas de previsão e monitoramento e MODIFY no log.
- **Evidência:**
  - `bundle run radar_app` iniciou o App com a compute ACTIVE e o deploy SUCCEEDED; os 9 comandos de permissão do `scripts/conceder_permissoes_app.py` foram aplicados;
  - teste no navegador, depois do consentimento OAuth do usuário: os 3 perfis sintéticos receberam previsão, o IDA 15 recebeu erro por registro (HTTP 200) e o texto em campo numérico foi barrado pela assinatura (HTTP 400); as abas de lote e monitoramento leram as tabelas, e cada chamada entrou no log com `origem = app`.

## D20. Monitoramento por PSI com faixa de ausentes e drift simulado como prova

- **Problema:** detectar quando os dados ou as previsões mudam o bastante para não confiar no modelo, e provar que o alerta funciona.
- **Decisão:**
  - PSI por feature contra o treino, com faixa própria para ausentes e KS como apoio;
  - PSI das probabilidades e variação da proporção acima do limiar;
  - limites em `config/monitoramento.yaml`;
  - um cenário sintético deslocado (IDA -2,0, IEG -1,5, IPV -1,0, com INDE e Pedra recalculados) em toda execução;
  - job agendado e pausado por causa da cota.
- **Evidência (`reports/operacao.json`):**
  - drift real com 8 features em ação. O IPP tem PSI 4,18 só por cobertura (45% de ausentes para 0%, com a média estável); IPS, IAA, notas e IPV mudaram de valor.
  - A proporção acima do limiar subiu de 13,5% para 25,1%.
  - O drift simulado disparou 19 alertas, com a proporção acima do limiar em 43,6%.

## D21. Reprodutibilidade verificável: cenários BDD, CI com gitleaks e README gerado dos relatórios

- **Problema:** o enunciado pede código organizado no GitHub, instruções de execução e nenhum segredo ou dado pessoal no repositório. O avaliador precisa conferir isso sem depender da máquina do autor.
- **Alternativas:**
  - só os testes unitários, sem critérios de aceite legíveis;
  - a gitleaks-action, que desde a v2 tem licença comercial própria;
  - pre-commit obrigatório, que depende de cada máquina;
  - README com números escritos à mão.
- **Decisão:**
  - cenários BDD em português (pytest-bdd, `tests/features/`), ligados às mesmas funções do pacote e rodando só com dados sintéticos;
  - CI no GitHub Actions a cada push e pull request: ruff, pytest, conferência do README e a CLI do gitleaks (licença MIT), baixada da release oficial com o hash conferido, em todo o histórico;
  - regras extras no gitleaks para endereço de workspace, URL de App e token da Databricks;
  - tabelas numéricas do README geradas de `reports/*.json` por `scripts/gerar_readme.py`; o CI e um cenário BDD falham se o README divergir;
  - `scripts/databricks/preparar_workspace.py` cria, sem duplicar, o que o bundle não declara (schemas, volume com a base e experimento).
- **Evidência:**
  - 128 testes passando localmente, dos quais 35 são cenários BDD;
  - `preparar_workspace.py` rodado no workspace atual: tudo já existia e nada foi alterado;
  - o CI roda a cada push e pull request; os mesmos passos também passaram em um clone limpo, com o ambiente instalado do zero.
