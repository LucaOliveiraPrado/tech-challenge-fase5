# Avaliação dos modelos e quality gate

Requisitos 3 e 6, entregáveis 03 e 05. Números de `reports/relatorio_oficial.json`,
o relatório do run oficial `1c6440b21227437c9403eb7ca9601a29` no experimento
`/Shared/passos-magicos/risco-quartzo-t1`. Esse run foi gerado pelo job
`treino_oficial` com o código de hash `319fb4684699197e` e o gate v2 (tag `gate-v2`).

## 1. Protocolo

1. **Validação cruzada:** `StratifiedGroupKFold` com 5 folds agrupados por estudante, rodada no treino (transições 2022→2023 e 2023→2024: 1.228 pares, 123 positivos) para 4 baselines e 8 candidatos.
2. **Escolha do candidato:** maior PR-AUC média na validação, entre os candidatos. O teste não participa.
3. **Ponto de corte (threshold):** menor custo esperado nas previsões fora da amostra do treino, com um falso negativo custando 3 falsos positivos.
4. **Teste fora do tempo** (transição 2024→2025: 752 pares, 100 positivos, prevalência 13,3%): avaliado **uma única vez**, para os baselines e o candidato.
5. **Quality gate v2:** critérios A1 a A7 e S1 (`config/quality_gate.yaml`), com o contrato verificado no modelo treinado e a estabilidade medida em 5 repetições da validação cruzada.

## 2. Comparação

![Comparação dos modelos](evidencias/run_oficial_comparacao_modelos.png)

| Modelo | PR-AUC validação (média) | PR-AUC teste | IC 95% teste | ROC-AUC | Brier skill | Recall no threshold | Precisão no threshold | Em risco entre os 100 primeiros |
|---|---|---|---|---|---|---|---|---|
| B0 prevalência | 0,100 | 0,133 | 0,110 a 0,158 | 0,500 | -0,009 | 0,00 | - | 5 (empate: a ordem é arbitrária) |
| B1a persistência (Quartzo em t) | 0,188 | 0,286 | 0,213 a 0,370 | 0,633 | 0,008 | 0,29 | 0,66 | 31 |
| B1b menor INDE em t | 0,388 | 0,529 | 0,438 a 0,632 | 0,871 | 0,094 | 0,40 | 0,58 | 54 |
| **B2 regressão logística** | **0,444** | **0,582** | **0,495 a 0,671** | 0,868 | **0,284** | 0,52 | 0,51 | 51 |
| C1 Random Forest (candidato) | 0,406 | 0,527 | 0,442 a 0,621 | 0,851 | 0,231 | 0,46 | 0,50 | 49 |

- **A regressão logística foi o melhor modelo na validação e no teste.** Nenhum dos 8 candidatos (4 Random Forest e 4 HistGradientBoosting) superou a regressão logística na validação; o melhor deles teve 0,406, contra 0,444. Com 123 positivos no treino, a complexidade extra não compensou.
- **O ganho do candidato sobre a B2 no teste foi negativo:** -0,055, com IC 95% pareado de -0,094 a -0,015. Ele é pior que a regressão logística com confiança estatística.
- **A B2 ordena bem.** A PR-AUC no teste é 4,4 vezes a prevalência. Nos 100 alunos com maior probabilidade, ela encontra 51 dos 100 que chegaram a Quartzo; um sorteio encontraria cerca de 13. A regra "menor INDE" encontra 54 nesse corte, mas tem PR-AUC e calibração piores.
- **A B2 é bem calibrada no teste.** Na faixa de 0,0 a 0,1 de probabilidade (527 alunos), a média prevista foi 0,030 e a taxa real, 0,042.
- **Estudantes não vistos no treino** (254 alunos, 30 positivos): a PR-AUC da B2 foi 0,478, menor que no total. Parte do desempenho vem de alunos já acompanhados.
- **Ablação sem as features de histórico (D7), só na validação:** -0,008 na B2 e +0,009 no candidato. O histórico quase não muda o resultado.

![Curvas PR no teste](evidencias/run_oficial_curvas_pr.png)
![Calibração no teste](evidencias/run_oficial_calibracao.png)

## 3. Explicação global

Importância por permutação no treino (queda média de PR-AUC ao embaralhar a feature),
para a B2:

| Feature | Queda de PR-AUC |
|---|---|
| INDE atual | 0,073 |
| IPV (ponto de virada) | 0,067 |
| IEG (engajamento) | 0,043 |
| IPP (psicopedagógico) | 0,042 |
| IPS (psicossocial) | 0,041 |
| IDA (desempenho acadêmico) | 0,033 |
| Nota de português | 0,033 |
| Defasagem | 0,032 |

Esses números descrevem em que o modelo se apoia. São associações, não causas.

![Importância](evidencias/run_oficial_importancia.png)

## 4. Análise de erros

Números da B2, a versão servida, no teste fora do tempo e no threshold de 0,224
(`reports/relatorio_oficial.json`, campo `teste`). Nada foi reavaliado para esta seção.

| | Chegou a Quartzo | Não chegou |
|---|---|---|
| **Sinalizado** | 52 (acerto) | 50 (falso positivo) |
| **Não sinalizado** | 48 (falso negativo) | 602 (acerto) |

**O que cada erro significa para a ONG.** Um falso positivo é uma conversa a mais com um
estudante que terminaria bem: 50 em 652, ou 7,7%. Um falso negativo é um estudante que
precisava de apoio e não apareceu na lista: 48 em 100. Por isso o falso negativo pesa 3 vezes
mais na escolha do threshold, e por isso o recall abaixo do mínimo reprova o modelo.

