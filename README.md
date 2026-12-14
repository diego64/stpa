<p align="center">
  <img src="src/spta/interface/assets/icone/spta.png" alt="Logo do SPTA" width="128" height="128">
</p>

# SPTA | Sistema de Padronização e Transformação de Arquivos

Aplicativo desktop para Windows (Python + Tkinter, sem dependências externas) que **organiza
extratos bancários** recebidos em arquivos `.RET`, colocando cada um numa estrutura de pastas
única, previsível e auditável.

## Objetivos

O problema: os bancos entregam os extratos com nomes, formatos e organizações diferentes, e o nome
do arquivo traz a data de **geração**, não a do **movimento**. Juntar e conferir isso à mão é
lento e sujeito a erro.

O SPTA existe para:

1. **Padronizar.** Ler cada extrato, descobrir **de qual conta** ele é (pelo *conteúdo*, não
   pelo nome) e guardá-lo sempre no mesmo lugar, na pasta do **dia anterior** ao da modificação
   do arquivo (regra **D-1**):

   ```
   <pasta>/MM.AAAA/DD.MM/<conta>.txt          ex.: modificado em 04/12/2026 → 12.2026/03.12/7001.txt
   ```

   O resultado fica pronto para conciliação, auditoria ou importação em outros sistemas.
2. **Nunca perder nem corromper um extrato.** O conteúdo não é alterado, nada é sobrescrito, cópias
   são conferidas por SHA-256 e tudo é simulado antes de ser executado.
3. **Rastrear tudo.** Cada processamento fica registrado (quem, quando, de onde, para onde, com que
   hash) num histórico local, com log CSV e eventos detalhados, e **pode ser desfeito** com
   segurança.
4. **Evitar retrabalho e erro humano.** O sistema detecta arquivos já processados (pelo conteúdo),
   bloqueia o que não é seguro processar e monitora pastas para avisar quando chegam extratos novos.
5. **Servir a qualquer banco.** A regra de organização é uma só. Cada banco só precisa do seu
   "modelo de arquivo", ou seja, de como ler a conta e a data de dentro do extrato.

## Princípios (regras que o código garante)

- **Só arquivos `.RET` são lidos.** Qualquer outra extensão é ignorada sem ser aberta nem movida.
- **O conteúdo nunca é alterado.** O arquivo só é renomeado e movido (ou copiado).
- **Conta vem do conteúdo**, não do nome do arquivo.
- **Regra D-1 para a pasta do dia.** A pasta `MM.AAAA/DD.MM` é a data de **modificação** do
  arquivo menos 1 dia: o que chega em 04/12/2026 vai para `12.2026/03.12`. A data lida do
  conteúdo continua sendo exigida para reconhecer o extrato e aparece como informação nos avisos
  (`D-1: modificado em 04/12/2026; data do conteúdo 01/12/2026`), sem mudar o status.
  Atenção: o D-1 é de calendário (o que chega na segunda vai para a pasta de domingo).
- **Simular antes de executar.** A análise (prévia) é somente leitura e mostra o que vai acontecer.
- **Nada é sobrescrito.** Conta repetida no mesmo dia recebe sufixo `(1)`, `(2)`...
  (ex.: `551.txt` e `551 (1).txt`).
- **Conta sem movimento** (nenhum lançamento no arquivo) recebe `.1`, `.2`...
  (ex.: `551.1.txt`, `551.2.txt`).
- **Prefixo 204** é removido do nome do arquivo (conta `204551` → `551.txt`).
- **Arquivo com várias contas** gera uma cópia idêntica para cada conta. O original só é apagado
  depois que **todas** as cópias são conferidas por SHA-256.
- **CNAB240 com várias contas e nenhum lançamento** vira um único arquivo `cnab_DD_MM.txt`, em vez
  de uma cópia por conta.
- **Reconferência antes de executar.** Se o arquivo mudou ou sumiu desde a prévia, ou se o destino
  passou a existir, o item é **BLOQUEADO**.
- **Na dúvida, não mexe.** Arquivo não reconhecido fica onde está (IGNORADO ou ERRO). Arquivos que
  já estão numa pasta `MM.AAAA/DD.MM` não são reorganizados em cascata.
