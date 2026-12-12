# Plano de monitoramento e governança

Requisito 9, entregável 08.
- **Limites:** `config/monitoramento.yaml`.
- **Código:** `src/passos_magicos/monitor.py`, `pipelines/06_inferencia_lote.py` e `pipelines/07_monitoramento.py`.
- **Números da primeira execução:** `reports/operacao.json`, exportado das tabelas Delta por `scripts/exportar_evidencias.py`.

## 1. O que roda e onde fica

| Peça | Onde | Frequência |
|---|---|---|
| Inferência em lote do último ano com a versão do alias `sombra` | job `operacao_sombra`, tarefa `inferencia_lote` → `pm_gold.previsoes_lote` | agendado toda segunda às 7h (America/Sao_Paulo); **pausado** para poupar a cota do Free Edition e rodado sob demanda |
| Monitoramento de drift, previsões e operação | mesmo job, tarefa `monitoramento` → `pm_monitor.metricas_drift`, `pm_monitor.alertas`, `pm_monitor.monitoramento_execucoes` | logo depois do lote |
| Log de cada chamada ao modelo | `pm_monitor.log_inferencias`, gravado pelo lote, pelo App e pelo cliente | a cada chamada |
| Qualidade da entrada do pipeline | `pm_monitor.qualidade_execucoes` e `qualidade_regras` (job `pipeline_dados`) | a cada carga da base |

O Free Edition não oferece inference tables no Model Serving: a tentativa retornou
"not currently supported for this endpoint type". Por isso, o log é gravado pelo App,
pelo cliente e pelo lote (D18).

## 2. Métricas e limites

| Dimensão | Métrica | Alerta | Ação |
|---|---|---|---|
| Drift de entrada | PSI por feature contra o treino (10 faixas por quantis da referência e uma faixa para ausentes); KS como apoio | PSI de 0,10 a 0,25 | PSI acima de 0,25: reavaliar antes de usar as previsões |
| Drift das previsões | PSI das probabilidades do lote contra as do treino | 0,10 | 0,25 |
| Drift das previsões | variação da proporção acima do limiar | mais de 10 pontos percentuais | investigar e recalibrar |
| Qualidade da entrada | proporção de registros recusados pela validação do contrato | acima de 5% | revisar a origem dos dados |
| Qualidade da base | quarentena da camada silver | acima de 5% | o pipeline para sozinho (`QuarentenaExcedida`) |
| Operação | taxa de erro HTTP; latência p95 do endpoint | acima de 1%; acima de 2 s | revisar endpoint e cota |
| Desempenho com rótulo | PR-AUC e recall realizados, quando chegar o PEDE do ano seguinte | queda acima de 0,05 contra o teste fora do tempo | retreinar e passar pelo gate |

**Por que a ausência entra no PSI:** mudar a proporção de valores ausentes também
muda o que o modelo recebe, porque a imputação usa a mediana do treino. Um PSI alto
com a média estável indica mudança de cobertura, não de valor.

## 3. Primeira execução (12/12/2026, lote 2025 contra o treino 2022 a 2024)

### Lote em modo sombra

Versão 1 (alias `sombra`, gate reprovado), aplicada a 1.062 estudantes, sem nenhum erro
de validação:

| Faixa | Estudantes | Probabilidade média |
|---|---|---|
| Baixa | 643 | 0,024 |
| Média | 153 | 0,156 |
| Alta | 266 | 0,556 |

### Drift real

- **8 features em ação e 8 em alerta.**
- **Previsões:** PSI das probabilidades de 0,298 (ação). A proporção acima do limiar foi de 13,5% no treino para 25,1% no lote (+11,5 pontos, alerta).

| Feature | PSI | Média no treino | Média em 2025 | Ausentes no treino | Ausentes em 2025 | Leitura |
|---|---|---|---|---|---|---|
| IPP | 4,178 | 7,62 | 7,64 | 45,0% | 0% | só cobertura: o IPP não existe em 2022 |
| INDE do ano anterior | 0,631 | 7,39 | 7,60 | 64,9% | 29,0% | cobertura maior do histórico |
| Variação do INDE | 0,588 | -0,03 | -0,21 | 64,9% | 29,0% | cobertura e queda média do INDE |
| IPS | 0,550 | 5,93 | 6,77 | 0% | 0% | mudança real de valor (+0,84) |
| Português | 0,390 | 6,91 | 6,08 | 0% | 2,8% | mudança real (-0,83) |
| IPV | 0,321 | 7,80 | 7,41 | 0% | 0% | mudança real (-0,39) |
| IAA | 0,313 | 7,67 | 8,65 | 0% | 0% | mudança real (+0,97) |
| Matemática | 0,299 | 6,37 | 5,67 | 0% | 2,8% | mudança real (-0,70) |
| Fase equivalente | 0,247 | 1,81 | 2,75 | 0% | 0% | alerta: população em fases maiores após a reestruturação de 2025 |
| IDA | 0,203 | 6,68 | 5,98 | 0% | 0% | alerta (-0,70) |

