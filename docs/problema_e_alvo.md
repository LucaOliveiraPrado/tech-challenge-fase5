# Problema, alvo e desenho de validação

Requisito 1 do enunciado. Todos os números vêm de `reports/analise_alvo.json`,
gerado por `scripts/analise_alvo.py` a partir da base oficial
(`BASE DE DADOS PEDE - DATATHON.xlsx`, abas PEDE2022 a PEDE2025).

## 1. Objetivo

Apoiar a coordenação pedagógica da Associação Passos Mágicos a **priorizar o
acompanhamento do próximo ciclo**: ao fechar a avaliação (PEDE) de um ano, o
modelo estima a chance de cada estudante terminar o ano seguinte na faixa mais
baixa de desenvolvimento educacional. O resultado é um **sinal de apoio** para
iniciar conversas e planejar reforço, nunca um rótulo ou decisão sobre o
estudante.

## 2. Definição

| Item | Definição |
|---|---|
| Unidade de análise | estudante-ano: um estudante avaliado no ano t |
| Momento da previsão | fechamento do PEDE do ano t, antes do início do ciclo t+1 |
| Variável-alvo | `alvo_quartzo_t1` = 1 se a Pedra do estudante no ano t+1 for **Quartzo**, 0 caso contrário |
| Definição operacional | Pedra Quartzo equivale a INDE abaixo de 6,0; nos três anos usados como alvo (2023, 2024 e 2025) os cortes observados são fixos em 6, 7 e 8 (ver seção 4) |
| População | estudantes em fase escolar no ano t (Alfa ao 3º ano do Ensino Médio na estrutura 2022 a 2024), com INDE em t, que continuam no programa e são avaliados em t+1 |
| Features | somente informação disponível no fechamento do ano t (ver `docs/auditoria_vazamento.md`) |
| Hipótese de uso | a lista ordenada por probabilidade ajuda a equipe a escolher quem recebe acompanhamento adicional primeiro, dentro da capacidade disponível |

## 3. Alvos investigados

| Alvo | Treino: positivos (22→23 + 23→24) | Teste: positivos (24→25) | Decisão |
|---|---|---|---|
| H1a Quartzo em t+1 | 51 + 72 = 123 | 100 | **aceito** |
| H1b queda de Pedra entre t e t+1 | 134 + 175 = 309 | 247 | rejeitado |
| H1c Quartzo ou queda | 151 + 193 = 344 | 276 | rejeitado |
| H2 atingir Ponto de Virada em t+1 | 0 | 0 | inviável |
| H3 INDE em t+1 (regressão) | 1.228 exemplos | 752 exemplos | mantido só como análise complementar |

Critérios fixados antes da medição: rótulo observado diretamente na base, mesma
definição em todos os anos-alvo, pelo menos 100 positivos no treino e 40 no
teste, e alinhamento com o uso pretendido.

- **H1a** atende todos os critérios. Prevalência de 9,2% (2023), 10,7% (2024) e 13,3% (2025).
- **H1b** tem volume, mas mede outra coisa: quem está em Topázio só pode cair, quem está em Quartzo nunca cai. Das 247 quedas em 2024→2025, 91 vieram de Topázio (75 delas para Ametista), ou seja, de estudantes que continuam bem avaliados. O alvo misturaria regressão à média com necessidade de apoio.
- **H1c** herda o problema de H1b.
- **H2** é a sugestão do enunciado, mas o campo "Atingiu PV" só está preenchido em 2022 (860 registros) e vazio em 2023, 2024 e 2025. Não há rótulo em nenhum ano t+1. Por isso H2 foi registrado como investigado e descartado, sem inventar rótulo.
- **H3** é viável (correlação entre INDE de t e de t+1 entre 0,64 e 0,72), mas a decisão operacional da ONG é quem priorizar. A classificação em H1a responde a isso diretamente; H3 fica como análise de apoio.

## 4. Por que prever t+1 e não o ano corrente

O INDE é uma soma ponderada dos indicadores do mesmo ano, e a Pedra é uma faixa
do INDE. A reconstrução com os próprios dados confirma:

| Ano | R² do INDE a partir dos indicadores do mesmo ano | Pesos recuperados |
|---|---|---|
| 2022 | 0,990 | sem IPP na aba; IPV com peso 0,25 |
| 2023 | 1,000 | exatamente os oficiais: IAN 0,1; IDA 0,2; IEG 0,2; IAA 0,1; IPS 0,1; IPP 0,1; IPV 0,2 |
| 2024 | 1,000 | exatamente os oficiais |
| 2025 | 0,991 | próximos dos oficiais; a Casa Mágica passou a ter fórmula própria |

Prever INDE ou Pedra do ano corrente seria reproduzir uma fórmula. Por isso o
alvo está no ano seguinte e nenhum indicador de t+1 entra nas features.

