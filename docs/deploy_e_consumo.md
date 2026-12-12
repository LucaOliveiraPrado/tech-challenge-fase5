# Deploy e consumo do modelo

Requisitos 7 e 8. Números de `reports/smoke_test_endpoint.json`, gerado por
`scripts/cliente_inferencia.py` contra o endpoint em execução.

## 1. O que está implantado

| Item | Valor |
|---|---|
| Endpoint | `radar-apoio-pedagogico` (Databricks Model Serving, CPU, tamanho Small, scale-to-zero) |
| Modelo servido | `workspace.pm_ml.risco_quartzo_t1`, versão 1 (Unity Catalog) |
| Status | **modo sombra** (D16): é a mesma regressão logística avaliada no run oficial, reprovada no quality gate v2 (A2 e A5). Tem alias `sombra` e nenhum `champion`; o endpoint está marcado como `status = sombra-nao-aprovado-pelo-gate`. Uso só demonstrativo, com previsões registradas para monitoramento |
| Como foi criado | `scripts/deploy_endpoint.py --versao 1` (SDK do Databricks); ficou pronto em 2 minutos |
| Como trocar a versão (inclusive rollback) | `scripts/deploy_endpoint.py --versao <n>` ou `--alias champion` |

## 2. Contrato

Entrada: dados de um estudante no fechamento do ano t, em termos da ONG. Os
campos estão em `CONTRATO_ENTRADA` (`src/passos_magicos/predict.py`).

- **Obrigatórios (12):** fase (0 a 9), idade, anos_no_programa, inde, pedra (texto), iaa, ieg, ips, ida, ipv, ian e defasagem (-8 a 5).
- **Opcionais (7):** escola_publica, ipp, mat, por, ing, inde_ano_anterior e pedra_ano_anterior.

Saída, um item por registro:

| Campo | Significado |
|---|---|
| `probabilidade_risco` | chance estimada de estar na Pedra Quartzo no ano seguinte |
| `faixa_risco` | `baixo` (abaixo da prevalência do treino), `medio` ou `alto` (no threshold ou acima) |
| `acima_do_limiar` | se a probabilidade passou do threshold escolhido por custo |
| `principais_fatores` | até 3 fatores que mais aumentam o risco em relação ao perfil típico do treino (associações do modelo, não causas) |
| `modelo` | identificação do modelo, da versão das features e do gate |
| `aviso` | lembrete de uso responsável: sinal de apoio, não decisão |
| `erro` | preenchido só quando o registro é inválido |

Chamada REST (qualquer sistema com um token do workspace):

```
curl -X POST "$DATABRICKS_HOST/serving-endpoints/radar-apoio-pedagogico/invocations" \
  -H "Authorization: Bearer $DATABRICKS_TOKEN" -H "Content-Type: application/json" \
  -d '{"dataframe_records": [{"fase": 3, "idade": 12, "anos_no_programa": 2,
       "inde": 6.4, "pedra": "Ágata", "iaa": 8.0, "ieg": 6.0, "ips": 6.5, "ida": 5.2,
       "ipv": 6.1, "ian": 5, "defasagem": -1}]}'
```

## 3. Teste do endpoint em execução

`uv run python scripts/cliente_inferencia.py --perfil passos-magicos`, executado
em 12/12/2026 com perfis sintéticos. Resultado: 9 de 9 casos conforme o
esperado; latência mediana de 259 ms e máxima de 320 ms (endpoint aquecido).

| Caso | HTTP | Resposta |
|---|---|---|
| Perfil intermediário | 200 | probabilidade 0,2952, faixa alta; fatores: IPV e IEG abaixo do típico |
| Perfil de risco alto | 200 | probabilidade 0,8329, faixa alta; fatores: IPV e IDA baixos |
| Perfil de risco baixo | 200 | probabilidade 0,0073, faixa baixa; nenhum fator se destaca |
| IDA = 15 (fora da faixa) | 200 | `erro`: "ida: 15 fora da faixa 0 a 10" |
| Pedra "Diamante" | 200 | `erro`: "pedra: 'Diamante' não é uma Pedra válida" |
| Texto em campo numérico | 400 | assinatura do MLflow: não converte "abc" para número |
| Campo obrigatório ausente | 400 | assinatura do MLflow: coluna obrigatória faltando |
| Lote com 2 válidos e 1 inválido | 200 | os válidos recebem previsão; o inválido recebe só o erro |
| Requisição vazia | 400 | assinatura do MLflow: sem registros |