- **Nunca processa sozinho.** O monitoramento de pastas só detecta e analisa. O processamento
  automático está desabilitado no código. A exceção é a tarefa agendada (veja *Execução agendada*),
  que alguém configura de propósito.

## Como funciona

```
seleção ─► análise (prévia, somente leitura) ─► validação ─► confirmação ─► processamento ─► histórico / log / eventos
                                                                                  │
                                                                                  └─► desfazer (opcional)
```

1. **Leitura**: o leitor do banco escolhido identifica o layout, as contas, a data do conteúdo e
   as contas sem movimento (`leitores/`). O dia da pasta é a data de modificação do arquivo
   menos 1 dia (regra D-1, `planejador.dia_do_destino`).
2. **Planejamento**: monta o destino de cada conta pela regra de nomenclatura ativa e reserva nomes
   livres (`planejador.py`, `nomenclatura.py`).
3. **Duplicidade**: calcula o SHA-256 de cada `.RET` e avisa se o mesmo conteúdo já foi processado
   antes (histórico) ou aparece duas vezes na mesma análise. Isso **não bloqueia**: vira aviso.
4. **Validação**: classifica cada item como **PRONTO**, **AVISO** (data futura, caminho longo,
   duplicidade, várias contas...) ou **BLOQUEADO** (nome inválido no Windows, destino fora da pasta,
   destino já existente...). Se uma conta de um arquivo for bloqueada, todas as contas dele são,
   porque o original nunca é dividido parcialmente (`validacao.py`).
5. **Processamento**: registra a execução no histórico **antes** de mexer no disco, move (uma
   conta) ou copia e confere (várias contas), grava o log CSV e o status real de cada arquivo
   (`servico.py`, `executor.py`). Se o histórico não puder ser aberto, nada é processado.
6. **Desfazer**: confere tudo antes (destino ainda existe, hash igual ao registrado, caminho
   original livre) e desfaz a execução inteira ou nada. O desfazer vira uma nova execução no
   histórico, e os registros originais são marcados, nunca apagados (`desfazer.py`).

## Bancos e layouts

| Banco           | Código CLI | COMPE | Layouts lidos                                   |
|-----------------|------------|-------|-------------------------------------------------|
| Banco do Brasil | `bb`       | 001   | CNAB200, CNAB240, TEXTO (internet banking)      |
| Itaú Unibanco   | `itau`     | 341   | (formato ainda não cadastrado)                  |
| Bradesco        | `bradesco` | 237   | (formato ainda não cadastrado)                  |
| Caixa           | `caixa`    | 104   | (formato ainda não cadastrado)                  |

Um banco sem leitores fica cadastrado só com o código: nenhum arquivo é reconhecido para ele. As
posições usadas por cada layout aparecem na página **Layouts** do sistema, que as lê do cabeçalho
de cada módulo leitor.

### Adicionar ou ajustar um banco

1. Crie um leitor em `src/spta/leitores/<modelo>.py` com uma constante `LAYOUT` e uma função
   `ler(conteudo) -> Extrato | None`, que devolve `None` quando o arquivo não é daquele modelo.
   Para layouts FEBRABAN CNAB240, `cnab240.ler_do_banco` já faz a leitura: basta informar o código
   do banco e, se preciso, onde ficam a conta e o dígito.
2. Cadastre o banco em `BANCOS` (`src/spta/bancos.py`): nome, sigla, código COMPE, a lista de
   leitores e, se houver, o padrão de nome dos arquivos.
3. Descreva as posições usadas no cabeçalho do módulo. A página Layouts mostra esse texto.
4. Crie testes com dados sintéticos em `tests/` (veja `tests/construtores.py`).

## Funcionalidades da interface

O menu lateral (título **Menu**) tem as páginas abaixo e pode ser recolhido. Há tema claro e
escuro. Ao abrir o programa e ao trocar o tema aparece uma tela de carregamento com progresso.