**Leitura.** 2025 é diferente do período de treino:
- a reestruturação de fases mudou a população;
- as notas e o IDA caíram;
- a autoavaliação e o psicossocial subiram;
- a cobertura do histórico e do IPP aumentou.

Isso confirma que as previsões da versão atual não devem ser usadas operacionalmente
(D16) e que o próximo modelo precisa incluir a transição 2024→2025 no treino, como
prevê o gate v3.

### Drift simulado

O lote com IDA -2,0, IEG -1,5 e IPV -1,0 teve o INDE, a variação e a Pedra
recalculados pela fórmula oficial. **Resultado: os alertas dispararam como esperado.**
- 12 features em ação, incluindo as três deslocadas e o INDE;
- PSI das probabilidades de 0,636;
- proporção acima do limiar de 43,6% (+30,1 pontos).

Ao todo, a execução gravou 37 alertas em `pm_monitor.alertas`: 18 do cenário real (9 de ação e 9 de alerta) e 19 do simulado (13 de ação e 6 de alerta).

### Operação

- 1 chamada registrada (o lote), com 1.062 registros, nenhum erro e 273 ms para o lote inteiro.
- As chamadas do App e do cliente entram na mesma tabela, com `origem = app` ou `cliente`.

## 4. Rótulo com atraso

O rótulo de um ciclo só existe quando sai o PEDE do ano seguinte. O procedimento é:
1. guardar `pm_gold.previsoes_lote` com a versão, a data e o RA (tabela interna);
2. quando a base PEDE 2026 chegar, rodar o pipeline de dados, ligar 2025→2026 e juntar com as previsões guardadas;
3. calcular PR-AUC, recall no limiar e recall por segmento realizados, e comparar com o teste fora do tempo (0,582 e 0,52);
4. a transição 2025→2026 é também a avaliação independente do gate v3.

## 5. Política de retreino e promoção

**Gatilhos:**
- nova base anual;
- PSI de ação em features de maior importância (INDE, IPV, IEG, IPP, IPS);
- queda de desempenho realizado acima de 0,05;
- mudança metodológica anunciada pela ONG, como a de 2025.

**Procedimento:**
1. rodar `pipeline_dados`;
2. pré-checar A2 e A5 no treino;
3. rodar o treino oficial com o gate pré-registrado;
4. promover para `champion` só se aprovado;
5. trocar o endpoint com `scripts/deploy_endpoint.py --alias champion`.

**Rollback:** a mesma troca, para a versão anterior ou para o alias `sombra`.

## 6. Governança, segurança e privacidade

- **Dados de crianças e adolescentes** (LGPD, art. 14; ECA): finalidade restrita ao apoio pedagógico, sem decisão automatizada.
- **Minimização:**
  - nomes de estudantes e avaliadores não entram nem na bronze;
  - escola, data de nascimento e gênero não são entradas do modelo;
  - o RA fica só nas tabelas internas de pares e previsões, nunca no log, no App ou no repositório.
- **Menor privilégio:** o service principal do App só lê previsões, lote e monitoramento e só escreve no log (`scripts/conceder_permissoes_app.py`). Ele consulta o modelo pelo endpoint, com permissão CAN_QUERY.
- **Exposição no App:** só agregados, e grupos com menos de 5 estudantes aparecem como "<5".
- **Segredos:** autenticação OAuth do CLI e do App. Nenhum token ou endereço do workspace no repositório; `.gitignore` bloqueia dados e credenciais.
- **Transparência:**
  - o status do gate aparece no App, nas tags da versão, nas tags do endpoint e em cada previsão do lote;
  - toda resposta traz o aviso de uso responsável.
- **Equidade:** o recall por segmento é critério do gate (A5) e foi um dos motivos da reprovação. A diferença entre meninas e meninos (0,45 contra 0,57) precisa ser investigada antes de qualquer uso operacional.

## 7. Limitações do monitoramento

- O job está pausado; no Free Edition, rodar com frequência consome a cota diária.
- A referência é o treino inteiro (2022 a 2024), que mistura metodologias. Se o modelo for retreinado com 2024→2025, a referência muda junto.
- Sem inference tables, chamadas feitas direto ao endpoint por outros sistemas, fora do App e do cliente, não entram no log.