Inteiros enviados no JSON (por exemplo, `"fase": 3`) são aceitos: o servidor
converte os tipos pelo esquema do modelo.

## 4. App de consumo (Databricks Apps)

O `radar-apoio-pedagogico` está declarado no bundle (`apps.radar_app`), com código em
`app/`. Ele usa os recursos do workspace: endpoint com CAN_QUERY e SQL warehouse com
CAN_USE. As abas são:

| Aba | O que mostra |
|---|---|
| Consultar um perfil | formulário com o contrato do endpoint e 3 perfis sintéticos; mostra probabilidade, faixa, os 3 fatores, o aviso e a latência; tem botões para testar entrada fora da faixa e texto em campo numérico |
| Lote 2025 (agregado) | distribuição das faixas e tabela por fase; grupos com menos de 5 estudantes aparecem como "<5" |
| Monitoramento | último resultado do job de drift e resumo das chamadas registradas |
| Uso responsável | o que a previsão é e o que não é |

Mais três pontos sobre o App:
- **Status sempre visível:** um aviso no topo informa que a versão está em modo sombra e não foi aprovada pelo gate.
- **Mesmo contrato do endpoint:** o App lê `app/contrato.json`, gerado do código; `tests/test_app.py` falha se divergir.
- **Menor privilégio:** o service principal do App só lê previsões, lote e monitoramento e só escreve no log (`scripts/conceder_permissoes_app.py`).

### Teste no navegador

No primeiro acesso, o Databricks pede o consentimento OAuth do usuário para o App
confirmar a identidade dele. Depois disso, o teste das abas deu (cada chamada está em
`reports/operacao.json`, campo `chamadas_app`):

| Ação no App | Resultado |
|---|---|
| Perfil sintético "Intermediário" | 29,5%, faixa alta, acima do limiar; primeira chamada em 33 s porque o endpoint estava em scale-to-zero |
| Perfil sintético "Atenção maior" | 88,5%, faixa alta, em 217 ms |
| Perfil sintético "Trajetória estável" | 0,5%, faixa baixa, nenhum fator se destaca, em 178 ms |
| Botão IDA = 15 | erro por registro ("15 fora da faixa 0 a 10"), HTTP 200, sem previsão |
| Botão IDA = "abc" | HTTP 400 da assinatura do MLflow, nada previsto |
| Aba Lote 2025 | 1.062 estudantes (643 baixa, 153 média, 266 alta), tabela por fase com supressão "<5" |
| Aba Monitoramento | 8 features em ação, acima do limiar 25,1% no real e 43,6% no simulado, chamadas por origem |

Cada chamada entrou em `pm_monitor.log_inferencias` com `origem = app`. O App mostra os
números em português (vírgula decimal) e o horário em Brasília.

## 5. Inferência em lote e registro das chamadas

- **Lote:** o job `operacao_sombra`, tarefa `inferencia_lote`, aplica a versão do alias `sombra` aos 1.062 estudantes de 2025 com o mesmo wrapper do endpoint e grava `pm_gold.previsoes_lote`, marcada com versão, `gate_status` e `modo`. Resultado: 643 na faixa baixa, 153 na média e 266 na alta, sem nenhum erro de validação (`reports/operacao.json`).
- **Log:** cada chamada vira linhas em `pm_monitor.log_inferencias`: origem, status HTTP, latência, entrada, saída e erro. O lote grava direto; App e cliente gravam por `INSERT` parametrizado no SQL warehouse (D18), porque o Free Edition não oferece inference tables. O cliente grava com `--registrar-log`.

Situação do log em `reports/operacao.json`:

| Origem | Chamadas | Registros | Registros recusados | Com HTTP 400 | Latência mediana |
|---|---|---|---|---|---|
| lote | 1 | 1.062 | 0 | 0 | 273 ms |
| app | 6 | 6 | 3 | 1 | 168 ms |
| cliente | 9 | 11 | 6 | 3 | 305 ms |

Os registros recusados são os casos inválidos de propósito (fora da faixa, Pedra
inexistente, texto em campo numérico, campo ausente, requisição vazia).

## 6. Quando houver versão aprovada

Quando uma versão for aprovada (gate v3, transição 2025→2026), servi-la com
`scripts/deploy_endpoint.py --alias champion` e trocar o alias do job de lote.
