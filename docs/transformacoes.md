# Transformações e qualidade dos dados

Requisito 2. Números de `reports/qualidade_dados.json`, gerado por
`scripts/preparar_dados.py`. Código: `src/passos_magicos/data.py` (harmonização),
`quality.py` (regras), `ligacao.py` (pares entre anos) e `features.py` (base de
modelagem).

## 1. Harmonização das abas (bronze → silver)

| Transformação | Motivo | Efeito medido |
|---|---|---|
| Nomes de colunas unificados (`INDE 22`, `INDE 2023`, `Matem`/`Mat`, `Defas`/`Defasagem` etc.) | cada aba usa nomes diferentes | 4 abas → uma tabela longa com 4.092 linhas (estudante-ano) |
| Descarte de Nome, Avaliador1..6, Escola, Turma, Destaques, Rec Av, Cg/Cf/Ct, Ativo/Inativo | dados pessoais, texto livre ou campos de um único ano | nenhuma dessas colunas existe nas tabelas seguintes (teste automatizado) |
| Idade recalculada quando gravada como data do Excel (1900-01-08 = 8 anos) | erro de formatação da origem | 399 linhas de 2023 corrigidas |
| Pedra "INCLUIR" tratada como ausente | valor fora do domínio | 38 linhas de 2024, todas de formados (fora da população) |
| INDE em texto convertido para número; não numérico vira ausente | tipo inconsistente | 38 linhas de 2024 (as mesmas do "INCLUIR") |
| Pedra sem acento e em minúsculas (Ágata e Agata → agata) | grafias diferentes entre anos | 4 categorias em todos os anos |
| Gênero unificado (Menina/Feminino, Menino/Masculino) | rótulos diferentes em 2022 | 2 categorias |
| Instituição agrupada em pública, privada, privada com apadrinhamento, privada com bolsa de parceria, concluiu o ensino médio | 3 categorias em 2022, até 8 nos anos seguintes | 6 categorias padronizadas |
| Fase extraída do texto (`ALFA` → 0, `FASE 3` → 3, `7E` → 7) | formatos diferentes por ano | sem fase ausente |
| Fase de 2025 convertida para a estrutura 2022 a 2024 pelo mapa oficial | fases renumeradas em 2025 | nenhuma regressão de fase nos 752 pares 2024→2025 |
| INDE e Pedra do ano anterior lidos das colunas de histórico da própria aba | fornecem a trajetória sem depender de ligação | conferido: 100% de concordância em 690 casos de 2023→2024 |

## 2. Regras de qualidade (silver)

Nesta base rodaram 24 regras:
- 18 críticas, que mandam o registro para a quarentena;
- 5 alertas (as regras de arredondamento só aparecem quando há ocorrência);
- 1 informativa.

O relatório também traz nulos por coluna e distribuição de Pedra por ano. A
quarentena interrompe o pipeline se passar de 5% das linhas.

| Regra | Severidade | Ocorrências | Tratamento |
|---|---|---|---|
| (ra, ano) único, RA bem formado, fase e gênero válidos, faixas de 0 a 10 para indicadores, INDE e notas, idade de 5 a 30, defasagem de -8 a 5, Pedra no domínio | crítica | 0 | quarentena (vazia nesta base) |
| IAA de 2024 até 0,01 acima de 10 (deslocamento sistemático de +0,002) | alerta | 122 | limitado a 10 |
| IPV de 2023 até 0,01 acima de 10 | alerta | 26 | limitado a 10 |
| INDE diferente da fórmula oficial (fases 0 a 7) em mais de 0,01 | alerta | 47 (2023) | mantido o valor oficial; registrado |
| Casa Mágica (Fase 11 em 2025) com fórmula própria | informativa | 30 | fora da checagem de fórmula |
| IAN diferente da regra oficial pela defasagem | alerta | 0 | consistência confirmada |
| INDE ausente | alerta | 185 (83 em 2023, 102 em 2024) | fora da população quando em t; universitários e formados |

Resultado: 4.092 linhas na entrada, 4.092 limpas, 0 em quarentena.

## 3. Ligação e população (silver → gold)

| Etapa | Pares |
|---|---|
| Pares ligados (RA até 2024; chave em 2024→2025) | 2.117 |
| Ano de nascimento e gênero consistentes | 2.097 |
| Fase escolar em t (0 a 7) | 2.038 |
| INDE presente em t | 2.022 |
| Pedra presente em t+1 (rótulo) | 1.980 |

| Conjunto | Pares | Estudantes | Positivos | Prevalência |
|---|---|---|---|---|
| Treino (2022→2023 e 2023→2024) | 1.228 | 809 | 123 | 10,0% |
| Teste (2024→2025) | 752 | 752 | 100 | 13,3% |

## 4. Features (gold)

Contrato em `config/features.yaml` (versão 1): 19 numéricas e 2 binárias.

| Feature derivada | Cálculo |
|---|---|
| `pedra_ord` | Quartzo 0, Ágata 1, Ametista 2, Topázio 3 |
| `anos_no_programa` | ano t menos ano de ingresso |
| `inde_ano_anterior`, `pedra_ano_anterior_ord` | colunas de histórico da aba do ano t |
| `delta_inde` | INDE de t menos INDE de t-1 |
| `tem_historico` | 1 se há INDE ou Pedra do ano anterior |
| `escola_publica` | 1 se a instituição é pública |

Cobertura das features com ausência no treino:

| Feature | Cobertura | Motivo |
|---|---|---|
| ipp | 55,0% | IPP não existe na aba 2022 |
| ing | 29,2% | inglês só é avaliado em parte das fases |
| inde_ano_anterior, delta_inde | 35,1% | a aba 2022 não traz o INDE de 2021 |
| pedra_ano_anterior_ord | 59,7% | estudantes novos não têm Pedra anterior |

No teste, `inde_ano_anterior` tem cobertura de 66,2%, maior que no treino. Essa
diferença de padrão de ausência é tratada com flags de ausência no modelo linear,
com ausência nativa nas árvores e com uma análise de ablação na modelagem.

Pré-processamento, ajustado somente com o treino e salvo dentro do modelo:

- **Linear:** imputação pela mediana, flag de ausência e padronização.
- **Árvores:** valores ausentes mantidos.
