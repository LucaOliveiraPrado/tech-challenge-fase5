# Montagem do vídeo (F17)

Scripts que produzem o vídeo de apresentação a partir da voz gravada, dos slides do deck e das
telas reais da Databricks. Rodam em um ambiente Python próprio (faster-whisper, playwright,
numpy, pillow) e numa pasta de trabalho fora do repositório, indicada em `VIDEO_TRABALHO`.

| Ordem | Script | O que faz |
|---|---|---|
| 1 | `analisa_voz.py` | mede ruído, nível de fala e pausas de cada bloco gravado |
| 2 | `transcreve.py` | transcreve cada bloco com tempo por palavra (faster-whisper, CPU) |
| 3 | `trata_voz.py` | separa fala de ruído com o detector de voz (cliques de teclado nas pausas viram silêncio), remove tentativas erradas repetidas, limita pausas pela pontuação (0,70 s em fim de frase, 0,45 s em vírgula, 0,35 s no meio da frase) e padroniza o volume em -16 LUFS |
| 4 | `transcreve.py` de novo | confere o áudio tratado e gera os tempos usados na sincronia |
| 5 | `captura_telas.py` | captura as telas da Databricks num Chrome com perfil separado, já logado pelo usuário, e borra e-mail, endereço do workspace e URL do App antes de cada foto (`RADAR_APP_URL` vem do ambiente) |
| 6 | `render_slides.py` | anima cada slide: cada elemento entra 0,6 s antes da palavra em que a fala o cita (`cenas.json`) |
| 7 | `render_telas.py` | planeja cada cena (2,5 s de leitura depois da última animação, com silêncio inserido na voz quando a fala termina antes) e anima as telas: zoom, realce com foco, rótulo e cursor com clique (`cenas.json`) |
| 8 | `monta_video.py` | junta as cenas com transições, posiciona cada áudio no início do seu bloco e aplica os fades |

Os arquivos de voz, as telas capturadas e o vídeo final ficam fora do git (pasta `video/`).