# Guia de uso do SPTA

[← Voltar ao README](../README.md)

- [Interface](#interface)
- [Linha de comando](#linha-de-comando)
- [Execução agendada](#execução-agendada)
- [Extratos faltando](#extratos-faltando)
- [Resumo diário por e-mail ou Teams](#resumo-diário-por-e-mail-ou-teams)
- [Saldos e lançamentos](#saldos-e-lançamentos)
- [Arquivamento de meses antigos](#arquivamento-de-meses-antigos)
- [Dados locais](#dados-locais)

> Os caminhos deste guia (`D:\Extratos`, `G:\Drives compartilhados\Financeiro\EDI`) são
> exemplos fictícios. Use o caminho real da sua pasta.

## Interface

O menu lateral pode ser recolhido. Há tema claro e escuro; ao abrir o programa e ao trocar o tema
aparece uma tela de carregamento com progresso.

- **Arquivos bancários**: escolha do banco; seleção de pasta, de arquivo(s) ou de caminhos
  digitados (separados por `;`); **Favoritos** de pastas; opção **Incluir subpastas**;
  indicadores; lista com pesquisa, filtros por Layout e Status, ordenação, seleção, **Copiar
  seleção** (cola no Excel) e detalhes por duplo clique. Cores: verde-limão = OK/pronto,
  laranja = aviso, vermelho = erro/bloqueado, cinza = ignorado. **Selecionar pasta...** abre o
  explorador mostrando só os `.RET`: entre na pasta e clique em qualquer extrato.
- **Renomear PDF**: renomeia `.pdf` no padrão `EMPRESA - CONTRATO - 1234 - MEDICAO - 1 - NF 12.pdf`,
  na mesma pasta. Campos: **Nome da empresa** (só letras e espaços, em MAIÚSCULAS), **Contrato**,
  **Medição** e **Nota fiscal** (só números). Bloqueia o que não é PDF, nome já existente e dois
  PDFs com o mesmo nome final; confere de novo antes de renomear; avisa conteúdo já renomeado
  (SHA-256). Fica no Histórico e pode ser desfeita.
- **Agendamento**: situação das tarefas do Agendador do Windows (última e próxima execução,
  resultado, pastas); **Executar agora**, **Pausar/Retomar** e **Registrar ou alterar**.
- **Monitoramento**: pastas vigiadas a cada 30 s a 1 h. Cada monitor pode **somente detectar**,
  **detectar e analisar** ou **preparar** os arquivos aptos (só depois de a cópia terminar). Os
  detectados vão para o processamento, onde você confere e confirma. Funciona em rede/VAN.
- **Histórico**: cada processamento ou renomeação, com filtros, paginação, detalhes por arquivo,
  **Desfazer**, exportação **CSV/XLSX** e **Arquivar meses...**.
- **Lançamentos**: busca por texto (ex.: `PGTO CARTAO`) ou valor (`1.234,56`), aviso de saldo que
  não emenda, exportação **Saldos (XLSX)**, **OFX por conta** e **Lançamentos (CSV)**, e
  **Importar pasta organizada...** (lê extratos antigos sem alterar nada).
- **Contas**: **apelido**, **empresa** e **CNPJ** (conferido pelos dígitos) de cada conta; viram
  as variáveis `{EMPRESA}`, `{APELIDO}` e `{CNPJ}` da nomenclatura.
- **Painel**: números do histórico por processo e período, agrupados (banco, layout, status,
  empresa, contrato), com gráfico por hora, dia ou mês.
- **Logs**: *Eventos do sistema* (INFO/WARNING/ERROR) e os CSV `SPTA_log_AAAAMMDD_HHMMSS.csv`.
- **Layouts**: o modelo de arquivo de cada banco e as posições lidas.
- **Configurações**: **regras de nomenclatura** com as variáveis `{ANO}`, `{AA}`, `{MES}`, `{DIA}`,
  `{CONTA}`, `{CONTA_COMPLETA}`, `{DV}`, `{AGENCIA}`, `{BANCO}`, `{SIGLA}`, `{LAYOUT}`, `{EMPRESA}`,
  `{APELIDO}` e `{CNPJ}` (ex.: `{EMPRESA}\{MES}.{ANO}\{DIA}.{MES}`). Se a regra usa um dado do
  cadastro que a conta não tem, o extrato fica **bloqueado** até o cadastro ser feito. A regra
  **Padrão SPTA** é fixa e reproduz a organização original.
- **Ajuda**: instruções básicas.

Análise, processamento e desfazer rodam em segundo plano: a janela não congela, o clique duplicado
é impedido e a janela não fecha no meio de uma operação. Atalhos: **F5** reanalisa, **Ctrl+F**
pesquisa, **Esc** limpa a pesquisa.

## Linha de comando

Aceita pastas e arquivos misturados. Sem `--executar`, apenas simula; com `--executar`, o
processamento também vai para o histórico.

```
SPTA.exe --cli "D:\Extratos" [--banco bb|itau|bradesco|caixa] [--subpastas] [--executar] [--json]
python -m spta --cli <pasta ou arquivo> [...] [--banco <codigo>] [--subpastas] [--executar] [--json]
SPTA.exe --help | --version
```

Com `--json`, a saída é um único JSON com o plano de cada pasta (origem, destino, status, conta,
data, SHA-256, avisos) e, com `--executar`, o id da execução e os logs. O `SPTA.exe` não tem
console: no PowerShell, termine o comando com `| Out-String` para ver a saída.

## Execução agendada

`agendamento\registrar_tarefa.ps1` cria a tarefa **SPTA - Organizar extratos**, que roda
`SPTA.exe --cli <pasta> --executar` todo dia das 07:30 em diante, a cada 30 minutos. Só move o que
estiver PRONTO; sem arquivos, só registra a análise em **Eventos**. O `build.bat` oferece registrar
a tarefa no fim do build, e a página **Agendamento** faz o mesmo pela interface.

```
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -Pasta "D:\Extratos"
  [-Exe C:\SPTA\SPTA.exe] [-Banco bb] [-Subpastas] [-HoraInicio 07:30] [-HoraFim 18:00]
  [-IntervaloMinutos 30] [-MesmoDeslogado] [-HoraResumo 18:00]
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -PastaEDI "G:\Drives compartilhados\Financeiro\EDI"
powershell -ExecutionPolicy Bypass -File agendamento\registrar_tarefa.ps1 -Remover
```

- `-Pasta` é também o destino: os extratos são organizados dentro dela.
- `-PastaEDI` processa cada `<código do banco>\EXTRATO` que existir (`001` → `bb`, `341` → `itau`,
  `237` → `bradesco`, `104` → `caixa`), cada um com o seu banco. Banco sem formato cadastrado
  (hoje só o BB tem) aparece como ignorado.
- **Antes de registrar, confirme o caminho:** `Test-Path -LiteralPath "<pasta>"` precisa dar
  `True` (se não existir, o script mostra o último nível que existe). Depois simule com
  `SPTA.exe --cli "<pasta>" | Out-String` e confira os destinos; por fim, registre e teste com
  `Start-ScheduledTask -TaskName 'SPTA - Organizar extratos'`.
- Pasta indisponível na hora da execução vira **erro** em **Logs → Eventos** e no resumo diário,
  diferenciando unidade fora do ar de pasta inexistente.
- **Google Drive, OneDrive, Dropbox e unidades mapeadas** só existem com o usuário logado: não use
  `-MesmoDeslogado` com elas (o script recusa). Para rede, prefira o caminho UNC (`\\servidor\pasta`).
- Não há duas execuções ao mesmo tempo; uma execução travada é encerrada antes da seguinte.

## Extratos faltando

```
SPTA.exe --pendencias [--dias 5] [--banco bb] [--json] | Out-String
```

Confere os últimos 5 dias úteis (até ontem) e lista as contas que deveriam ter extrato e não têm.
Uma conta é **esperada** num dia quando teve extrato em pelo menos 5 dos 10 dias úteis anteriores
(conta nova não alerta de cara; conta encerrada para de alertar). Vale o dia **do movimento**,
lido do extrato, descontando fins de semana e feriados bancários nacionais. Usa o histórico local:
só enxerga o que foi processado neste computador e usuário.

## Resumo diário por e-mail ou Teams

```
SPTA.exe --resumo [--horas 24]            mostra o resumo
SPTA.exe --resumo --enviar                mostra e envia pelos canais configurados
```

O resumo traz processamentos, arquivos com erro ou bloqueados, erros registrados e extratos
faltando. Para enviar todo dia, registre a tarefa com `-HoraResumo 18:00` (cria **SPTA - Resumo
diário**). Configuração em `%LOCALAPPDATA%\SPTA\notificacao.json`, só com os canais usados:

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

- **A senha nunca vai no JSON.** Grave no Gerenciador de Credenciais, logado com o usuário da
  tarefa: `cmdkey /generic:SPTA/SMTP /user:automacao@empresa.com.br /pass` (alternativa: variável
  `SPTA_SMTP_SENHA`).
- `seguranca`: `starttls` (587), `ssl` (465) ou `nenhuma` (só relay interno **sem** `usuario`).
- **Teams:** crie no canal um fluxo do Workflows *"Postar em um canal quando uma solicitação de
  webhook for recebida"* e cole a URL em `webhook`.
- Cada envio fica em **Logs → Eventos**; uma falha de envio não interrompe a tarefa.

## Saldos e lançamentos

Ao processar, o SPTA lê os **valores** dos extratos BB (CNAB200 e CNAB240): saldo anterior,
lançamentos e saldo final de cada conta, em `Decimal`. O mesmo conteúdo (SHA-256) nunca conta
duas vezes, e um processamento desfeito deixa de contar. Quando o saldo final de um dia não emenda
com o saldo anterior do próximo, aparece em `--saldos`, em Lançamentos, na aba *Divergências* do
XLSX e no resumo diário.

```
SPTA.exe --importar-valores "D:\Extratos"
SPTA.exe --saldos --de 01/11/2026
SPTA.exe --relatorio-saldos C:\Relatorios\saldos.xlsx --de 01/11/2026 --ate 30/11/2026
SPTA.exe --exportar-ofx C:\ERP\ofx --de 01/12/2026 --conta 7001-0
SPTA.exe --exportar-csv C:\Relatorios\lancamentos.csv
SPTA.exe --buscar "1.234,56"     ou     SPTA.exe --buscar "PGTO CARTAO" --json
```

## Arquivamento de meses antigos

As pastas `MM.AAAA` mais antigas que os **últimos 3 meses** podem virar `MM.AAAA.zip`, na mesma
pasta (**Histórico → Arquivar meses...** ou pela linha de comando):

```
SPTA.exe --arquivar "D:\Extratos"                                  (só mostra)
SPTA.exe --arquivar "D:\Extratos" --manter-meses 6 --executar
```

O zip é relido por inteiro e cada arquivo conferido por SHA-256 antes de os originais serem
apagados; zip existente nunca é sobrescrito; dentro vai o `SPTA_manifesto.json`. **Desfazer** no
Histórico devolve cada arquivo ao lugar (com conteúdo e data originais) e só apaga o zip se todos
voltaram.

## Dados locais

Histórico, eventos, regras, favoritos, monitores, cadastro de contas e valores ficam num SQLite
local em `%LOCALAPPDATA%\SPTA\spta.db` (ou na pasta da variável `SPTA_DADOS`). O esquema é migrado
automaticamente, com cópia `spta.db.vN.bak` antes de cada migração. Os eventos guardam nomes,
caminhos e motivos, **nunca o conteúdo dos extratos**. Nada disso vai para o repositório.
