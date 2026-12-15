# Segurança do SPTA

Registro da varredura de segurança feita em **13/12/2026** sobre a versão **1.10.22**: o que foi
analisado, o que foi corrigido, os riscos aceitos e o que falta fazer fora do código. Os testes de
regressão de cada correção ficam em [`tests/test_seguranca.py`](../tests/test_seguranca.py).

## Contexto e modelo de ameaça

O SPTA é um aplicativo **desktop Windows, local e monousuário**: lê extratos bancários (.RET),
PDFs e planilhas, organiza arquivos em pastas e guarda histórico num SQLite do próprio usuário
(`%LOCALAPPDATA%\SPTA`). Não abre portas de rede; só sai da máquina o resumo opcional por
e-mail (SMTP) e Teams (webhook HTTPS).

Entradas tratadas como **não confiáveis**:

| Entrada | Quem controla | Exemplo de abuso |
|---|---|---|
| Conteúdo dos extratos (.RET) | banco / terceiros (descrição de PIX, nome do pagador) | texto que vira fórmula ao abrir o CSV no Excel |
| Nomes de pastas e arquivos | qualquer pessoa com escrita na pasta compartilhada (ex.: drive G:) | nome que fecha a aspa e injeta comando no PowerShell |
| Planilhas importadas (.xlsx/.csv) | quem enviou a planilha | "zip bomb" ou XML com entidades para esgotar memória |
| PDFs | fornecedores | arquivo malformado (tratado pela biblioteca pypdfium2) |
| `notificacao.json` | o próprio usuário | configuração digitada errada que desliga a criptografia |

## Como a varredura foi feita

- Leitura dirigida dos pontos de risco: chamadas de processo (`subprocess`, PowerShell,
  `os.startfile`), SQL dinâmico, leitura de ZIP/XML, gravação de CSV/XLSX/OFX, montagem de
  caminhos a partir de dados do arquivo, envio de rede, scripts `.ps1`/`.bat` e workflows do CI.
- Busca por segredos nos arquivos versionados (senhas, tokens, webhooks): **nada encontrado**.
- Prova prática da falha mais grave (S1) contra o PowerShell real, antes e depois da correção.
- Validação: `ruff check src tests` sem erros e `pytest` com **377 testes passando** (331
  anteriores + 46 novos).

## Correções aplicadas

| ID | Severidade | Área | Problema | Correção |
|---|---|---|---|---|
| S1 | **Alta** | Agendamento | Injeção de comando no PowerShell | Todas as aspas simples do PowerShell dobradas; só nomes de parâmetro vão sem aspas |
| S2 | **Média** | CSV | Injeção de fórmula (CSV/DDE) | `celula_segura` aplicada em todos os CSVs |
| S3 | **Média** | E-mail | Senha SMTP podia trafegar sem criptografia | `seguranca` validada; login sem TLS recusado |
| S4 | **Média** | Planilhas | Negação de serviço por "zip bomb" / entidades XML | Tetos de tamanho e recusa de DTD |
| S5 | Baixa | Agendamento | Injeção de argumento na tarefa agendada | Caminho terminado em `\` normalizado |
| S6 | Baixa | Leitores | DV do arquivo usado em nome/pasta sem filtro | DV só `[0-9A-Z]`, 1 caractere |
| S7 | Baixa | CI | Token do GitHub gravado no `.git` do runner | `persist-credentials: false` |
| S8 | Baixa | CI | Actions referenciadas por tag móvel (`@v7`) | Actions fixadas pelo SHA do commit |
| S9 | Média | Dependências | Pacotes do build baixados sem conferência e sem auditoria | Lock com SHA-256 + `pip-audit` no CI |
| S10 | Média | Distribuição | `SPTA.exe` sem assinatura e sem proveniência verificável | Assinatura Authenticode (opcional) + atestação SLSA no release |
| S11 | Média | GitHub | `main` sem proteção; sem secret scanning nem relato privado | Script `scripts/proteger_repositorio.ps1` (**rodar uma vez**) |

### S1 — Injeção de comando no PowerShell (agendamento) · Alta

**Onde:** `src/spta/agendamento.py` (`_aspas`, `registrar`, `remover`).

**Problema:** a página Agendamento monta um comando `powershell -Command` com a pasta escolhida
entre aspas simples, escapando só `'`. O PowerShell também aceita como aspa simples as aspas
tipográficas `‘ ’ ‚ ‛` (U+2018 a U+201B), que o Windows permite em nomes de pasta e que o Word e
o Outlook inserem sozinhos. Uma pasta chamada `Diego’; <comando>; ’` fechava o literal e o resto
do nome **era executado** com as permissões do usuário. Além disso, qualquer valor que começasse
com `-` ia sem aspas e podia virar parâmetro do script.

