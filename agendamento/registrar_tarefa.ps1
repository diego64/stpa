
<# =================================================================================================
 *  SPTA | agendamento/registrar_tarefa.ps1 — agenda o SPTA no Agendador de Tarefas do Windows
 *  Registrar  → .\registrar_tarefa.ps1 -Pasta "D:\Extratos" [-Exe ...] [-Banco bb] [-Subpastas]
 *  Pasta EDI  → .\registrar_tarefa.ps1 -PastaEDI "G:\...\VAN\EDI": uma ação por <COMPE>\EXTRATO
 *               existente (001 → bb, 341 → itau, 237 → bradesco, 104 → caixa), em sequência
 *  Horário    → todo dia a partir de -HoraInicio (07:30), a cada -IntervaloMinutos (30)
 *  Janela     → -HoraFim "18:00" limita o dia; sem ele repete o dia inteiro
 *  Deslogado  → -MesmoDeslogado pede a senha e roda mesmo sem ninguém logado
 *  Resumo     → -HoraResumo "18:00" cria também "SPTA - Resumo diário" (--resumo --enviar)
 *  Remover    → .\registrar_tarefa.ps1 -Remover (remove as duas tarefas)
 *  Obs: executa SPTA.exe --cli <pasta> --executar (sem janela). Só move o que estiver PRONTO;
 *  sem arquivos, não grava nada. Histórico e eventos ficam no spta.db do usuário da tarefa.
 *  ============================================================================================ #>

[CmdletBinding(DefaultParameterSetName = "Registrar")]
param(
    [Parameter(ParameterSetName = "Registrar", Mandatory = $true)]
    [string]$Pasta,

    [Parameter(ParameterSetName = "EDI", Mandatory = $true)]
    [string]$PastaEDI,

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [string]$Exe,

    [Parameter(ParameterSetName = "Registrar")]
    [ValidateSet("bb", "itau", "bradesco", "caixa")]
    [string]$Banco = "bb",

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [switch]$Subpastas,

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [string]$HoraInicio = "07:30",

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [string]$HoraFim = "",

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [ValidateRange(1, 1440)]
    [int]$IntervaloMinutos = 30,

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [switch]$MesmoDeslogado,

    [Parameter(ParameterSetName = "Remover", Mandatory = $true)]
    [switch]$Remover,

    [Parameter(ParameterSetName = "Registrar")]
    [Parameter(ParameterSetName = "EDI")]
    [string]$HoraResumo = "",

    [string]$NomeTarefa = "SPTA - Organizar extratos",

    [string]$NomeTarefaResumo = "SPTA - Resumo diário"
)

$ErrorActionPreference = "Stop"

# --- define o executável padrão ---------------------------------------------------------------
# Calcula o caminho depois da inicialização dos parâmetros.
if (-not $Exe) {
    $RaizProjeto = Split-Path -Parent $PSScriptRoot
    $Exe = Join-Path $RaizProjeto "dist\SPTA\SPTA.exe"  # formato pasta (SPTA.exe + _internal)
}

# --- remover tarefa ----------------------------------------------------------------------------
if ($Remover) {
    Unregister-ScheduledTask -TaskName $NomeTarefa -Confirm:$false
    Write-Host "Tarefa '$NomeTarefa' removida."

    if (Get-ScheduledTask -TaskName $NomeTarefaResumo -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $NomeTarefaResumo -Confirm:$false
        Write-Host "Tarefa '$NomeTarefaResumo' removida."
    }
    exit 0
}

if ($HoraResumo) {  # valida antes de registrar qualquer coisa
    $null = [datetime]::ParseExact($HoraResumo, "HH:mm", $null)
}

# --- conferências antes de registrar -------------------------------------------------------------
if (-not (Test-Path -LiteralPath $Exe -PathType Leaf)) {
    throw "Executável não encontrado: $Exe"
}

$Exe = (Resolve-Path -LiteralPath $Exe).Path

