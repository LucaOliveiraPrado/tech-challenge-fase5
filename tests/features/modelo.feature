# language: pt
Funcionalidade: Modelo sem vazamento e promovido só por critérios prévios (F1, F4, F10)
  Como responsável pela governança do modelo
  Quero que as features existam no momento da previsão e que a promoção siga o gate congelado
  Para que a escolha não seja feita por conveniência nem com informação do futuro

  Esquema do Cenário: Coluna proibida não entra nas features
    Dado o contrato de features versionado em config/features.yaml
    Quando alguém tentar usar a coluna "<coluna>" como feature
    Então o treino é barrado com erro de feature proibida

    Exemplos:
      | coluna          |
      | ra_t            |
      | inde_t1         |
      | pedra_t1        |
      | alvo_quartzo_t1 |
      | genero          |
      | data_nasc       |
      | ponto_virada    |

  Cenário: Features vêm do ano t e o alvo do ano t+1
    Dado uma base sintética com o esquema da tabela silver
    Quando a base de modelagem for montada pelos pares (t, t+1)
    Então ela tem só as features do contrato, o alvo e as chaves de controle
    E o alvo é a Pedra Quartzo do ano seguinte

  Cenário: Pré-processamento ajustado só no treino
    Dado uma base sintética com o esquema da tabela silver
    Quando a base de modelagem for montada pelos pares (t, t+1)
    E o pré-processador for ajustado no treino
    Então as medianas de imputação vêm só das transições de treino

  Cenário: Candidato que atende todos os critérios é promovido
    Dado o quality gate congelado em config/quality_gate.yaml
    Quando o gate avaliar um candidato que atende A1 a A7 e S1
    Então o relatório lista cada critério com valor medido, limite e resultado
    E a decisão é promover o candidato

  Cenário: Candidato fraco é reprovado e nada é promovido
    Dado o quality gate congelado em config/quality_gate.yaml
    Quando o gate avaliar um candidato com recall 0,30 e PR-AUC 1,2 vezes a prevalência
    Então nenhuma versão é promovida
    E os critérios "A1" e "A2" aparecem como reprovados

  Cenário: Candidato sem ganho significativo sobre o baseline não vence
    Dado o quality gate congelado em config/quality_gate.yaml
    Quando o gate avaliar um candidato cujo IC do ganho de PR-AUC inclui zero
    Então a decisão é promover o baseline logístico
    E o critério "S1" aparece como reprovado
