# Roteiro do vídeo de apresentação (até 5 minutos)

Uma história contada na ordem em que o trabalho aconteceu: o problema, o alvo, o pipeline
rodando na Databricks, os experimentos, o gate que reprovou, o que fizemos com isso, o
modelo servido e consumido, o monitoramento e o uso responsável. A parte técnica detalhada
fica no repositório. Os números vêm de `reports/*.json`.

## Como gravar a voz

1. Lugar silencioso, sempre com o mesmo microfone e a mesma distância (uns 20 cm).
2. Leia o texto como está escrito, no seu ritmo natural. O tempo final é ajustado na edição.
3. Em cada ⏸, faça uma pausa de 2 segundos: é por ela que a edição encaixa a troca de slide e
   as cenas da Databricks.
4. Errou uma frase? Pare um instante e repita a partir do último ⏸; a edição fica com a
   última versão.
5. Pode ser um arquivo só ou vários (um por bloco, por exemplo), em qualquer formato de
   áudio. Salve em `video/voz/` (pasta fora do git).

## Duração

São 15 blocos e 583 palavras. Com a voz pt-BR do Windows, no ritmo padrão (mais lento que
uma pessoa), a fala dá 5:17 sem pausas. No ritmo da sua gravação da Fase 4 (763
palavras em 4:57 depois da edição), este texto fica perto de 3:45, o que deixa folga para as
cenas da Databricks dentro do limite de 5 minutos.

## A história, bloco por bloco

*Na tela* descreve a gravação da Databricks que entra junto com a fala; nos outros blocos,
aparece o slide indicado.

### O começo: o problema e o alvo

**1. O problema** (slide 1)

> Oi, pessoal, tudo bem? Meu nome é Luca. A Passos Mágicos acompanha crianças e jovens em vulnerabilidade, e a pergunta deste trabalho é: dá pra ajudar a equipe a perceber mais cedo quem talvez precise de apoio no ano seguinte? ⏸

**2. O alvo** (slide 3)

> A primeira decisão foi o alvo. Prever o INDE do mesmo ano não ensina nada, porque ele é uma fórmula dos indicadores. E o Ponto de Virada só tem rótulo em 2022. Então a pergunta virou: esse estudante vai terminar o ano seguinte na Pedra Quartzo? ⏸

### O pipeline na Databricks

**3. Os dados** (Databricks)

*Na tela: o job `pipeline_dados` com as tarefas bronze, silver e gold concluídas; depois o Catalog com os schemas `pm_bronze`, `pm_silver` e `pm_gold`.*

> Tudo roda na Databricks Free Edition. Esse job lê a planilha original, grava a camada bronze, harmoniza e valida na silver, com 24 regras de qualidade, e monta na gold as features de um ano com o alvo do ano seguinte. Nomes de pessoas nem entram. ⏸

**4. A validação** (slide 6)

> Pra não me enganar, a validação respeita o tempo: treino com as transições de 2022 a 2024 e teste em 2024 para 2025, usado uma vez só. E os critérios de aprovação foram congelados no Git antes de qualquer treino. ⏸

**5. Os experimentos** (Databricks)

*Na tela: o experimento no MLflow com o run oficial aberto, os runs filhos listados e a comparação da PR-AUC entre eles.*

> No MLflow ficam os doze modelos do run oficial: quatro baselines e oito candidatos. Cada run guarda parâmetros, métricas, gráficos, o commit do código e a versão exata dos dados. ⏸

### O resultado e a decisão

**6. Quem ganhou** (slide 7)

> No teste, a regressão logística chegou a 0,58 de PR-AUC, mais de quatro vezes a prevalência, e superou a Random Forest com folga estatística. O modelo mais simples venceu. ⏸

**7. O gate** (slide 8)

> Só que o gate pedia recall de 60%, e ela chegou a 52%. Entre as meninas, 45%, abaixo dos 50% exigidos. Então nenhuma versão foi aprovada. ⏸

**8. A decisão** (slide 9)

> E aqui veio a decisão mais importante: não mudar o critério depois de ver o teste. A versão fica servida em modo sombra, só pra demonstração e acompanhamento, e a correção já está pré-registrada pra próxima avaliação, com os dados de 2026. ⏸

### O modelo servido e consumido