**Prova (antes → depois):** `Write-Output '<nome>'` imprimia `INJETADO` (comando executado);
depois da correção imprime o nome literal.

**Correção:** `_aspas` dobra as cinco aspas simples e recusa o caractere nulo; `registrar` só
deixa sem aspas os nomes de parâmetro conhecidos (`_PARAMETROS_REGISTRO`); `remover` usa
`_aspas` também na mensagem.

**Testes:** `test_aspas_dobra_todas_as_aspas_simples_do_powershell`,
`test_aspas_recusa_caractere_nulo`, `test_registrar_poe_aspas_em_valor_que_comeca_com_hifen`.

### S2 — Injeção de fórmula em CSV · Média

**Onde:** `src/spta/exportacao.py` (`celula_segura`), `relatorios.py`
(`exportar_lancamentos_csv`), `relatorio.py` (`gravar_log`), `interface/resumo_final.py`,
`interface/resumo_pdf.py`.

**Problema:** só a exportação do histórico neutralizava fórmulas. O CSV de **lançamentos** grava
a descrição e o documento que **vêm do banco** (texto de PIX e nome do pagador, controlados por
terceiros); os logs `SPTA_log_*.csv` e os resumos gravam nomes de arquivo. Um texto como
`=HYPERLINK("http://site/?"&A1;"ver")` ou `=cmd|...` vira fórmula ao abrir no Excel, podendo
vazar dados da planilha ou, com DDE habilitado, executar comandos.

**Correção:** `celula_segura` (antes `_texto_seguro`, privada) virou a regra única: põe `'` na
frente de texto que começa com `= + - @`, tabulação ou CR, **também depois de espaços** e nas
versões de largura total `＝ ＋ － ＠`. Números continuam números (valor `-10,50` fica intacto) e
`-`/`+` sozinhos ficam como estão (ex.: layout `-`). Aplicada a todas as colunas de texto dos
CSVs. O XLSX já usava a mesma função.

**Testes:** `test_celula_segura_neutraliza_formula`, `test_celula_segura_mantem_o_que_nao_e_formula`,
`test_csv_de_lancamentos_neutraliza_descricao_do_banco`.

### S3 — Senha do e-mail sem criptografia · Média

**Onde:** `src/spta/notificacao.py` (`enviar_email`).

**Problema:** qualquer valor de `seguranca` diferente de `starttls` ou `ssl` (ex.: `tls`,
`STARTTLS ` com espaço, erro de digitação) caía **sem aviso** numa conexão sem criptografia, e o
login mandava a senha aberta na rede. `nenhuma` com `usuario` fazia o mesmo.

**Correção:** `seguranca` é normalizada (espaços/caixa) e validada contra `starttls`, `ssl`,
`nenhuma`; valor fora da lista é erro. `nenhuma` só é aceita **sem** `usuario` (relay interno
sem login). O erro vira evento de falha de envio, como antes, sem derrubar a tarefa.

**Atenção (mudança de comportamento):** quem usava `nenhuma` com `usuario` precisa trocar para
`starttls`/`ssl` ou remover o login. O README foi atualizado.

**Testes:** `test_seguranca_desconhecida_nao_vira_texto_puro`,
`test_login_sem_criptografia_e_recusado`, `test_relay_interno_sem_login_continua_permitido`.