function Resolve-PastaExistente([string]$Caminho) {
    if (-not (Test-Path -LiteralPath $Caminho -PathType Container)) {
        # desce o caminho até o primeiro nível que não existe e mostra o que há no nível anterior
        $existente = $Caminho.TrimEnd('\')
        while ($existente -and -not (Test-Path -LiteralPath $existente -PathType Container)) {
            $existente = Split-Path -Parent $existente
        }

        $mensagem = "Pasta não encontrada: $Caminho"

        if ($existente) {
            $conteudo = Get-ChildItem -LiteralPath $existente -Directory -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty Name
            $mensagem += "`nÚltimo nível que existe: $existente"
            $mensagem += "`nPastas dentro dele: $(if ($conteudo) { $conteudo -join ', ' } else { '(nenhuma)' })"
        }

        throw $mensagem
    }

    return (Resolve-Path -LiteralPath $Caminho).ProviderPath
}

# --- pastas a processar: uma ação da tarefa para cada (pasta, banco) ----------------------------
# código COMPE da pasta (EDI\<COMPE>\EXTRATO) → banco do SPTA (--banco)
$CompeParaBanco = [ordered]@{ "001" = "bb"; "341" = "itau"; "237" = "bradesco"; "104" = "caixa" }
$alvos = @()

if ($PastaEDI) {
    $PastaEDI = Resolve-PastaExistente $PastaEDI

    foreach ($compe in $CompeParaBanco.Keys) {
        $extrato = Join-Path $PastaEDI "$compe\EXTRATO"
        if (Test-Path -LiteralPath $extrato -PathType Container) {
            $alvos += [pscustomobject]@{ Pasta = $extrato; Banco = $CompeParaBanco[$compe] }
        }
    }

    if (-not $alvos) {
        $esperadas = ($CompeParaBanco.Keys | ForEach-Object { "$_\EXTRATO" }) -join ", "
        throw "Nenhuma pasta de extratos em $PastaEDI. Esperado ao menos uma destas: $esperadas"
    }
} else {
    $alvos += [pscustomobject]@{ Pasta = (Resolve-PastaExistente $Pasta); Banco = $Banco }
}

if ($MesmoDeslogado) {
    foreach ($alvo in $alvos) {
        if ($alvo.Pasta -notmatch '^[A-Za-z]:') {
            continue
        }

        $letra = $alvo.Pasta.Substring(0, 2)

        if ((Get-PSDrive -Name $alvo.Pasta.Substring(0, 1)).DisplayRoot) {
            throw "A unidade $letra é mapeada e não existe sem login. Use o caminho UNC (\\servidor\pasta)."
        }

        $rotulo = (New-Object -ComObject Scripting.FileSystemObject).GetDrive($letra).VolumeName
        if ($rotulo -match 'Google Drive|OneDrive|Dropbox') {
            throw "A unidade $letra é do $rotulo e só existe com o usuário logado. Registre sem -MesmoDeslogado."
        }
    }
}

$inicio = [datetime]::ParseExact($HoraInicio, "HH:mm", $null)

if ($HoraFim) {
    $fim = [datetime]::ParseExact($HoraFim, "HH:mm", $null)

    if ($fim -le $inicio) {
        throw "-HoraFim deve ser depois de -HoraInicio."
    }

    $duracao = ($fim - $inicio) + (New-TimeSpan -Minutes 1)
} else {
    $duracao = New-TimeSpan -Days 1
}

# --- ações: SPTA.exe --cli <pasta> --banco <banco> --executar, uma por pasta, em sequência -------
$acoes = foreach ($alvo in $alvos) {
    # Barra no fim (ex.: D:\) antes da aspa vira \" na linha de comando do Windows: a aspa
    # deixaria de fechar e --banco/--executar entrariam no caminho. "D:\." é a mesma pasta.
    $pastaArgumento = $alvo.Pasta
    if ($pastaArgumento.EndsWith('\')) {
        $pastaArgumento += '.'
    }
    if ($pastaArgumento.Contains('"')) {
        throw "Caminho com aspas não é aceito: $pastaArgumento"
    }
    $argumentos = "--cli `"$pastaArgumento`" --banco $($alvo.Banco) --executar"

    if ($Subpastas) {
        $argumentos += " --subpastas"
    }

    $alvo | Add-Member -NotePropertyName Argumentos -NotePropertyValue $argumentos

    New-ScheduledTaskAction `
        -Execute $Exe `
        -Argument $argumentos `
        -WorkingDirectory (Split-Path $Exe)
}

# --- gatilho: diário, repetindo no intervalo -----------------------------------------------------
$gatilho = New-ScheduledTaskTrigger -Daily -At $inicio

$repeticao = New-ScheduledTaskTrigger -Once -At $inicio `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervaloMinutos) `
    -RepetitionDuration $duracao

$gatilho.Repetition = $repeticao.Repetition
$gatilho.StartBoundary = $inicio.ToString("s")

# --- configurações: nunca duas ao mesmo tempo; mata se travar ------------------------------------
$limite = New-TimeSpan -Minutes ([Math]::Max(1, $IntervaloMinutos - 5))

$config = New-ScheduledTaskSettingsSet `
    -MultipleInstances IgnoreNew `
    -StartWhenAvailable `
    -ExecutionTimeLimit $limite `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

$usuario = "$env:USERDOMAIN\$env:USERNAME"

$registro = @{
    TaskName    = $NomeTarefa
    Description = "SPTA: organiza os extratos .RET de " +
                  (($alvos | ForEach-Object { "$($_.Pasta) (banco $($_.Banco))" }) -join "; ") + "."
    Action      = $acoes
    Trigger     = $gatilho
    Settings    = $config
    Force       = $true
}

if ($MesmoDeslogado) {
    $credencial = Get-Credential `
        -UserName $usuario `
        -Message "Senha do Windows para rodar o SPTA deslogado"

    $registro.User = $credencial.UserName
    $registro.Password = $credencial.GetNetworkCredential().Password
} else {
    $registro.Principal = New-ScheduledTaskPrincipal `
        -UserId $usuario `
        -LogonType Interactive
}

Register-ScheduledTask @registro | Out-Null

$fimTexto = if ($HoraFim) {
    "até $HoraFim"
} else {
    "o dia todo"
}

Write-Host ""
Write-Host "Tarefa '$NomeTarefa' registrada com sucesso!"
Write-Host "  Executável: $Exe"
foreach ($alvo in $alvos) {
    Write-Host "  Pasta: $($alvo.Pasta)  (banco $($alvo.Banco))"
    Write-Host "    Argumentos: $($alvo.Argumentos)"
}
Write-Host "  Horário: todo dia a partir de $HoraInicio"
Write-Host "  Intervalo: a cada $IntervaloMinutos minutos"
Write-Host "  Janela: $fimTexto"
Write-Host ""
Write-Host "Testar agora:"
Write-Host "Start-ScheduledTask -TaskName '$NomeTarefa'"

# --- resumo diário (opcional): SPTA.exe --resumo --enviar, uma vez por dia --------------------
if ($HoraResumo) {
    $horaDoResumo = [datetime]::ParseExact($HoraResumo, "HH:mm", $null)

    $registroResumo = @{
        TaskName    = $NomeTarefaResumo
        Description = "SPTA: envia o resumo do dia (processamentos, erros e extratos faltando)."
        Action      = New-ScheduledTaskAction -Execute $Exe -Argument "--resumo --enviar" `
                          -WorkingDirectory (Split-Path $Exe)
        Trigger     = New-ScheduledTaskTrigger -Daily -At $horaDoResumo
        Settings    = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
                          -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
                          -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Force       = $true
    }
    foreach ($chave in "User", "Password", "Principal") {  # mesmo usuário da tarefa principal
        if ($registro.ContainsKey($chave)) {
            $registroResumo[$chave] = $registro[$chave]
        }
    }

    Register-ScheduledTask @registroResumo | Out-Null

    Write-Host ""
    Write-Host "Tarefa '$NomeTarefaResumo' registrada: todo dia às $HoraResumo."
    Write-Host "  Configure o envio em $env:LOCALAPPDATA\SPTA\notificacao.json (veja o README)."
}