- **Processamento** (grupo com dois submenus):
  - **Dados bancários**: escolha do banco; seleção de pasta, de arquivo(s) ou de caminhos digitados
  (separados por `;`); **Favoritos** de pastas; opção **Incluir subpastas**; indicadores; lista com
  pesquisa, filtros por Layout e Status, ordenação, seleção, **Copiar seleção** (cola no Excel) e
  detalhes por duplo clique. Cores: verde = OK, turquesa = pronto, laranja = aviso, vermelho =
  erro/bloqueado, cinza = ignorado. **Selecionar pasta...** abre o explorador mostrando só os
  `.RET`: entre na pasta e clique em qualquer extrato (a pasta inteira é usada).
  - **Renomear PDF**: carrega `.pdf` e renomeia no padrão
    `EMPRESA - CONTRATO - 1234 - MEDICAO - 1 - NF 12.pdf`, na mesma pasta. Campos: **Nome da
    empresa** (só letras e espaços, sempre em MAIÚSCULAS), **Contrato**, **Medição** e **Nota
    fiscal** (só números). Bloqueia arquivo que não é PDF, nome já existente e dois PDFs com o
    mesmo nome final; confere de novo antes de renomear; avisa conteúdo já renomeado (SHA-256).
    Fica no Histórico como processo *Renomear PDF* e pode ser desfeita (`renomeacao.py`).
- **Histórico**: cada clique em Processar ou Renomear, com filtros (texto, período, processo,
  banco, layout, status),
  paginação, detalhes por arquivo, **Desfazer** e exportação para **CSV** ou **XLSX**.
  **Arquivar meses...** guarda as pastas `MM.AAAA` antigas em zip (veja abaixo).
- **Painel**: filtro **Processo** (Dados bancários ou Renomear PDF) e números operacionais do
  histórico (Hoje, 7 dias, 30 dias ou período), agrupados por banco, layout ou status (bancário)
  ou por empresa, contrato ou status (PDF), com gráfico por hora, dia ou mês.
- **Monitoramento**: pastas vigiadas em intervalos configuráveis (30 s a 1 h). Cada monitor pode
  **somente detectar**, **detectar e analisar** ou **preparar** os arquivos aptos. O arquivo só
  conta depois de ficar estável (cópia terminada). Os detectados podem ser levados ao
  Processamento, onde você confere e confirma, ou dispensados. Funciona em unidades de rede/VAN.
- **Agendamento**: situação das tarefas do Agendador do Windows (*SPTA - Organizar extratos* e
  *SPTA - Resumo diário*), com última e próxima execução, resultado e pastas processadas;
  **Executar agora**, **Pausar/Retomar** e **Registrar ou alterar**. Para registrar, informe a
  pasta EDI ou uma pasta de extratos, os horários e o horário do resumo. A página usa o mesmo
  `registrar_tarefa.ps1` do `build.bat`. Para rodar sem ninguém logado (`-MesmoDeslogado`),
  continue usando o script.
- **Lançamentos**: busca nos lançamentos dos extratos processados, por texto (descrição ou
  documento, ex.: `PGTO CARTAO`) ou por valor (`1.234,56` acha o débito e o crédito), com
  período. Avisa quando algum saldo não emenda com o dia anterior. Exporta o período como
  **Saldos (XLSX)**, **OFX por conta** (para o ERP/sistema contábil) e **Lançamentos (CSV)**.
  **Importar pasta organizada...** lê extratos antigos já organizados e grava os valores, sem
  alterar arquivo nenhum.
- **Contas**: cadastro de **apelido**, **empresa** e **CNPJ** de cada conta (o CNPJ é conferido
  pelos dígitos verificadores). As contas já vistas nos extratos e ainda sem cadastro aparecem em
  cinza: clique para preencher. Esses dados viram as variáveis `{EMPRESA}`, `{APELIDO}` e
  `{CNPJ}` das regras de nomenclatura.
- **Layouts**: o modelo de arquivo de cada banco e as posições lidas.
- **Configurações**: **regras de nomenclatura** (criar, alterar, excluir e ativar), com variáveis
  `{ANO}`, `{AA}`, `{MES}`, `{DIA}`, `{CONTA}`, `{CONTA_COMPLETA}`, `{DV}`, `{AGENCIA}`, `{BANCO}`,
  `{SIGLA}`, `{LAYOUT}` e, do cadastro de contas, `{EMPRESA}`, `{APELIDO}` e `{CNPJ}`
  (ex.: pasta `{EMPRESA}\{MES}.{ANO}\{DIA}.{MES}`). Se a regra usa um dado do cadastro e a conta
  não o tem, o extrato fica **bloqueado** (com as outras contas do mesmo arquivo) até o cadastro
  ser feito: nada vai para uma pasta errada. Validação ao digitar e exemplo do resultado. A regra **Padrão SPTA** é
  fixa e reproduz a organização original. As demais configurações são somente leitura.
