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

## 4. Pendente nas próximas etapas

- App de consumo no Databricks Apps, mostrando o status "não aprovada pelo gate" e registrando cada chamada em Delta.
- Inferência em lote do `pm_gold.lote_producao` (1.062 estudantes de 2025), também em modo sombra.
- Quando uma versão for aprovada (gate v3, transição 2025→2026), servi-la com `scripts/deploy_endpoint.py --alias champion`.