**Onde o modelo erra mais:**

| Segmento | Chegaram a Quartzo | Encontrados | Não vistos | Recall | Precisão |
|---|---|---|---|---|---|
| Meninas | 44 | 20 | 24 | 0,45 | 0,50 |
| Meninos | 56 | 32 | 24 | 0,57 | 0,52 |
| Alfa à fase 2 | 76 | 40 | 36 | 0,53 | 0,59 |
| Fases 3 e 4 | 20 | 11 | 9 | 0,55 | 0,35 |

- **Meninas:** o modelo deixa de ver o mesmo número de meninas e de meninos (24), mas elas são menos entre os casos, então o recall cai para 0,45. Com 44 casos a estimativa é imprecisa, mas o critério A5 foi fixado antes e vale.
- **Fases 3 e 4:** o recall é parecido, mas a precisão cai para 0,35: cerca de 2 em cada 3 sinalizados não chegam a Quartzo.
- **Erro difícil de corrigir pelo threshold:** cerca de 22 dos 48 não vistos receberam probabilidade abaixo de 0,10 (527 estudantes nessa faixa, com taxa real de 4,2%). São quedas que os indicadores do ano anterior não anunciavam; baixar o corte até eles sinalizaria a maior parte da base.
- **Fases 5 a 7 e escola não pública:** menos de 5 casos positivos cada, sem amostra para conclusão.

**Efeito do peso do falso negativo.** Medido só no treino, nas previsões fora da amostra da
validação cruzada (123 positivos):

| Peso do falso negativo | Threshold | Falsos positivos | Falsos negativos | Recall |
|---|---|---|---|---|
| 1 | 0,572 | 13 | 99 | 0,20 |
| 2 | 0,421 | 33 | 84 | 0,32 |
| **3 (escolhido)** | **0,224** | **89** | **58** | **0,53** |
| 5 | 0,155 | 143 | 43 | 0,65 |

Passar o peso de 3 para 5 encontraria 15 estudantes a mais ao custo de 54 conversas a mais. É
uma escolha de capacidade da equipe pedagógica, não do modelo, e entra na próxima avaliação
pelo recall mínimo do gate v3 (D17).
## 5. Quality gate v2: resultado

| Critério | Limite | B2 regressão logística | C1 Random Forest |
|---|---|---|---|
| A1 PR-AUC / prevalência | pelo menos 2,0 | 4,37: aprovado | 3,96: aprovado |
| A2 recall no threshold | pelo menos 0,60 | **0,52: reprovado** | **0,46: reprovado** |
| A3 precisão / prevalência | pelo menos 1,5 | 3,83: aprovado | 3,76: aprovado |
| A4 Brier skill score | acima de 0 | 0,284: aprovado | 0,231: aprovado |
| A5 menor recall por segmento | pelo menos 0,50 | **0,455 (meninas): reprovado** | **0,432: reprovado** |
| A6 estabilidade em 5 repetições | no máximo 0,03 | 0,020: aprovado | 0,014: aprovado |
| A7 contrato (8 checagens no modelo treinado) | todas | aprovado | aprovado |
| S1 ganho sobre o melhor baseline com IC positivo | pelo menos 0,02 | não se aplica | **-0,055: reprovado** |

**Decisão: nenhuma versão promovida.** Nenhuma versão recebeu o alias `champion`.

**Justificativa.** As duas versões ordenam bem, são calibradas e estáveis, mas não
atingem os critérios operacionais definidos antes do teste:
- no threshold escolhido por custo, a B2 encontra 52 dos 100 alunos que chegaram a Quartzo (o mínimo era 60);
- entre as meninas, a B2 encontra 45% (o mínimo era 50%).

Promover mesmo assim seria escolher o modelo por conveniência.

**Demonstração do gate rejeitando um modelo fraco:** uma regressão logística só com
idade e anos no programa teve PR-AUC de 0,165 na validação e 0,127 no teste. Ela foi
reprovada em A1, A2, A3, A4, A5 e S1 e registrada como versão 3, com
`gate_status = reprovado` e sem alias.

## 6. Registro no Unity Catalog após o run

| Versão | Modelo | gate_status | Alias |
|---|---|---|---|
| 1 | B2 regressão logística (a mesma avaliada no run oficial: mesma versão Delta, threshold 0,223932 e PR-AUC de validação 0,444036) | reprovado (A2, A5) | `sombra` (servida no endpoint, D16) |
| 2 | C1 Random Forest | reprovado (A2, A5, S1) | `challenger` |
| 3 | demonstração: idade e anos no programa | reprovado (A1 a A5, S1) | nenhum |

## 7. O que aprendemos e o que vem depois

- **O conflito já aparecia no treino.** O threshold de menor custo e o recall mínimo de 0,60 eram incoerentes para este volume de dados: no esqueleto, o recall fora da amostra foi 0,53. O conflito só foi percebido depois do teste.
- **O critério não foi alterado depois do teste.** A correção está pré-registrada como gate v3 (`docs/quality_gate_v3_proposta.yaml`, D17):
  - o threshold passa a respeitar um recall mínimo de 0,65 fora da amostra;
  - A2 e A5 passam a ser checados no treino antes de qualquer run oficial;
  - a próxima avaliação independente será a transição 2025→2026, quando houver a base PEDE 2026.
- **Até lá, o endpoint fica em modo sombra.** Ele serve a versão 1 para demonstração e monitoramento, sem uso operacional (D16).