### S4 — Negação de serviço na importação de planilhas · Média

**Onde:** `src/spta/planilha.py` (`ler`, `_xml`).

**Problema:** o `.xlsx` é um ZIP; cada parte era lida inteira na memória (`ZipFile.read`) sem
limite. Um arquivo de poucos KB pode descompactar para GB ("zip bomb") e travar a interface. O CSV
também era lido inteiro, sem teto.

**Correção:** arquivo de até 50 MB (`TAMANHO_MAXIMO_ARQUIVO`); cada parte XML descompacta no
máximo 200 MB (`TAMANHO_MAXIMO_PARTE`), conferido pelo tamanho declarado **e** pela leitura
limitada (o declarado pode mentir); XML com `<!DOCTYPE` é recusado (o Excel nunca grava DTD, e
isso elimina entidades/"billion laughs" mesmo com versões antigas do expat). O
`xml.etree` do Python já não resolve entidades externas (sem XXE).

**Testes:** `test_xlsx_com_dtd_e_recusado`, `test_xlsx_que_descompacta_demais_e_recusado`,
`test_arquivo_grande_demais_nem_e_lido`.

### S5 — Injeção de argumento na tarefa agendada · Baixa

**Onde:** `agendamento/registrar_tarefa.ps1`.

**Problema:** a ação da tarefa é `--cli "<pasta>" --banco bb --executar`. Para uma pasta que
termina em `\` (ex.: `D:\`), a sequência `\"` é lida pelo Windows como aspa literal: a aspa não
fecha e `--banco`/`--executar` passam a fazer parte do caminho.

**Correção:** caminho terminado em `\` recebe `.` (`D:\.` é a mesma pasta); caminho com `"` é
recusado. A sintaxe do script foi conferida com o parser do PowerShell (0 erros).

### S6 — DV do extrato em nome de arquivo · Baixa (defesa em profundidade)

**Onde:** `src/spta/formatacao.py` (`_com_dv`).

**Problema:** o dígito verificador vem do conteúdo do arquivo e pode ir para o nome/pasta pela
variável `{DV}` da nomenclatura. Um `/`, `\` ou `.` ali mudaria o caminho final. A validação do
plano já bloqueava destino fora da pasta processada; esta é uma segunda barreira.

**Correção:** o DV só é usado se for 1 caractere ASCII alfanumérico (`0-9`, `A-Z`, inclusive o
`X` do Bradesco); caso contrário a conta fica sem DV.

**Testes:** `test_dv_estranho_nao_entra_na_conta`, `test_dv_valido_continua_igual`.

### S7 — Credencial persistida no CI · Baixa

**Onde:** `.github/workflows/ci.yml` e `release.yml`.

**Problema:** `actions/checkout` grava o `GITHUB_TOKEN` no `.git/config` do runner, ao alcance de
qualquer passo seguinte (ex.: código de uma dependência instalada pelo `pip`).

**Correção:** `persist-credentials: false` em todos os checkouts. Nenhum job precisa de git
autenticado (o release usa `gh` com `GH_TOKEN` só no passo que publica).

### S8 — Actions por tag móvel · Baixa (cadeia de suprimentos)

**Onde:** `.github/workflows/ci.yml` e `release.yml`.

**Problema:** `uses: actions/checkout@v7` segue a tag, que o dono do repositório (ou quem
comprometer a conta dele) pode mover para outro código. Esse código rodaria no build que gera o
`SPTA.exe` publicado e no job com permissão de escrita da Release.

**Correção:** cada action aponta para o SHA de 40 caracteres do commit, com a versão em
comentário (conferidos com `git ls-remote` em 13/12/2026):

| Action | Versão | SHA |
|---|---|---|
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | v7.1.0 | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |

O Dependabot (`.github/dependabot.yml`) entende esse formato: abre PRs trocando o SHA e o
comentário da versão juntos. Ao atualizar à mão, pegue o SHA da tag com
`git ls-remote --tags https://github.com/actions/<nome>.git` e mantenha o comentário.

### S9 — Dependências sem hash e sem auditoria · Média (cadeia de suprimentos)

