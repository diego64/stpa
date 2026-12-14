"""=================================================================================================
 *  SPTA | scripts/verificar_segredos.py — barra segredos e dados reais antes de irem para o git
 *  Arquivos  → bloqueia tipos que só existem com dado real ou credencial (.RET, .db, .csv, .xlsx,
 *              .pdf, .ofx, .zip, .pfx, .pem, .key, .env, notificacao.json) e arquivos > 5 MB
 *  Conteúdo  → chave privada, token do GitHub/AWS/Slack/OpenAI, webhook do Teams/Logic Apps
 *              com assinatura, senha escrita no código e termos proibidos locais
 *  Termos    → lista PRIVADA, fora do repositório (nomes de empresa, pastas internas, contas):
 *              um termo por linha em .git/info/termos-proibidos.txt ou no arquivo apontado por
 *              SPTA_TERMOS_PROIBIDOS; nunca versionada (senão ela mesma vazaria os termos)
 *  Uso       → python scripts/verificar_segredos.py            (todos os arquivos versionados)
 *              python scripts/verificar_segredos.py --staged   (só o que vai no commit: hook)
 *  Exceção   → linha com "verificar-segredos: ignorar" (exemplo fictício conferido)
 *  Obs: sem dependências; código de saída 1 quando acha algo. Ativar o hook uma vez por clone:
 *       git config core.hooksPath .githooks
 *  ============================================================================================ """
from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

LIMITE_BYTES = 5 * 1024 * 1024
MARCA_IGNORAR = "verificar-segredos: ignorar"

EXTENSOES_PROIBIDAS = {
    ".ret": "extrato bancário", ".ofx": "extrato bancário", ".db": "banco local",
    ".db-journal": "banco local", ".db-wal": "banco local", ".db-shm": "banco local",
    ".sqlite": "banco local", ".sqlite3": "banco local", ".csv": "planilha/log com dados",
    ".xlsx": "planilha com dados", ".pdf": "documento", ".zip": "pacote/arquivamento",
    ".pfx": "certificado com chave privada", ".p12": "certificado com chave privada",
    ".pem": "chave/certificado", ".key": "chave privada", ".env": "variáveis com segredos",
}
NOMES_PROIBIDOS = {"notificacao.json": "configuração com e-mail/webhook reais",
                   "spta.db": "banco local", ".env": "variáveis com segredos"}

PADROES = [
    ("chave privada", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("token do GitHub", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|"
                                   r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("chave da AWS", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("token do Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("chave de API (sk-)", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}\b")),
    ("webhook com assinatura", re.compile(
        r"https://[\w.-]*(?:logic\.azure\.com|webhook\.office\.com)/\S*(?:sig=|IncomingWebhook/)"
        r"[\w%-]{16,}")),
    ("senha no código", re.compile(
        # valor literal de 6+ caracteres; nome de variável de ambiente (MAIÚSCULAS_E_NÚMEROS)
        # não conta: é onde a senha deve ficar, não a senha
        r"(?i:\b\w*(?:senha|password|passwd|pwd|secret|segredo|api_key|token)\w*)\s*[:=]\s*"
        r"[\"'](?![A-Z0-9_]+[\"'])(?!\s*[\"'])[^\"'\s]{6,}[\"']")),
]


@dataclass(frozen=True)
class Achado:
    caminho: str
    linha: int  # 0 = o arquivo inteiro
    motivo: str

    def __str__(self) -> str:
        local = f"{self.caminho}:{self.linha}" if self.linha else self.caminho
        return f"{local}: {self.motivo}"


def termos_proibidos(raiz: Path) -> list[str]:
    """Lista privada (fora do git): .git/info/termos-proibidos.txt ou SPTA_TERMOS_PROIBIDOS."""
    candidatos = [os.environ.get("SPTA_TERMOS_PROIBIDOS", ""),
                  str(raiz / ".git" / "info" / "termos-proibidos.txt")]
    for caminho in filter(None, candidatos):
        arquivo = Path(caminho)
        if arquivo.is_file():
            linhas = arquivo.read_text(encoding="utf-8").splitlines()
            return [t.strip() for t in linhas if t.strip() and not t.startswith("#")]
    return []


def verificar_nome(caminho: str, tamanho: int) -> list[Achado]:
    nome = Path(caminho).name.lower()
    achados = []
    if nome in NOMES_PROIBIDOS:
        achados.append(Achado(caminho, 0, f"arquivo proibido ({NOMES_PROIBIDOS[nome]})"))
    else:
        for extensao, motivo in EXTENSOES_PROIBIDAS.items():
            if nome.endswith(extensao) or (extensao == ".env" and nome.startswith(".env.")):
                achados.append(Achado(caminho, 0, f"tipo proibido {extensao} ({motivo})"))
                break
    if tamanho > LIMITE_BYTES:
        achados.append(Achado(caminho, 0, f"arquivo grande ({tamanho / 1024 / 1024:.1f} MB)"))
    return achados


def verificar_conteudo(caminho: str, dados: bytes, termos: list[str]) -> list[Achado]:
    if b"\0" in dados[:8192]:  # binário (imagem, fonte, ícone): só o nome e o tamanho contam
        return []
    texto = dados.decode("utf-8", errors="replace")
    termos_minusculos = [t.lower() for t in termos]
    achados = []
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if MARCA_IGNORAR in linha:
            continue
        for motivo, padrao in PADROES:
            if padrao.search(linha):
                achados.append(Achado(caminho, numero, motivo))
        minuscula = linha.lower()
        for termo in termos_minusculos:
            if termo in minuscula:
                achados.append(Achado(caminho, numero, "termo proibido (lista local)"))
                break
    return achados


def _git(raiz: Path, *argumentos: str) -> bytes:
    return subprocess.run(["git", *argumentos], cwd=raiz, check=True,
                          capture_output=True).stdout


def arquivos(raiz: Path, staged: bool) -> list[tuple[str, bytes]]:
    """(caminho, conteúdo): o que está no índice (staged) ou todos os versionados."""
    if staged:
        nomes = _git(raiz, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
        return [(n, _git(raiz, "show", f":{n}")) for n in nomes.decode().split("\0") if n]
    nomes = _git(raiz, "ls-files", "-z").decode().split("\0")
    return [(n, (raiz / n).read_bytes()) for n in nomes if n and (raiz / n).is_file()]


def verificar(raiz: Path, staged: bool = False) -> list[Achado]:
    termos = termos_proibidos(raiz)
    achados: list[Achado] = []
    for caminho, dados in arquivos(raiz, staged):
        achados += verificar_nome(caminho, len(dados))
        achados += verificar_conteudo(caminho, dados, termos)
    return achados


def main(argumentos: list[str]) -> int:
    raiz = Path(__file__).resolve().parents[1]
    staged = "--staged" in argumentos
    achados = verificar(raiz, staged)
    if not achados:
        return 0
    print("verificar_segredos: o commit foi barrado. Encontrado:", file=sys.stderr)
    for achado in achados:
        print(f"  - {achado}", file=sys.stderr)
    print("Remova o dado (use exemplo fictício) ou, se for falso positivo conferido, marque a "
          f'linha com "{MARCA_IGNORAR}".', file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
