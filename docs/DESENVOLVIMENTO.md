# Desenvolvimento do SPTA

[← Voltar ao README](../README.md)

## Ambiente

```
python -m pip install --require-hashes -r requirements-dev.txt   # dependências travadas (SHA-256)
python -m pip install --no-deps --no-build-isolation -e .
git config core.hooksPath .githooks                               # hooks de commit e push
python -m pytest                                                  # testes
python -m ruff check src tests scripts                            # padrão de código
python scripts/testar_versoes.py                                  # testes no 3.10 e no 3.15
```

O CI testa do Python 3.10 ao 3.15; testar só na versão da máquina deixa passar quebra de
compatibilidade. `scripts/testar_versoes.py` roda a suíte na menor e na maior versão da matriz,
cada uma num venv em `.venvs/` (precisa do `uv`: `python -m pip install uv`, que baixa o Python que
faltar). O hook `pre-push` roda o mesmo script; para pular uma vez, use
`SPTA_PULAR_TESTES_PUSH=1 git push`.

Para mudar ou atualizar dependências, edite o `pyproject.toml` e rode
`.\scripts\travar_dependencias.ps1` (`-Atualizar` sobe tudo; precisa do `uv`). Detalhes em
[SECURITY.md](../.github/SECURITY.md) (S9).

Não há dependências em produção: só Python 3.10+ com Tkinter e SQLite. As fontes vão empacotadas e
os ícones usam a fonte de ícones do Windows.

## Segredos e dados reais

O repositório é público. Contas, CNPJ, nome de empresa, pastas internas, extratos, bancos `.db`,
senhas e webhooks **nunca** entram nele; código, testes e docs usam só exemplos fictícios.

- **`.gitignore`** barra extratos, planilhas, PDFs, bancos locais, certificados e `.env`.
- **`scripts/verificar_segredos.py`** procura tipos proibidos, arquivos grandes, chaves, tokens,
  webhooks assinados e senhas no código. Roda no commit (hook em `.githooks/pre-commit`, ativado
  com `git config core.hooksPath .githooks`) e nos testes do CI.
- **Termos proibidos privados** (nome da empresa, pastas internas): um por linha em
  `.git/info/termos-proibidos.txt`, que fica fora do git, ou no arquivo apontado por
  `SPTA_TERMOS_PROIBIDOS`.
- Falso positivo conferido: marque a linha com `verificar-segredos: ignorar`.
- No GitHub, `scripts/proteger_repositorio.ps1` liga secret scanning com push protection,
  Dependabot e proteção da `main`.

## Estrutura

```
src/spta/
  app.py            ponto de entrada (janela ou linha de comando)
  bancos.py         bancos atendidos e o modelo de arquivo de cada um
  leitores/         um módulo por layout: cnab200, cnab240, texto (+ _comum)
  dominio.py        entidades: ContaBancaria, Extrato, ItemPlano, Status
  arquivos.py       leitura, hash, listagem e nome livre no disco
  nomenclatura.py   regras configuráveis de pasta e nome
  planejador.py     monta o plano (simulação, não altera nada)
  validacao.py      PRONTO / AVISO / BLOQUEADO e reconferência antes de executar
  servico.py        orquestra análise e processamento
  executor.py       aplica o plano (move/copia com conferência SHA-256)
  persistencia.py   banco SQLite local e migrações
  historico.py      histórico de execuções  ·  desfazer.py  devolve arquivos ao original
  eventos.py        logs da aplicação       ·  relatorio.py log CSV de cada execução
  renomeacao.py     renomeação de PDF       ·  arquivamento.py meses antigos em zip
  monitoramento.py  monitores de pasta      ·  agendamento.py  Agendador do Windows
  valores.py        saldos e lançamentos    ·  relatorios.py   XLSX, OFX e CSV
  pendencias.py     extratos faltando       ·  notificacao.py  resumo por e-mail/Teams
  cadastro.py       apelido, empresa e CNPJ ·  painel.py       números do histórico
  interface/        cli.py, gui.py, tema.py, componentes/, paginas/, assets/ (fontes e ícone)
tests/              testes (pytest) com dados sintéticos
image/              artes originais do ícone (fundo claro e escuro)
scripts/            criar_tag, travar_dependencias, proteger_repositorio, verificar_segredos
```

## Adicionar ou ajustar um banco

1. Crie `src/spta/leitores/<modelo>.py` com uma constante `LAYOUT` e `ler(conteudo) -> Extrato |
   None` (devolve `None` quando o arquivo não é daquele modelo). Para CNAB240 FEBRABAN,
   `cnab240.ler_do_banco` já faz a leitura.
2. Cadastre o banco em `BANCOS` (`src/spta/bancos.py`): nome, sigla, COMPE e leitores.
3. Descreva as posições no cabeçalho do módulo: a página Layouts mostra esse texto.
4. Crie testes com dados sintéticos em `tests/` (veja `tests/construtores.py`).

## Gerar o .exe

- **Local:** `build.bat` instala as dependências (com hash), roda os testes e gera `dist\SPTA\`
  (`SPTA.exe` + `_internal`). Copie a pasta **inteira** para instalar em outro lugar.
- **GitHub Actions:** `ci.yml` faz lint, verificação rápida no Python 3.10 (coleta dos testes,
  segredos), `pip-audit`, testes (PR: Windows 3.10 e 3.15 + Linux; `main` e semanal: Windows
  3.10 a 3.15 + Linux; PR só de documentação pula testes e build), cobertura mínima de 60%, o
  job **CI OK** (único check obrigatório) e o executável, com assinatura Authenticode se houver certificado nos secrets; `release.yml`
  (tag `vX.Y.Z`) publica a Release com SHA-256 e atestação de proveniência
  (`gh attestation verify SPTA-windows.zip -R diego64/stpa`); `dependabot.yml` abre PRs mensais.
  Todas as actions são fixadas pelo SHA do commit.

## Interface nova (web)

- `main_web.py` abre `ui/index.html` no pywebview; `src/spta/ponte_web.py` liga a página às funções
  existentes, sem mudar regra de negócio. A `Api` junta um módulo por tela de
  `src/spta/telas_web/` (Arquivos bancários, Renomear PDF, Agendamento, Monitoramento, Histórico,
  Lançamentos, Contas, Painel, Logs, Layouts, Configurações e Ajuda). Os módulos chamam as mesmas
  funções da interface Tkinter e reaproveitam os textos dela. Operações longas (processar,
  renomear) rodam em segundo plano: o JS acompanha por `*_progresso()` e pode cancelar.
- Na `ui/`, `css/app.css` e `js/app.js` são o porte da referência. `css/telas.css` e
  `js/comum.js` têm as peças comuns (tabela, janelas, período, atalhos), `js/arquivos.js` liga os
  dados reais de Arquivos bancários e `js/telas/*.js` montam as demais telas. Fora do aplicativo
  (navegador), Arquivos bancários continua com os dados simulados da referência.
- `docs/referencia/padronizacao.html` é a fonte da verdade visual. `tools/compare_ui.py` compara
  a `ui/` com ela por imagem (Playwright + pixelmatch, 1672x941 e 1280x720, temas claro e escuro):
  `python -m pip install playwright pixelmatch pillow` e depois `python tools/compare_ui.py`.

## Versão e tag

A versão fica só em `__version__` (`src/spta/__init__.py`); a tag precisa ser `v` + a versão.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1             # cria no commit atual
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1 -Enviar     # envia (publica a Release)
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1 -Verificar  # confere
```

O script recusa criar a tag com alterações sem commit ou se ela já existir em outro commit.