**Onde:** `requirements-dev.in`, `requirements-dev.txt`, `.github/workflows/ci.yml`, `build.bat`,
`scripts/travar_dependencias.ps1`.

**Problema:** o CI e o `build.bat` rodavam `pip install -e ".[dev]"`: cada build baixava a
versão mais nova de pytest, ruff, PyInstaller etc. sem conferir o conteúdo. Um pacote trocado
no PyPI (ou uma versão nova comprometida) entraria direto no `SPTA.exe` publicado. Não havia
verificação de vulnerabilidades conhecidas.

**Correção:**
- `requirements-dev.txt` trava **todas** as dependências de build e teste (inclusive o
  `setuptools`) com a versão exata e o SHA-256 de cada arquivo. É universal: vale para Windows
  e Linux, Python 3.10 a 3.15. Gerado pelo `uv pip compile` a partir do extra `dev` do
  `pyproject.toml` + `requirements-dev.in`.
- O CI (todos os jobs) e o `build.bat` instalam com `pip install --require-hashes -r
  requirements-dev.txt`; o SPTA entra com `--no-deps --no-build-isolation`, sem baixar mais nada.
  Um arquivo com hash diferente derruba a instalação.
- Novo job **Auditoria de dependências (pip-audit)** (`pypa/gh-action-pip-audit`, fixado por
  SHA): falha se alguma versão travada tiver vulnerabilidade conhecida. O `SPTA.exe` só é gerado
  com a auditoria verde, e o CI roda também **toda segunda-feira** para pegar vulnerabilidades
  publicadas depois do último push.

**Como atualizar:** o Dependabot abre PRs mensais mexendo no `requirements-dev.txt`. À mão:
`.\scripts\travar_dependencias.ps1` (mantém as versões) ou `-Atualizar` (sobe tudo); precisa do
`uv` (`python -m pip install uv`). Testado: instalação limpa só com hash + 375 testes passando
(os 2 pulados dependem da pypdfium2 opcional).

### S10 — Executável sem assinatura e sem proveniência · Média

**Onde:** `.github/workflows/ci.yml` (passo *Assinar SPTA.exe*) e `release.yml`.

**Problema:** quem baixava o `SPTA-windows.zip` só tinha o SHA-256 publicado **ao lado** do
próprio arquivo (quem troca um troca o outro). O Windows mostrava "editor desconhecido".

**Correção:**
- **Proveniência (ativa):** o release gera uma atestação SLSA do zip com
  `actions/attest-build-provenance`, assinada via Sigstore com a identidade do workflow. Ela
  prova que o zip saiu **deste** repositório, **deste** workflow e **deste** commit. Quem baixa
  confere com: `gh attestation verify SPTA-windows.zip -R diego64/stpa`.
- **Assinatura Authenticode (pronta, depende de certificado):** com os secrets
  `SPTA_CERTIFICADO_PFX` (o `.pfx` em base64) e `SPTA_CERTIFICADO_SENHA`, o CI assina o
  `SPTA.exe` com SHA-256 e carimbo de tempo, confere a assinatura e segue para o teste de
  fumaça. Nunca roda em `pull_request` (o código do PR não chega perto do certificado); o
  `.pfx` é apagado do runner no fim do passo. Sem os secrets o passo é pulado e o build sai como
  antes. O release repassa os secrets ao CI com `secrets: inherit`.

**Pendente (fora do código):** comprar um certificado de assinatura de código (OV/EV) de uma
autoridade certificadora e criar os dois secrets em *Settings → Secrets and variables →
Actions*. Para gerar o base64 no PowerShell:
`[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx")) | Set-Clipboard`.

### S11 — Repositório sem proteções do GitHub · Média

**Onde:** configurações do repositório (aplicadas por `scripts/proteger_repositorio.ps1`).

**Problema:** qualquer push ia direto para a `main` (inclusive sem CI verde e com force-push),
um token ou senha commitado por engano não era barrado, e o "Report a vulnerability" citado
abaixo não estava ligado.

