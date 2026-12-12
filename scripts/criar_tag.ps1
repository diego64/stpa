<# =================================================================================================
 *  SPTA | scripts/criar_tag.ps1 — cria a tag git igual à versão do programa (v<__version__>)
 *  Versão     → lida de src/spta/__init__.py (__version__ = "4.3.5" → tag v4.3.5)
 *  Criar      → .\scripts\criar_tag.ps1            (tag anotada no commit atual; não envia)
 *  Enviar     → .\scripts\criar_tag.ps1 -Enviar    (cria e faz git push <remoto> v<versão>)
 *  Conferir   → .\scripts\criar_tag.ps1 -Verificar (só diz se o commit atual tem a tag certa)
 *  Bloqueios  → alterações não commitadas (a tag marcaria um código diferente da versão) e
 *               tag já existente em outro commit (aumente a versão em vez de mover a tag)
 *  Obs: o release.yml confere a mesma regra (tag == __version__) antes de publicar.
 *  ============================================================================================ #>

[CmdletBinding(DefaultParameterSetName = "Criar")]
param(
    [Parameter(ParameterSetName = "Criar")]
    [switch]$Enviar,

    [Parameter(ParameterSetName = "Criar")]
    [string]$Remoto = "origin",

    [Parameter(ParameterSetName = "Verificar", Mandatory = $true)]
    [switch]$Verificar
)

# Sem "Stop": no Windows PowerShell 5.1 a saída de erro do git viraria exceção.
# Os erros são tratados pelo código de saída ($LASTEXITCODE).
$Raiz = Split-Path -Parent $PSScriptRoot
$ArquivoVersao = Join-Path $Raiz "src\spta\__init__.py"

function Stop-Script([string]$Mensagem) {
    Write-Host "ERRO: $Mensagem" -ForegroundColor Red
    exit 1
}

function Invoke-Git {
    $saida = & git -C $Raiz @args 2>$null
    return [pscustomobject]@{ Saida = $saida; Ok = ($LASTEXITCODE -eq 0) }
}

# --- versão do programa -----------------------------------------------------------------------
if (-not (Test-Path -LiteralPath $ArquivoVersao)) {
    Stop-Script "não encontrei $ArquivoVersao"
}
$conteudo = Get-Content -LiteralPath $ArquivoVersao -Raw -Encoding UTF8
if ($conteudo -notmatch '__version__\s*=\s*"([^"]+)"') {
    Stop-Script "não encontrei __version__ em $ArquivoVersao"
}
$Versao = $Matches[1]
$Tag = "v$Versao"

# --- repositório ------------------------------------------------------------------------------
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Stop-Script "git não está instalado ou não está no PATH"
}
if (-not (Invoke-Git rev-parse --is-inside-work-tree).Ok) {
    Stop-Script "$Raiz não é um repositório git"
}
$commitAtual = (Invoke-Git rev-parse HEAD).Saida
if (-not $commitAtual) {
    Stop-Script "o repositório ainda não tem commits"
}
$tagExistente = Invoke-Git rev-parse -q --verify "refs/tags/$Tag^{commit}"
$tagNoCommitAtual = $tagExistente.Ok -and ($tagExistente.Saida -eq $commitAtual)

# --- só conferir ------------------------------------------------------------------------------
if ($Verificar) {
    $tagsDoCommit = @((Invoke-Git tag --points-at HEAD).Saida) | Where-Object { $_ }
    Write-Host "Versão do programa: $Versao (tag esperada: $Tag)"
    Write-Host ("Tags do commit atual: " + $(if ($tagsDoCommit) { $tagsDoCommit -join ", " } else { "nenhuma" }))
    if ($tagNoCommitAtual) {
        Write-Host "OK: a tag $Tag está no commit atual." -ForegroundColor Green
        exit 0
    }
    if ($tagExistente.Ok) {
        Stop-Script "a tag $Tag existe, mas em outro commit ($($tagExistente.Saida.Substring(0, 7)))"
    }
    Stop-Script "a tag $Tag ainda não existe. Rode .\scripts\criar_tag.ps1 para criá-la."
}

# --- criar ------------------------------------------------------------------------------------
if ($tagNoCommitAtual) {
    Write-Host "A tag $Tag já está no commit atual. Nada a criar." -ForegroundColor Green
} else {
    if ($tagExistente.Ok) {
        Stop-Script ("a tag $Tag já existe em outro commit ($($tagExistente.Saida.Substring(0, 7))). " +
                     "Aumente __version__ em src\spta\__init__.py em vez de mover a tag.")
    }
    $pendentes = (Invoke-Git status --porcelain).Saida
    if ($pendentes) {
        Stop-Script ("há alterações não commitadas. Faça o commit antes: a tag $Tag precisa " +
                     "marcar exatamente o código da versão $Versao.")
    }
    & git -C $Raiz tag -a $Tag -m "SPTA $Tag"  # sem esconder a mensagem do git
    if ($LASTEXITCODE -ne 0) {
        Stop-Script ("o git não conseguiu criar a tag $Tag (veja a mensagem acima; a tag " +
                     "anotada exige git config user.name e user.email)")
    }
    Write-Host "Tag $Tag criada no commit $($commitAtual.Substring(0, 7))." -ForegroundColor Green
}

# --- enviar -----------------------------------------------------------------------------------
if ($Enviar) {
    & git -C $Raiz push $Remoto $Tag
    if ($LASTEXITCODE -ne 0) {
        Stop-Script "falha ao enviar a tag $Tag para '$Remoto'"
    }
    Write-Host "Tag $Tag enviada para '$Remoto'. O release.yml publica a Release." -ForegroundColor Green
} else {
    Write-Host "Para publicar: git push $Remoto $Tag   (ou rode de novo com -Enviar)"
}