**9. O modelo registrado** (Databricks)

*Na tela: o modelo `risco_quartzo_t1` no Unity Catalog com as três versões, os aliases `sombra` e `challenger` e a assinatura de entrada.*

> No Unity Catalog estão as três versões: a logística com o alias sombra, a Random Forest como challenger e uma demonstração de reprovação. Nenhuma é champion, e cada uma aponta pro run que a originou. ⏸

**10. O endpoint** (Databricks)

*Na tela: o endpoint `radar-apoio-pedagogico` em Model Serving, pronto, servindo a versão 1.*

> O deploy é um endpoint REST de Model Serving. Ele recebe o perfil do estudante e devolve a probabilidade, a faixa de risco, os fatores que mais pesaram e um aviso de uso responsável. ⏸

**11. O App** (Databricks)

*Na tela: o App aberto; o cursor escolhe o perfil "Atenção maior", clica em "Estimar risco" e o resultado aparece.*

> E esse é o App, também dentro da Databricks. Escolho um perfil sintético, peço a estimativa, e ele mostra 88,5%, faixa alta, e o que mais pesou. São associações do modelo, não causas. ⏸

**12. Entrada errada** (Databricks)

*Na tela: o cursor abre "Testar entradas inválidas" e clica nos dois botões, um de cada vez.*

> E se a entrada vier errada? IDA igual a 15 volta com erro e sem previsão. Texto no lugar de número é barrado pela assinatura do modelo. Pelo cliente REST, foram 9 casos de 9 conforme o esperado. ⏸

### O dia seguinte: monitoramento e uso responsável

**13. O monitoramento** (Databricks)

*Na tela: o job `operacao_sombra` com as tarefas de lote e monitoramento; depois a aba Monitoramento do App.*

> Um job agendado aplica o modelo aos 1.062 estudantes de 2025 e mede o drift contra o treino. E já existe drift real: a parte acima do limiar foi de 13,5 pra 25%. Um cenário simulado prova que o alerta dispara. E como o Free Edition não tem inference tables, cada chamada vai pra um log próprio, sem identificar ninguém. ⏸

**14. O uso responsável** (slide 13)

> A previsão é um sinal pra começar uma conversa, nunca pra punir, excluir ou negar bolsa. Como os dados são de crianças e adolescentes, as demonstrações usam perfis sintéticos e o lote aparece só agregado. ⏸

**15. Obrigado** (slide 16)

> Todo o pipeline está declarado como código, com testes e CI. O próximo passo é avaliar o gate novo com a base de 2026. Mais do que um modelo bom, eu queria mostrar um processo em que dá pra confiar, inclusive quando a resposta é não aprovar. Muito obrigado! ⏸

## O que o enunciado pede e onde aparece

| Item do vídeo no enunciado | Blocos |
|---|---|
| Pelo menos uma pessoa do grupo | voz do início ao fim |
| Execução do pipeline | 3 e 13 |
| Experimentos | 5 e 6 |
| Modelo registrado | 9 |
| Inferência no ambiente implantado | 10, 11 e 12 |
| Implementação na plataforma da Databricks | 3, 5, 9, 10, 11, 12 e 13 |

## Origem dos números

| Número | Fonte |
|---|---|
| 24 regras de qualidade | `reports/qualidade_dados.json` (`qualidade.regras`) |
| Ponto de Virada só em 2022 | `reports/analise_alvo.json` (`alvos.H2_ponto_virada_t1`) |
| doze modelos, quatro baselines e oito candidatos | `reports/relatorio_oficial.json` (`cv`) |
| 0,58 de PR-AUC, mais de quatro vezes a prevalência | `reports/relatorio_oficial.json` (`teste.B2_logistica`, `metricas_gate`) |
| superou a Random Forest com folga estatística | `reports/relatorio_oficial.json` (`ganho_sobre_referencia`, IC de -0,094 a -0,015) |
| recall 52% contra 60%; meninas 45% contra 50% | `reports/relatorio_oficial.json` (`decisao_gate`) |
| 88,5% | `reports/operacao.json` (`chamadas_app`) |
| 9 casos de 9 | `reports/smoke_test_endpoint.json` |
| 1.062 estudantes; 13,5% para 25% | `reports/operacao.json` (`lote`, `monitoramento`) |
