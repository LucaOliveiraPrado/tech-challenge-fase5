# Ambiente Databricks: matriz de capacidades (F0)

Workspace Databricks **Free Edition** (plano Personal, gratuito), criado em
12/12/2026, região AWS. Acesso pelo Databricks CLI v1.30.0 com OAuth (U2M):
nenhum token fica em arquivo do repositório. O endereço do workspace não é
versionado; o bundle usa o perfil local do CLI.

Limites oficiais do Free Edition relevantes ao projeto
(docs.databricks.com/aws/en/getting-started/free-edition-limitations):
- só computação serverless;
- número limitado de endpoints de Model Serving, sem GPU;
- até 3 Apps, que param após 24 horas;
- até 5 tarefas de job simultâneas;
- um SQL warehouse 2X-Small;
- internet de saída restrita a domínios confiáveis;
- estourar a cota desliga a computação até o dia seguinte.

## Matriz

| Recurso | Status | Evidência | Plano B, se indisponível |
|---|---|---|---|
| Unity Catalog | **disponível** | catálogo `workspace` (gerenciado); schemas `pm_bronze`, `pm_silver`, `pm_gold`, `pm_ml` e `pm_monitor` criados pelo CLI | não necessário |
| Volume do Unity Catalog | **disponível** | `/Volumes/workspace/pm_bronze/raw` criado; base enviada (1.045.404 bytes) e lida por job: 860, 1.014, 1.156 e 1.062 linhas nas abas 2022 a 2025 | não necessário |
| Tabelas Delta | **disponível** | job gravou e leu `workspace.pm_monitor.teste_capacidades` (versão Delta 0) | não necessário |
| Computação serverless (jobs) | **disponível** | job `f0-teste-capacidades` com sucesso; 64 s de ponta a ponta, 27 s de execução | não necessário |
| Instalação de pacotes do PyPI | **disponível** | `lightgbm` 4.7.0, `openpyxl` 3.1.5 e `pyyaml` 6.0.2 instalados pelo ambiente do job | não necessário |
| Ambiente serverless versão 4 | **disponível** | Python 3.12.3 (Linux aarch64), scikit-learn 1.6.1, pandas 2.2.3, numpy 2.1.3, pyarrow 19.0.1, PySpark 4.0.0, MLflow 2.22.0; `shap` ausente (instalável pelo PyPI) | versões locais travadas nas mesmas (D10) |
| MLflow: experimentos | **disponível** | experimento `/Shared/passos-magicos/risco-quartzo-t1` criado pelo CLI (pasta compartilhada para não expor o e-mail do autor no caminho) | não necessário |
| MLflow: registro no Unity Catalog | **disponível** | API de modelos registrados responde; `mlflow.get_registry_uri()` = `databricks-uc` dentro do job | registro de modelos do workspace |
| Model Serving (modelo próprio, CPU) | **disponível** | endpoint `radar-apoio-pedagogico` criado com a versão 1 do modelo (Small, scale-to-zero), pronto em 2 minutos; 9 de 9 casos de teste conforme o esperado (`docs/deploy_e_consumo.md`) | não necessário |
| Databricks Apps | **disponível** | App `radar-apoio-pedagogico` publicado pelo bundle e testado no navegador; no primeiro acesso o Databricks pede o consentimento OAuth do usuário (`docs/deploy_e_consumo.md`) | não necessário |
| Jobs | **disponível** | `jobs submit` executado; `jobs list` responde | não necessário |
| SQL warehouse | **disponível** | "Serverless Starter Warehouse", 2X-Small, serverless | não necessário |
| Secrets | **disponível** | scope `passos-magicos` criado | variáveis de ambiente locais |
| Asset Bundles | **disponível** | `bundle deploy` construiu o wheel e criou os jobs `pipeline_dados` e `treino_esqueleto`; os dois rodaram com sucesso. Aviso aceito: a raiz em `/Workspace/Shared` é gravável por todos os usuários (o workspace tem um só) | não necessário |
| Lakehouse Monitoring (data quality) | não testado | escopo `dataquality` aparece no OAuth do workspace | **em uso:** job próprio de PSI/KS com tabela de métricas e alertas (D20), que também cobre o drift simulado |
| Inference tables / AI Gateway | **indisponível** | `scripts/ativar_log_endpoint.py`: "Inference table is not currently supported for this endpoint type in this workspace" | **plano B ativo:** App e cliente gravam cada chamada em `pm_monitor.log_inferencias` pelo SQL warehouse; o job de lote grava direto |
| Dashboards AI/BI | não testado | escopo `dashboards` aparece no OAuth | **em uso:** aba de monitoramento do App, lida das tabelas `pm_monitor` |
| Clusters clássicos | indisponível (esperado) | `clusters list` vazio; o Free Edition é só serverless | serverless em tudo |

## Como reproduzir

```
databricks auth login --host <endereço do workspace> --profile passos-magicos
databricks workspace import /Shared/passos-magicos/teste_capacidades.py \
  --file scripts/databricks/teste_capacidades.py --format RAW --overwrite -p passos-magicos
databricks jobs submit --json @scripts/databricks/teste_capacidades.json -p passos-magicos
```

A saída do job traz a linha `RESULTADO_F0=` com o JSON usado nesta matriz.
