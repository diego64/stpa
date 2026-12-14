<# =================================================================================================
 *  SPTA | scripts/proteger_repositorio.ps1 — liga as proteções de segurança do repositório GitHub
 *  Branch main → PR obrigatório (sem aprovação mínima: projeto de um só mantenedor), CI verde
 *                em todos os jobs, branch atualizada, conversas resolvidas, sem force-push e
 *                sem apagar; vale também para administradores
 *  Segredos    → secret scanning + push protection (bloqueia push com token/senha)
 *  Dependências → alertas do Dependabot + PRs automáticos de correção de segurança
 *  Relatos     → "Report a vulnerability" (relato privado, citado no SECURITY.md)
 *  Uso         → .\scripts\proteger_repositorio.ps1 [-Repositorio dono/repo] [-Simular]
 *  Obs: precisa do GitHub CLI logado com permissão de administrador no repositório
 *       (winget install GitHub.cli; gh auth login). -Simular só mostra o que seria enviado.
 *       Pode rodar de novo a qualquer momento: cada chamada só define o estado final.
 *  ============================================================================================ #>

[CmdletBinding()]
param(
    [string]$Repositorio = "",
    [string]$Branch = "main",
    [switch]$Simular
)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot

# Nomes exatos dos jobs do .github/workflows/ci.yml (são os "status checks" exigidos).
# Ao mudar a matriz ou o nome de um job no ci.yml, atualize esta lista e rode de novo.
$ChecksObrigatorios = @(
    "Lint (ruff)",
    "Auditoria de dependências (pip-audit)",
    "Testes (windows-latest, Python 3.10)",
    "Testes (windows-latest, Python 3.11)",
    "Testes (windows-latest, Python 3.12)",
    "Testes (windows-latest, Python 3.13)",
    "Testes (ubuntu-latest, Python 3.12)",
    "Gerar SPTA.exe"
)

function Get-RepositorioDoGit {
    $url = & git -C $Raiz remote get-url origin 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $url) {
        throw "não encontrei o remoto 'origin'; informe -Repositorio dono/repo"
    }
    if ($url -notmatch 'github\.com[:/](?<repo>[^/]+/[^/]+?)(\.git)?$') {
        throw "o remoto 'origin' não é do GitHub: $url"
    }
    return $Matches.repo
}

function Invoke-GitHub([string]$Metodo, [string]$Caminho, $Corpo = $null) {
    $endereco = if ($Caminho) { "repos/$Repositorio/$Caminho" } else { "repos/$Repositorio" }
    $descricao = "$Metodo /$endereco"
    $json = if ($null -ne $Corpo) { $Corpo | ConvertTo-Json -Depth 10 } else { $null }
    if ($Simular) {
        Write-Host "[simulação] $descricao" -ForegroundColor Yellow
        if ($json) { Write-Host $json }
        return
    }
    $argumentos = @("api", "--method", $Metodo, $endereco,
                    "-H", "Accept: application/vnd.github+json", "--silent")
    $arquivo = $null
    if ($json) {
        # arquivo UTF-8 sem BOM: o PowerShell 5.1 estragaria os acentos num pipe para o gh
        $arquivo = [IO.Path]::GetTempFileName()
        [IO.File]::WriteAllText($arquivo, $json, (New-Object Text.UTF8Encoding $false))
        $argumentos += @("--input", $arquivo)
    }
    try {
        & gh @argumentos
        if ($LASTEXITCODE -ne 0) {
            throw "falhou: $descricao (código $LASTEXITCODE)"
        }
    } finally {
        if ($arquivo) { Remove-Item $arquivo -Force -ErrorAction SilentlyContinue }
    }
    Write-Host "OK: $descricao" -ForegroundColor Green
}

if (-not $Repositorio) {
    $Repositorio = Get-RepositorioDoGit
}
if (-not $Simular) {
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
        throw "GitHub CLI não encontrado. Instale com: winget install GitHub.cli; depois: gh auth login"
    }
    & gh auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI sem login. Rode: gh auth login"
    }
}
Write-Host "Repositório: $Repositorio (branch $Branch)"

# --- relato privado de vulnerabilidades e Dependabot ---------------------------------------------
Invoke-GitHub PUT "private-vulnerability-reporting"
Invoke-GitHub PUT "vulnerability-alerts"
Invoke-GitHub PUT "automated-security-fixes"

# --- secret scanning + push protection -----------------------------------------------------------
Invoke-GitHub PATCH "" @{
    security_and_analysis = @{
        secret_scanning                 = @{ status = "enabled" }
        secret_scanning_push_protection = @{ status = "enabled" }
    }
}

# --- proteção da branch principal ----------------------------------------------------------------
Invoke-GitHub PUT "branches/$Branch/protection" @{
    required_status_checks           = @{
        strict = $true    # a branch do PR precisa estar atualizada com a main
        checks = @($ChecksObrigatorios | ForEach-Object { @{ context = $_ } })
    }
    enforce_admins                   = $true
    required_pull_request_reviews    = @{
        required_approving_review_count = 0   # um só mantenedor: PR obrigatório, aprovação não
        dismiss_stale_reviews           = $true
    }
    restrictions                     = $null
    allow_force_pushes               = $false
    allow_deletions                  = $false
    required_conversation_resolution = $true
}

Write-Host ""
if ($Simular) {
    Write-Host "Simulação concluída: nada foi alterado em $Repositorio." -ForegroundColor Yellow
} else {
    Write-Host "Proteções aplicadas em $Repositorio." -ForegroundColor Green
}
Write-Host "Para assinar o SPTA.exe no CI, crie os secrets SPTA_CERTIFICADO_PFX (base64 do .pfx) e"
Write-Host "SPTA_CERTIFICADO_SENHA em Settings > Secrets and variables > Actions (veja SECURITY.md)."
