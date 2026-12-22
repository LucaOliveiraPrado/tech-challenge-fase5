# language: pt
Funcionalidade: Repositório reproduzível e sem segredos (F0, F15, F18)
  Como avaliador
  Quero rodar o projeto seguindo o README sem encontrar credencial nem dado pessoal
  Para confirmar que os resultados não dependem da máquina do autor

  Cenário: Repositório bloqueia dados reais e segredos
    Dado o .gitignore do projeto
    Então ele cobre a pasta data, arquivos .env, .databrickscfg e planilhas da base
    E nenhum arquivo versionado é planilha, CSV ou parquet da base

  Cenário: Nenhuma credencial ou identificador do ambiente versionado
    Dado os arquivos versionados no git
    Quando eu procurar tokens, senhas, e-mails e endereços do workspace
    Então nada é encontrado

  Cenário: CI a cada push e pull request
    Dado o workflow de CI em .github/workflows/ci.yml
    Então ele roda ruff, pytest com os cenários BDD e gitleaks
    E instala as dependências travadas pelo uv.lock

  Cenário: Números do README vêm dos relatórios
    Dado o README do projeto
    Quando eu regenerar as tabelas a partir de reports/*.json
    Então o README não diverge dos relatórios