- **Logs**: *Eventos do sistema* (INFO/WARNING/ERROR com filtros) e os *arquivos CSV*
  `SPTA_log_AAAAMMDD_HHMMSS.csv` de cada processamento, que podem ser abertos no Excel.
- **Ajuda**: instruções básicas de uso.

Análise, processamento e desfazer rodam em segundo plano: a janela não congela, o clique duplicado
é impedido e não é possível fechar a janela no meio de uma operação.
Para a navegação ficar fluida, só a página aberta participa do layout, o menu abre e recolhe num
único passo, e Layouts, Configurações e Ajuda são montadas logo depois que a janela aparece.
Atalhos: **F5** reanalisa, **Ctrl+F** pesquisa, **Esc** limpa a pesquisa.

## Uso rápido

1. Abra o `SPTA.exe` (dentro da pasta `SPTA`) e escolha o **banco**.
2. Selecione uma **pasta** (organiza os arquivos dentro dela) ou **arquivo(s)** (organiza só os
   escolhidos, na pasta onde cada um está).
3. Confira a prévia: indicadores, avisos e bloqueios. Nada é alterado nessa etapa.
4. Clique em **Processar** e confirme.
5. Confira o resultado na lista, no Histórico e no log CSV.

### Linha de comando

Aceita pastas e arquivos misturados. Sem `--executar`, apenas simula. Com `--executar`, o
processamento também é registrado no histórico.

```
SPTA.exe --cli "C:\Extratos" [--banco bb|itau|bradesco|caixa] [--subpastas] [--executar] [--json]
python -m spta --cli <pasta ou arquivo> [...] [--banco <codigo>] [--subpastas] [--executar] [--json]
SPTA.exe --help | --version
```

Com `--json`, a saída é um único JSON com o plano de cada pasta (origem, destino, status, conta,
data, SHA-256, avisos) e, com `--executar`, o id da execução e os logs. Serve para integrações e
para comparar versões do SPTA.

Cada extrato é lido uma única vez por análise: o mesmo acesso dá o texto, o SHA-256 e a data da
regra D-1. Um arquivo que já está no destino só é lido quando tem o mesmo tamanho da origem.

### Execução agendada (Agendador de Tarefas do Windows)

`agendamento\registrar_tarefa.ps1` cria a tarefa **SPTA - Organizar extratos**. Ela roda
`SPTA.exe --cli <pasta> --executar` (sem janela) todo dia a partir das 07:30, a cada 30 minutos.
Só move o que estiver PRONTO. Se não houver arquivos, não cria processamento nem log CSV; só
registra a análise em **Eventos**.

O `build.bat` confere essa tarefa no fim do build. Se ela ainda não existir, ele pergunta se deve
agendar (S/N) e, com S, pede o caminho completo da pasta EDI. O caminho só segue para este script
se a pasta existir; senão o build pede de novo. Se a pasta tiver `001\EXTRATO`, `341\EXTRATO`
etc. dentro, o build usa `-PastaEDI`; se for uma pasta de extratos só, usa `-Pasta`. Enter cancela. Se a tarefa já existir, o
build não mexe nela.

```
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -Pasta "D:\Extratos"
  [-Exe C:\SPTA\SPTA.exe] [-Banco bb] [-Subpastas] [-HoraInicio 07:30] [-HoraFim 18:00]
  [-IntervaloMinutos 30] [-MesmoDeslogado]
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -PastaEDI "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI"
  [-Exe ...] [-Subpastas] [-HoraInicio 07:30] [-HoraFim 18:00] [-IntervaloMinutos 30] [-MesmoDeslogado]
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -Remover
```

Com `-PastaEDI`, a tarefa processa cada `<código do banco>\EXTRATO` que existir dentro da pasta EDI,
um depois do outro e cada um com o seu banco: `001` → `bb`, `341` → `itau`, `237` → `bradesco`,
`104` → `caixa`. Os extratos de cada banco são organizados dentro da própria pasta `EXTRATO`.
Enquanto o formato de arquivo de um banco não estiver cadastrado no SPTA (hoje só o BB tem), os
arquivos da pasta dele aparecem como ignorados e não são movidos.

