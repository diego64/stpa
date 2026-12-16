<# =================================================================================================
 *  SPTA | scripts/travar_dependencias.ps1 — regenera o requirements-dev.txt (versões + SHA-256)
 *  Entrada     → extras "dev" e "web" (pywebview) do pyproject.toml + requirements-dev.in
 *  Saída       → requirements-dev.txt universal (Windows/Linux, Python 3.10+), com hash de cada
 *                arquivo; o CI e o build.bat instalam com pip --require-hashes
 *  Atualizar   → .\scripts\travar_dependencias.ps1            (mantém as versões já travadas)
 *                .\scripts\travar_dependencias.ps1 -Atualizar (sobe tudo para a última versão)
 *  Obs: precisa do uv (python -m pip install uv). Rode depois de mudar as dependências no
 *       pyproject.toml; o Dependabot também abre PRs mensais atualizando o arquivo.
 *  ============================================================================================ #>

[CmdletBinding()]
param(
    [switch]$Atualizar
)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "ERRO: uv não encontrado. Instale com: python -m pip install uv" -ForegroundColor Red
    exit 1
}

$argumentos = @("pip", "compile", "pyproject.toml", "requirements-dev.in",
                "--extra", "dev", "--extra", "web",
                "--universal", "--generate-hashes", "--python-version", "3.10",
                "-o", "requirements-dev.txt")
if ($Atualizar) {
    $argumentos += "--upgrade"
}

Push-Location $Raiz
try {
    & uv @argumentos
    if ($LASTEXITCODE -ne 0) {
        # rede corporativa com inspeção TLS: tente de novo usando os certificados do Windows
        & uv @argumentos --system-certs
    }
    if ($LASTEXITCODE -ne 0) {
        throw "uv pip compile terminou com código $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

Write-Host "OK: requirements-dev.txt atualizado. Confira o diff e rode os testes." -ForegroundColor Green
