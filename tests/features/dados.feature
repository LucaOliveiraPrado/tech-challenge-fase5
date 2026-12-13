# language: pt
Funcionalidade: Dados confiáveis e sem exposição antes do treino (F2, F3, F14)
  Como cientista de dados do projeto
  Quero barrar registros inválidos e descartar dados pessoais na entrada
  Para que o modelo não aprenda com erro de digitação nem identifique ninguém

  Cenário: Pipeline idempotente
    Dado uma base sintética com o esquema da tabela silver
    Quando a verificação de qualidade rodar duas vezes seguidas
    Então o número de linhas limpas não muda
    E não há chave (ra, ano) duplicada

  Esquema do Cenário: Violação crítica vai para a quarentena com o motivo
    Dado uma base sintética com o esquema da tabela silver
    Quando eu corromper um registro com "<problema>"
    E a verificação de qualidade rodar
    Então o registro corrompido vai para a quarentena com o motivo "<motivo>"
    E os demais registros seguem para o treino

    Exemplos:
      | problema                    | motivo                |
      | IDA igual a 15              | faixa_ida             |
      | gênero ausente              | genero_invalido       |
      | Pedra fora do domínio       | pedra_fora_do_dominio |
      | RA fora do formato          | tipo_ra_invalido      |
      | idade igual a 80            | faixa_idade           |

  Cenário: Chave duplicada é crítica
    Dado uma base sintética com o esquema da tabela silver
    Quando eu duplicar a chave (ra, ano) de um registro
    E a verificação de qualidade rodar
    Então a regra "chave_duplicada" registra 2 violações

  Cenário: Quarentena acima do limite interrompe o pipeline
    Dado uma base sintética com o esquema da tabela silver
    Quando eu corromper 7% dos registros
    Então o pipeline para com a quarentena acima do limite de 5%

  Cenário: Colunas com nomes reais descartadas na entrada
    Dado uma aba de 2025 com nome do estudante, avaliadores e escola
    Quando a aba for convertida para a camada bronze e harmonizada
    Então nome e avaliadores não chegam nem à camada bronze
    E nenhuma coluna de nome, avaliador ou escola chega à camada silver