> ⚠️ **`"D:\Extratos"` é só um exemplo.** Troque pelo caminho real da pasta onde chegam os `.RET`
> e **confirme que ele existe antes de registrar**. A pasta informada em `-Pasta` também é o
> destino: os extratos são organizados dentro dela, em `MM.AAAA\DD.MM\<conta>.txt`.

#### Antes de registrar: confirme o caminho

1. Teste o caminho exatamente como vai passá-lo. O resultado precisa ser `True`:

   ```powershell
   Test-Path -LiteralPath "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO"
   ```

2. Se der `False`, procure o nível errado com `Get-ChildItem`. Exemplo: no Google Drive, o drive
   compartilhado aparece como `arquivosfinanceiro` (tudo junto), não como `arquivos\financeiro`.
   Se o caminho não existir, o script avisa e mostra o último nível que existe e as pastas
   dentro dele.

3. Antes de agendar, simule a pasta com o executável (sem `--executar` nada é movido) e confira os
   destinos listados:

   ```powershell
   dist\SPTA\SPTA.exe --cli "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO" | Out-String
   ```

   Cada linha mostra `[status] arquivo.RET -> MM.AAAA\DD.MM\conta.txt`. Se não aparecer nada, a
   pasta não tem `.RET` para organizar. O `| Out-String` é necessário porque o `SPTA.exe` não tem
   console: sem ele, o PowerShell pode voltar ao prompt sem mostrar a saída.

4. Registre a tarefa com o caminho confirmado e teste uma vez:

   ```powershell
   powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -Pasta "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO"
   Start-ScheduledTask -TaskName 'SPTA - Organizar extratos'
   ```

   O resultado aparece em **Histórico** (se algo foi movido) e em **Eventos** (sempre).

Quando a pasta não está disponível na hora da execução, a tarefa grava um **erro** em
**Logs → Eventos**, e ele também aparece no resumo diário. A mensagem diferencia unidade inteira
fora do ar ("Unidade G: indisponível", com Drive fechado ou usuário deslogado) de pasta que não
existe.

**Unidades do Google Drive, OneDrive ou Dropbox** (ex.: `G:`) só existem com o usuário logado e o
aplicativo aberto. Não use `-MesmoDeslogado` com elas: o script recusa. O mesmo vale para unidades
de rede mapeadas. Para essas, use o caminho UNC (`\\servidor\pasta`).

Não há duas execuções ao mesmo tempo, e uma execução que travar é encerrada antes da seguinte.
O histórico fica no `spta.db` do usuário da tarefa, o mesmo que a janela mostra.

### Extratos faltando

```
SPTA.exe --pendencias [--dias 5] [--banco bb] [--json] | Out-String
```

Confere os últimos 5 dias úteis (até ontem) e lista as contas que deveriam ter extrato e não têm.
Uma conta é **esperada** num dia quando teve extrato em pelo menos 5 dos 10 dias úteis anteriores.
Assim, uma conta nova não gera alerta logo de cara, e uma conta encerrada para de alertar sozinha.
O dia considerado é o **do movimento**, lido de dentro do extrato. Não é o dia da pasta (regra
D-1). Os dias úteis já descontam sábados, domingos e feriados bancários nacionais, inclusive
Carnaval, Sexta-feira Santa e Corpus Christi, calculados pela data da Páscoa.
Cada conferência fica em **Logs → Eventos** como *Extrato faltando*.

A conferência usa o histórico local, então só enxerga o que foi processado neste computador e
usuário (o da tarefa agendada). Extratos processados antes desta versão também contam: a data e
as contas são lidas dos avisos gravados no histórico.

### Resumo diário por e-mail ou Teams

```
SPTA.exe --resumo [--horas 24]            mostra o resumo
SPTA.exe --resumo --enviar                mostra e envia pelos canais configurados
```

O resumo traz os processamentos do período, os arquivos com erro ou bloqueados, os erros
registrados e os extratos faltando. Para enviar todo dia, registre a tarefa com `-HoraResumo`:

