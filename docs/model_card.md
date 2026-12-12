# Model card: risco de Pedra Quartzo no ano seguinte

Formato inspirado em Mitchell et al. (2019), "Model Cards for Model Reporting". Os
números vêm de `reports/relatorio_oficial.json` e `reports/smoke_test_endpoint.json`.

## Identificação

| Item | Valor |
|---|---|
| Modelo registrado | `workspace.pm_ml.risco_quartzo_t1` (Unity Catalog) |
| Versão servida | 1, regressão logística com regularização L2 padrão e 21 features, alias `sombra` |
| Status | **reprovada no quality gate v2 (critérios A2 e A5)**; servida em modo sombra, só para demonstração e monitoramento |
| Endpoint | `radar-apoio-pedagogico` (Model Serving, CPU, scale-to-zero) |
| Run de avaliação | `1c6440b21227437c9403eb7ca9601a29` (run oficial, gate v2) |
| Código | pacote `passos_magicos`, hash `319fb4684699197e`; dados da tabela `workspace.pm_gold.base_modelagem`, versão Delta 1 |

## Uso pretendido

- **O que estima:** a probabilidade de um estudante terminar o ano seguinte na Pedra Quartzo (INDE abaixo de 6,0), a partir dos dados do fechamento do PEDE do ano corrente.
- **Para que serve:** ajudar a coordenação pedagógica da Associação Passos Mágicos a escolher por onde começar o acompanhamento adicional, dentro da capacidade disponível.
- **Usuários:** equipe pedagógica e psicopedagógica, sempre com revisão humana.

## Usos proibidos

- Decidir sozinho qualquer coisa sobre um estudante.
- Punir, excluir do programa, negar ou retirar bolsa.
- Rotular publicamente um estudante como "em risco".
- Usar com estudantes fora da população de treino: universitários, formados ou estudantes sem avaliação PEDE no ano.
- Usar em produção enquanto nenhuma versão for aprovada pelo quality gate (situação atual).

## Dados

- **Origem:** base PEDE 2022 a 2025 da Associação Passos Mágicos, cedida pela FIAP para o Datathon.
- **Treino:** pares 2022→2023 e 2023→2024 (1.228 pares, 809 estudantes, 123 positivos).
- **Teste fora do tempo:** 2024→2025 (752 pares, 100 positivos, prevalência 13,3%).
- **Detalhes:** população, ligação entre anos e qualidade estão em `docs/problema_e_alvo.md` e `docs/transformacoes.md`.

## Desempenho (teste fora do tempo, avaliado uma vez)

| Métrica | Valor |
|---|---|
| PR-AUC | 0,582 (IC 95%: 0,495 a 0,671); prevalência de 0,133 |
| ROC-AUC | 0,868 |
| Brier skill score | 0,284 |
| Threshold (custo FN = 3 × FP, escolhido no treino) | 0,224 |
| No threshold | 102 sinalizados, recall de 0,52 e precisão de 0,51 |
| Entre os 100 de maior probabilidade | 51 dos 100 estudantes que chegaram a Quartzo |
| Estudantes não vistos no treino (254) | PR-AUC de 0,478 |

**Por segmento,** com pelo menos 10 positivos no teste (recall no threshold):
- gênero: feminino 0,45 e masculino 0,57;
- escola pública: 0,52;
- fases: Alfa a 2, 0,53; fases 3 e 4, 0,55.

Os grupos "escola não pública" (2 positivos) e "fases 5 a 7" (4 positivos) não têm
amostra suficiente para conclusões.

## Explicabilidade

- **Cada previsão do endpoint** traz os 3 fatores que mais aumentam o risco em relação ao perfil típico do treino. O efeito é medido por substituição pela mediana (D12).
- **No geral,** o modelo se apoia mais no INDE atual, no IPV, no IEG, no IPP e no IPS (importância por permutação).
- **Associação não é causa:** um fator destacado indica onde olhar, não por que o estudante está em risco.

## Limitações e riscos

1. **Não aprovado.** O recall de 0,52 e o recall de 0,45 nas meninas ficaram abaixo dos mínimos definidos antes do teste. Na prática, cerca de metade dos estudantes que chegam a Quartzo não é sinalizada no threshold atual.
2. **Diferença entre grupos.** O recall nas meninas é menor que nos meninos (0,45 contra 0,57). Isso precisa ser investigado antes de qualquer uso operacional.
3. **Mudança entre anos.** Em 2025 a ONG reestruturou as fases e criou a metodologia da Casa Mágica, e a prevalência subiu para 13,3%. Mudanças assim podem degradar o modelo e exigem o monitoramento de `docs/monitoring_plan.md`. A primeira execução encontrou PSI de ação em 8 features e a proporção acima do limiar subindo de 13,5% para 25,1% no lote de 2025.
4. **Viés de seleção.** O modelo só aprende com quem continuou no programa: entre 26% e 30% dos estudantes não têm par no ano seguinte.
5. **Volume pequeno.** Com 123 positivos no treino, os intervalos de confiança são largos e modelos mais complexos não superaram a regressão logística.

## Privacidade e ética

- **Dados de crianças e adolescentes,** tratados com cuidado redobrado (LGPD, art. 14; ECA).
- **Minimização na entrada:** nomes de estudantes e de avaliadores não entram nem na camada bronze. Escola, data de nascimento e gênero não são entradas do modelo; o gênero é usado só na auditoria de equidade.
- **Exemplos sintéticos:** o repositório, os testes, o endpoint de demonstração e o vídeo usam perfis sintéticos. Nenhum dado real da base é versionado.
- **Aviso em toda resposta:** cada saída do endpoint traz a lembrança de que é um sinal de apoio, não uma decisão.

## Próxima avaliação

Gate v3 pré-registrado (`docs/quality_gate_v3_proposta.yaml`), a ser aplicado na
transição 2025→2026:
- threshold com recall mínimo de 0,65 fora da amostra;
- A2 e A5 checados no treino antes do run oficial;
- treino com as três transições disponíveis.
