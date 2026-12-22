# Auditoria de vazamento por coluna

Momento da previsão: fechamento do PEDE do ano t. Uma coluna só pode virar
feature se estiver disponível nesse momento e existir em todos os anos de
features (2022, 2023 e 2024 no treino; 2024 no teste; 2025 no lote de produção).

Classes:
- **disponível em t:** pode ser feature.
- **só em t+1:** é do ano do alvo; proibida.
- **derivada do alvo:** define ou reconstrói o alvo; proibida como alvo do mesmo ano.
- **identificador/sensível:** fora das features.
- **incompleta:** existe só em um ano; fora das features.

A lista de features permitidas será versionada em `config/features.yaml`, e um
teste automatizado vai falhar se uma coluna proibida entrar.

| Coluna padronizada | Origem nas abas | Classe | Uso |
|---|---|---|---|
| iaa, ieg, ips, ida, ipv, ian (ano t) | IAA, IEG, IPS, IDA, IPV, IAN | disponível em t | feature |
| ipp (ano t) | IPP (não existe em 2022) | disponível em t | feature com flag de ausência |
| inde, pedra_ord (ano t) | INDE, Pedra do ano | disponível em t | feature (o INDE de t é conhecido no fechamento de t) |
| mat, por, ing (ano t) | Matem/Mat, Portug/Por, Inglês/Ing | disponível em t | feature; inglês só existe em parte das fases (flag) |
| defasagem (ano t) | Defas/Defasagem | disponível em t | feature |
| fase_equiv (ano t) | Fase, harmonizada pelo mapa oficial 2024 x 2025 | disponível em t | feature |
| idade (ano t) | Idade 22/Idade, corrigida | disponível em t | feature |
| anos_no_programa | ano t menos Ano ingresso | disponível em t | feature |
| n_avaliacoes | Nº Av | disponível em t | candidata (decidir na F4) |
| instituicao | Instituição de ensino, normalizada | disponível em t | candidata e segmento de auditoria (decidir na F4) |
| inde_t-1, pedra_t-1, variação t-1 para t | abas anteriores ou colunas de histórico da própria aba | disponível em t | feature com flag quando não há histórico |
| inde, pedra, indicadores, notas, defasagem (ano t+1) | aba do ano t+1 | só em t+1 | proibida |
| alvo_quartzo_t1 | Pedra do ano t+1 | derivada do alvo | é o alvo |
| ponto_virada | Atingiu PV | incompleta (só 2022) | fora |
| Rec Av1..4, Rec Psicologia, Indicado | só 2022 | incompleta | fora |
| Destaque IEG/IDA/IPV | texto livre, só 2022 | incompleta | fora |
| Cg, Cf, Ct | rankings derivados do INDE, só 2022 | incompleta | fora |
| ra | RA | identificador | fora (usado só para ligar anos e agrupar folds) |
| Nome, Nome Anonimizado | Nome | identificador | descartada na harmonização |
| data_nasc | Data de Nasc, Ano nasc | quase-identificador | só para ligação 2024→2025; fora das features |
| genero | Gênero | sensível | fora das features; usada só na auditoria de equidade |
| Avaliador1..6 | nomes reais em 2025 | dado pessoal de terceiros | descartada na harmonização |
| Escola | nome da escola (2024 e 2025) | quase-identificador | descartada na harmonização |
| Turma | Turma | sem valor preditivo estável | descartada |
| ano | índice temporal | contexto | fora das features (não extrapola para anos novos) |