```
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -PastaEDI "G:\...\EDI" -HoraResumo 18:00
```

Isso cria também a tarefa **SPTA - Resumo diário**, com o mesmo usuário. O `-Remover` remove as
duas tarefas.

**Configuração.** Crie `%LOCALAPPDATA%\SPTA\notificacao.json` com só os canais que for usar:

```json
{
  "email": {
    "servidor": "smtp.office365.com", "porta": 587, "seguranca": "starttls",
    "usuario": "automacao@empresa.com.br", "remetente": "automacao@empresa.com.br",
    "destinatarios": ["financeiro@empresa.com.br"], "credencial": "SPTA/SMTP"
  },
  "teams": { "webhook": "https://...logic.azure.com/workflows/..." },
  "enviar_sem_novidade": true
}
```

- **Senha do e-mail:** nunca vai no JSON. Grave no Gerenciador de Credenciais do Windows, logado
  com o usuário da tarefa: `cmdkey /generic:SPTA/SMTP /user:automacao@empresa.com.br /pass`. O
  comando pede a senha. Como alternativa, use a variável de ambiente `SPTA_SMTP_SENHA`.
- `seguranca`: `starttls` (porta 587), `ssl` (porta 465) ou `nenhuma` (relay interno **sem**
  `usuario`: com login, `nenhuma` é recusado para a senha não trafegar aberta). Qualquer outro
  valor é recusado (antes caía, sem aviso, em conexão sem criptografia).
- **Teams:** no canal, crie um fluxo do Workflows *"Postar em um canal quando uma solicitação de
  webhook for recebida"* e cole a URL em `webhook`. O resumo chega como um cartão.
- `enviar_sem_novidade: false` não envia nada nos dias sem processamento e sem alerta.
- Cada envio, com sucesso ou com falha, fica em **Logs → Eventos** como *Notificação*. Uma falha
  de envio não interrompe a tarefa.

### Saldos e lançamentos

Ao processar, o SPTA também lê os **valores** dos extratos BB (CNAB200 e CNAB240): saldo
anterior, lançamentos (valor com sinal, descrição e documento) e saldo final de cada conta. Tudo
em `Decimal`, sem arredondamento. Nos 34 extratos reais conferidos, todas as contas fecham
(saldo anterior + lançamentos = saldo final).

- O mesmo conteúdo (SHA-256) nunca conta duas vezes. Um processamento **desfeito** deixa de
  contar.
- Se a gravação dos valores falhar, os arquivos continuam organizados e o histórico gravado; a
  falha vira um aviso em Logs.
- **Continuidade:** o saldo final de um dia deve ser o saldo anterior do próximo dia com extrato
  da mesma conta. Quando não emenda (extrato faltando com movimento, arquivo trocado), aparece em
  `--saldos`, na página Lançamentos, na aba *Divergências* do XLSX e no resumo diário (últimos 15
  dias).

```
SPTA.exe --importar-valores "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO"
SPTA.exe --saldos --de 01/11/2026                         (confere a continuidade)
SPTA.exe --relatorio-saldos C:\Relatorios\saldos.xlsx --de 01/11/2026 --ate 30/11/2026
SPTA.exe --exportar-ofx C:\ERP\ofx --de 01/12/2026 --conta 7001-0
SPTA.exe --exportar-csv C:\Relatorios\lancamentos.csv
SPTA.exe --buscar "1.234,56"     ou     SPTA.exe --buscar "PGTO CARTAO" --json
```

O XLSX tem as abas **Saldos** (por conta e dia: saldo anterior, créditos, débitos, saldo final e
*Confere*), **Lançamentos** e **Divergências**. O OFX (versão 1.02) gera um arquivo por conta,
`<banco>_<conta>_<de>_<ate>.ofx`.

### Arquivamento de meses antigos

As pastas `MM.AAAA` mais antigas que os **últimos 3 meses** (o mês atual conta) podem ser
guardadas num zip `MM.AAAA.zip`, na mesma pasta. Pela interface: **Histórico → Arquivar
meses...**. Pela linha de comando:

```
SPTA.exe --arquivar "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO"   (só mostra)
SPTA.exe --arquivar "G:\Drives compartilhados\arquivosfinanceiro\VAN\EDI\001\EXTRATO" --manter-meses 6 --executar
```

