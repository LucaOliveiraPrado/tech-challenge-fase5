# language: pt
Funcionalidade: Consumo do modelo com entrada validada e saída interpretável (F11, F13, F14)
  Como sistema ou pessoa que consome as previsões
  Quero erros claros para entradas inválidas e uma resposta que explique o resultado
  Para usar a previsão como sinal de apoio, nunca como decisão

  Contexto:
    Dado um modelo B2 treinado em dados sintéticos com o wrapper do endpoint

  Cenário: Inferência válida com saída interpretável
    Quando eu enviar um perfil sintético válido
    Então a resposta traz probabilidade, faixa de risco, fatores principais e o aviso de uso responsável
    E nenhum erro é devolvido

  Esquema do Cenário: Entrada inválida tratada sem derrubar o serviço
    Quando eu enviar um perfil com "<problema>"
    Então recebo um erro que indica o campo "<campo>" e o motivo
    E nenhum stack trace aparece na resposta

    Exemplos:
      | problema                       | campo  |
      | campo obrigatório ausente      | ida    |
      | texto em campo numérico        | ida    |
      | indicador fora da faixa 0 a 10 | ida    |
      | fase inexistente               | fase   |
      | Pedra inexistente              | pedra  |

  Cenário: Requisição vazia é recusada
    Quando eu enviar uma requisição sem registros
    Então o wrapper recusa com a mensagem "a requisição não tem registros"

  Cenário: Lote com registros válidos e inválidos
    Quando eu enviar um lote com 2 perfis válidos e 1 inválido
    Então os 2 válidos recebem previsão
    E o inválido recebe só o erro individual

  Cenário: Fatores descritos como associação, não como causa
    Quando eu enviar um perfil sintético válido
    Então o aviso diz que a previsão não é diagnóstico nem decisão

  Cenário: Drift simulado dispara alerta
    Dado lotes de referência e atual com a mesma distribuição
    Quando eu aplicar o deslocamento simulado de config/monitoramento.yaml ao lote atual
    Então as features deslocadas ficam com status "acao"
    E a feature não deslocada continua com status "ok"
    E um alerta de drift é gerado