**Correção (script, idempotente):**
- **Branch `main`:** PR obrigatório (sem aprovação mínima, por haver um só mantenedor), todos
  os jobs do CI verdes, branch atualizada, conversas resolvidas, sem force-push e sem apagar;
  vale também para administradores.
- **Secret scanning + push protection:** o GitHub recusa push com credencial conhecida.
- **Dependabot:** alertas de vulnerabilidade e PRs automáticos de correção.
- **Relato privado de vulnerabilidades** ligado.

**Pendente (rodar uma vez):** precisa do GitHub CLI com login de administrador:
`winget install GitHub.cli`, `gh auth login` e depois
`.\scripts\proteger_repositorio.ps1` (`-Simular` mostra antes o que seria enviado). O único
check exigido é o job **CI OK**, que depende de todos os outros: mudar a matriz ou o nome de um
job não exige rodar o script de novo.

## Pontos verificados sem problema

- **SQL:** todas as consultas usam parâmetros `?`; os trechos montados com f-string são só
  fragmentos fixos do código (nomes de colunas, `?` repetidos, `PRAGMA user_version` com inteiro).
- **Desfazer arquivamento:** os nomes extraídos do ZIP vêm do histórico, não do ZIP, e o ZIP é
  conferido por SHA-256 antes; extração com `open(..., "xb")` (nunca sobrescreve). Sem "zip slip".
- **Caminhos de destino:** regras de nomenclatura recusam caminho absoluto, `.`/`..` e caracteres
  proibidos; o plano bloqueia destino fora da pasta processada; conta/agência só com dígitos;
  dados do cadastro e nomes de PDF sem `\ / : * ? " < > |`.
- **Processos:** `subprocess` sempre com lista de argumentos e sem `shell=True`.
- **Segredos:** a senha SMTP vem do Gerenciador de Credenciais do Windows ou de variável de
  ambiente, nunca do JSON; o webhook do Teams exige `https://` e não é gravado nos eventos.
- **Repositório:** `.gitignore` barra extratos, bancos `.db`, planilhas, PDFs, `.env` e
  `.coverage`; o teste `test_so_cnpj_ficticio_no_codigo_fonte` barra CNPJ real no código.
- **OFX:** textos escapados (`< > &`) e sem quebra de linha.
- **CI:** permissão padrão só leitura; só o job que publica a Release tem `contents: write`.

## Riscos aceitos

| Risco | Por que foi aceito | Mitigação |
|---|---|---|
| `-ExecutionPolicy Bypass` ao chamar `registrar_tarefa.ps1` | O script não é assinado; a política só vale para essa chamada | Instale o SPTA numa pasta em que só administradores/o próprio usuário escrevem |
| Banco SQLite e `notificacao.json` sem criptografia | Ficam no perfil do usuário, protegidos pelas permissões do Windows | Não coloque `SPTA_DADOS` em pasta compartilhada |
| Senha da tarefa "mesmo deslogado" | Guardada pelo próprio Agendador de Tarefas do Windows | Prefira o modo logado quando possível |
| PDFs não confiáveis abertos pela pypdfium2 | Biblioteca madura, opcional | Mantenha a dependência atualizada (Dependabot) |
| Webhook do Teams seguindo redirecionamento | URL configurada pelo próprio usuário | Use só a URL gerada pelo Workflows |

## Pendências fora do código

Todas as recomendações da varredura foram implementadas. Faltam dois passos que só o dono do
repositório pode dar:

1. **Rodar `scripts/proteger_repositorio.ps1` uma vez** (S11): as proteções do GitHub só valem
   depois disso.
2. **Certificado de assinatura de código** (S10): até existir, o `SPTA.exe` sai sem
   Authenticode; a atestação de proveniência já vale desde o próximo release.

## Como relatar uma vulnerabilidade

Não abra issue pública. Use **Security → Report a vulnerability** (aviso privado do GitHub) no
repositório, com os passos para reproduzir e a versão do SPTA (`__version__`). Não inclua
extratos, contas ou CNPJ reais; use os exemplos fictícios do projeto.