- O zip é gravado com outro nome e **relido por inteiro**: cada arquivo precisa ter o mesmo
  SHA-256 do original. Só então ele recebe o nome final, e só então os originais são apagados.
  Uma falha antes disso não apaga nada.
- Um zip que já existe nunca é sobrescrito. Um arquivo alterado durante o arquivamento fica na
  pasta (a execução aparece como *Concluída com erros*).
- Dentro do zip vai o `SPTA_manifesto.json`, com nome, tamanho, data e SHA-256 de cada arquivo.
- No Histórico aparece como processo **Arquivamento**, com cada arquivo como *Arquivado*.
  **Desfazer** confere o SHA-256 do zip, devolve cada arquivo ao lugar com o conteúdo e a data
  originais (nunca sobrescreve) e só apaga o zip se todos voltaram.
- O zip não aparece no Processamento como "não é .RET". Os arquivos arquivados não contam como
  "já processado".

## Dados locais

O histórico, os eventos, as regras de nomenclatura, os favoritos e os monitores ficam num banco
**SQLite** local em `%LOCALAPPDATA%\SPTA\spta.db` (ou na pasta indicada pela variável de ambiente
`SPTA_DADOS`). O esquema é versionado e migrado automaticamente, com cópia de segurança
`spta.db.vN.bak` antes de cada migração. Os eventos guardam nomes, caminhos e motivos, **nunca o
conteúdo dos extratos**.

## Segurança

Varredura de segurança, correções aplicadas, riscos aceitos e recomendações: veja
[SECURITY.md](SECURITY.md). Os testes de regressão ficam em `tests/test_seguranca.py`.

## Licença

[MIT](LICENSE.md). As fontes embutidas seguem a SIL Open Font License (veja o LICENSE.md).

## Estrutura

```
src/spta/
  app.py            ponto de entrada (janela ou linha de comando)
  bancos.py         bancos atendidos e o modelo de arquivo de cada um
  leitores/         um módulo por layout: cnab200, cnab240, texto (+ _comum)
  dominio.py        entidades: ContaBancaria, Extrato, ItemPlano, Status
  formatacao.py     datas, agência e conta
  arquivos.py       leitura, hash, listagem e nome livre no disco
  nomenclatura.py   regras configuráveis de pasta e nome (padrão = regra original)
  planejador.py     monta o plano (simulação, não altera nada)
  validacao.py      classifica PRONTO / AVISO / BLOQUEADO e reconfere antes de executar
  servico.py        orquestra análise e processamento (hash, duplicidade, histórico, eventos)
  executor.py       aplica o plano (move/copia com conferência SHA-256)
  relatorio.py      log CSV de cada execução
  persistencia.py   banco SQLite local e migrações
  historico.py      histórico de execuções e arquivos
  desfazer.py       devolve os arquivos de uma execução ao caminho original
  eventos.py        logs detalhados da aplicação (INFO/WARNING/ERROR)
  painel.py         números operacionais calculados do histórico (por processo)
  renomeacao.py     renomeação de PDF no padrão EMPRESA - CONTRATO - n - MEDICAO - n - NF n
  monitoramento.py  monitores de pasta (detecção de .RET novos, sem processar)
  favoritos.py      pastas favoritas
  exportacao.py     exportação do histórico em CSV/XLSX (sem dependências)
  valores.py        saldos e lançamentos no banco local, busca e conferência de continuidade
  relatorios.py     relatório de saldos (XLSX), OFX por conta e CSV de lançamentos
  pendencias.py     extratos faltando (dias úteis, feriados bancários)
  notificacao.py    resumo diário por e-mail/Teams
  agendamento.py    consulta e controle das tarefas do Agendador do Windows
  cadastro.py       cadastro de contas: apelido, empresa e CNPJ ({EMPRESA} na nomenclatura)
  arquivamento.py   meses antigos em zip conferido (SHA-256), reversível pelo Histórico
  interface/
    cli.py          linha de comando
    gui.py          janela principal (menu lateral e páginas, tema claro/escuro)
    apresentacao.py regras visuais sem Tkinter (status, resumo, filtros, alertas)
    tarefas.py      execução em segundo plano (uma tarefa por vez)
    tema.py         cores, fontes, escala de DPI e estilos
    fontes.py       carga das fontes empacotadas
    icones.py       ícones (fonte de ícones do Windows)
    componentes/    botão, cartão, tabela, indicadores, filtros, editores de regra e monitor...
    paginas/        processamento, histórico, lançamentos, contas, painel, monitoramento, agendamento,
                    layouts, configurações, logs/eventos, ajuda
    assets/fontes/  Space Grotesk, Inter e JetBrains Mono + licenças OFL
    assets/icone/   logo do SPTA (spta.ico do .exe e da janela; spta.png do README)
tests/              testes automatizados (pytest), com dados sintéticos
iniciar_spta.py     entrada usada pelo PyInstaller
SPTA.spec           configuração do executável
build.bat           testes + geração do .exe no Windows
scripts/            criar_tag.ps1: tag git igual à versão do programa
```