**Consistência do alvo entre anos.** Nos anos-alvo os cortes de Pedra observados
são fixos: o maior INDE em Quartzo é 5,996 (2023), 5,984 (2024) e 6,000 (2025),
e o menor em Topázio é 8,003 nos três anos. Só 2022 usou faixas relativas
(média ± desvio: 6,02, 7,04 e 8,05), e 2022 só aparece como ano de features.
O documento PEDE 2025 mostra cortes de 6,2, 7,4 e 8,5 numa figura, mas a coluna
Pedra 2025 da base segue 6, 7 e 8. Usamos a coluna da base, que é o rótulo
observado.

## 5. Ligação do mesmo estudante entre anos

| Transição | Método | Pares | Ano de nascimento confere | Gênero confere | Ano de ingresso confere |
|---|---|---|---|---|---|
| 2022→2023 | RA | 600 | 99,2% | 98,0% | 100% |
| 2023→2024 | RA | 765 | 99,6% | 100% | 74,0% |
| 2024→2025 | chave: data de nascimento + gênero + INDE 2024 | 752 | 100% | 100% | 99,7% |

- **Os RAs foram renumerados em 2025.** 621 RAs coincidem entre 2024 e 2025, mas só 6,3% têm o mesmo ano de nascimento.
- A aba 2025 traz o INDE e a Pedra de 2024 de cada estudante. A chave liga 752 dos 754 estudantes de 2025 que têm INDE 2024. Validações independentes da chave:
  - o ano de ingresso confere em 99,7%;
  - a Pedra 2024 confere em 100%;
  - nenhuma fase regride.
- Em 2023→2024, o INDE 2023 registrado dentro da aba 2024 confere com a aba 2023 em 100% dos 690 casos com o dado. A divergência no ano de ingresso (74%) é um problema de cadastro, não de ligação.

## 6. Funil da população

| Etapa | Pares |
|---|---|
| Pares ligados | 2.117 |
| Ano de nascimento e gênero consistentes | 2.097 |
| Fase escolar em t | 2.038 |
| INDE presente em t | 2.022 |
| Pedra presente em t+1 (rótulo) | 1.980 |

Por transição: 553 (2022→2023), 675 (2023→2024), 752 (2024→2025).

## 7. Desenho de validação

- **Treino:** transições 2022→2023 e 2023→2024 (1.228 pares, 123 positivos).
- **Teste fora do tempo:** transição 2024→2025 (752 pares, 100 positivos), avaliada uma única vez, depois de escolher modelo e threshold.
- **Validação cruzada no treino:** `StratifiedGroupKFold` com 5 folds agrupado por estudante, para que o mesmo estudante não apareça em treino e validação no mesmo fold.
- **Robustez:** métricas também no subconjunto do teste com estudantes que não aparecem no treino.

O teste em 2025 é deliberadamente difícil:
- a prevalência sobe para 13,3%;
- o INDE médio dos estudantes ligados cai 0,22 ponto entre 2024 e 2025;
- em 2025 a ONG reestruturou as fases e criou a metodologia da Casa Mágica.

Isso simula o uso real: treinar com o passado e prever um ano que mudou.

## 8. Baseline de negócio já medido

Regra "quem está em Quartzo em t continua em Quartzo em t+1":

| Transição | Sinalizados | Precisão | Recall | Casos novos que a regra não vê |
|---|---|---|---|---|
| 2022→2023 | 47 | 36,2% | 33,3% | 34 |
| 2023→2024 | 40 | 45,0% | 25,0% | 54 |
| 2024→2025 | 44 | 65,9% | 29,0% | 71 |

Entre 67% e 75% dos estudantes que chegam a Quartzo no ano seguinte não estavam
em Quartzo antes. Um modelo só se justifica se encontrar esses casos melhor do
que a regra. É contra ela, e contra outros baselines, que o quality gate compara.

## 9. Limitações do dataset

1. **Atrito e viés de seleção.** Entre 26% e 30% dos estudantes em fase escolar não têm par no ano seguinte; nas fases 6 e 7 chega a 56%. O alvo só existe para quem continua, então o modelo não fala sobre quem sai do programa. A ausência não é tratada como evasão, porque a base não define esse evento.
2. **Mudanças metodológicas.** Fases renumeradas em 2025, fórmula própria da Casa Mágica em 2025 e faixas relativas de Pedra em 2022. A fase é harmonizada pelo mapa oficial 2024 x 2025.
3. **Campos que existem só em um ano.** Ponto de Virada, recomendações das equipes, destaques e rankings (Cg, Cf, Ct) só existem em 2022 e não entram no modelo. O IPP não existe em 2022 e é tratado como ausente.
4. **Volume pequeno.** 1.228 pares de treino e 123 positivos pedem modelos simples, regularização e intervalos de confiança.
5. **Qualidade de cadastro.**
   - idades gravadas como data em 2023;
   - Pedra "INCLUIR" e INDE em texto em 38 linhas de 2024, todas de formados;
   - categorias com grafias diferentes;
   - ano de ingresso divergente entre 2023 e 2024.

   Tudo é tratado e registrado na camada de qualidade.
6. **Dados pessoais.** A aba 2025 traz primeiros nomes reais de avaliadores e as abas 2024 e 2025 trazem o nome da escola. Essas colunas são descartadas na harmonização.
7. **Correlação não é causalidade.** Os fatores associados ao risco descrevem padrões do modelo, não causas.