Não há dependências externas em produção: só Python 3.10+ com Tkinter e SQLite, da biblioteca
padrão. As fontes vão empacotadas e os ícones usam a fonte de ícones do próprio Windows.

## Desenvolvimento

```
python -m pip install --require-hashes -r requirements-dev.txt   # dependências travadas (SHA-256)
python -m pip install --no-deps --no-build-isolation -e .
python -m pytest                 # testes
python -m ruff check src tests   # padrão de código
```

Para mudar ou atualizar dependências, edite o `pyproject.toml` e rode
`.\scripts\travar_dependencias.ps1` (`-Atualizar` sobe tudo para a última versão; precisa do
`uv`). Detalhes em [SECURITY.md](SECURITY.md) (S9).

## Gerar o .exe

- **Local (Windows):** `build.bat` instala as dependências (conferidas pelo SHA-256 do
  `requirements-dev.txt`), roda os testes e gera a pasta
  `dist\SPTA\` (`SPTA.exe` + `_internal`, sem console).
  - **Formato pasta**: abre em cerca de 1 s. No antigo arquivo único, cada abertura extraía
    ~15 MB de bibliotecas para a pasta temporária e levava ~30 s com o antivírus examinando.
  - **Instalar em outro lugar**: copie a pasta `dist\SPTA` **inteira** (ex.: para `C:\SPTA\`).
    O `SPTA.exe` sozinho, sem a `_internal` ao lado, não abre. A tarefa agendada usa
    `<pasta>\SPTA.exe` (`-Exe C:\SPTA\SPTA.exe`).
- **GitHub Actions** (`.github/workflows`):
  - `ci.yml` (push na `main`, pull requests, manual e toda segunda-feira): lint, auditoria das
    dependências (`pip-audit`), testes no Windows (Python 3.10 a 3.13) e no Linux, com
    cobertura. Depois gera a pasta `SPTA`, assina o `SPTA.exe` (se houver certificado nos
    secrets), faz um teste de fumaça e a deixa nos artifacts da execução. Todas as actions são
    fixadas pelo SHA do commit.
  - `release.yml` (tag `vX.Y.Z` igual a `__version__`): roda o CI inteiro e publica uma Release
    com `SPTA-windows.zip` (a pasta `SPTA` compactada), o seu SHA-256 e uma atestação de
    proveniência (confira com `gh attestation verify SPTA-windows.zip -R diego64/stpa`).
  - `dependabot.yml`: PRs mensais atualizando actions e dependências.

## Versão e tag do git

A versão do programa fica num lugar só: `__version__` em `src/spta/__init__.py`. A tag do git
precisa ser exatamente `v` + essa versão (ex.: `4.3.5` → `v4.3.5`). O `release.yml` recusa
publicar se as duas não baterem. Para não errar, crie a tag com o script, que lê a versão do
código:

```powershell
# 1. aumente __version__ em src\spta\__init__.py e faça o commit
# 2. crie a tag no commit atual (não envia nada)
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1
# 3. envie a tag; o release.yml publica a Release
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1 -Enviar
# conferir se o commit atual tem a tag certa
powershell -ExecutionPolicy Bypass -File scripts\criar_tag.ps1 -Verificar
```

O script não cria a tag se houver alterações sem commit, porque a tag marcaria um código
diferente da versão. Também não cria se a tag já existir em outro commit: nesse caso, aumente a
versão em vez de mover a tag.
