"""=================================================================================================
 *  SPTA | scripts/testar_versoes.py — roda os testes na menor e na maior versão do Python do CI
 *  Por quê   → testar só na versão da máquina deixa passar erro que o CI pega em outra versão
 *              (ex.: dataclass + importlib que quebrava só no 3.10 a 3.13)
 *  Versões   → mínima = requires-python do pyproject.toml; máxima = a maior da matriz do
 *              .github/workflows/ci.yml; ou as informadas em --versoes
 *  Ambientes → um venv por versão em .venvs/<versão> (fora do git), com as dependências
 *              travadas do requirements-dev.txt (--require-hashes); o uv baixa o Python que
 *              faltar sem instalar nada no sistema
 *  Uso       → python scripts/testar_versoes.py [--versoes 3.10 3.15] [-- <args do pytest>]
 *              chamado também pelo hook .githooks/pre-push (pular: SPTA_PULAR_TESTES_PUSH=1
 *              ou git push --no-verify)
 *  Obs: precisa do uv (python -m pip install uv). Usa os certificados do sistema (antivírus ou
 *       proxy que inspecionam HTTPS quebram o download do Python sem isso).
 *  ============================================================================================ """
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PASTA_VENVS = RAIZ / ".venvs"


def versao_minima() -> str:
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    achado = re.search(r'requires-python\s*=\s*">=\s*(3\.\d+)"', texto)
    if not achado:
        raise SystemExit("requires-python não encontrado no pyproject.toml")
    return achado.group(1)


def versoes_da_matriz() -> list[str]:
    texto = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    versoes = set(re.findall(r'"python"\s*:\s*"(3\.\d+)"', texto))
    if not versoes:
        raise SystemExit("matriz de versões não encontrada no ci.yml")
    return sorted(versoes, key=lambda v: tuple(map(int, v.split("."))))


def comando_uv() -> list[str]:
    if shutil.which("uv"):
        return ["uv"]
    if subprocess.run([sys.executable, "-m", "uv", "--version"],
                      capture_output=True).returncode == 0:
        return [sys.executable, "-m", "uv"]
    raise SystemExit("uv não encontrado: python -m pip install uv")


def _rodar(comando: list[str], **opcoes) -> None:
    resultado = subprocess.run(comando, cwd=RAIZ, **opcoes)
    if resultado.returncode:
        raise SystemExit(resultado.returncode)


def testar(versao: str, uv: list[str], argumentos_pytest: list[str]) -> None:
    venv = PASTA_VENVS / versao
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    print(f"\n=== Python {versao} ===", flush=True)
    if not python.exists():
        _rodar([*uv, "venv", "-q", "--python", versao, str(venv)])
    _rodar([*uv, "pip", "install", "-q", "--python", str(python), "--require-hashes",
            "-r", "requirements-dev.txt"])
    _rodar([*uv, "pip", "install", "-q", "--python", str(python), "--no-deps",
            "--no-build-isolation", "-e", "."])
    _rodar([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", *argumentos_pytest])


def main(argumentos: list[str]) -> int:
    if os.environ.get("SPTA_PULAR_TESTES_PUSH") == "1":
        print("testar_versoes: pulado (SPTA_PULAR_TESTES_PUSH=1)")
        return 0
    argumentos_pytest: list[str] = []
    if "--" in argumentos:
        indice = argumentos.index("--")
        argumentos, argumentos_pytest = argumentos[:indice], argumentos[indice + 1:]
    if "--versoes" in argumentos:
        versoes = argumentos[argumentos.index("--versoes") + 1:]
    else:
        versoes = list(dict.fromkeys([versao_minima(), versoes_da_matriz()[-1]]))
    os.environ.setdefault("UV_SYSTEM_CERTS", "1")
    os.environ.setdefault("UV_NATIVE_TLS", "1")  # nome antigo da mesma opção
    uv = comando_uv()
    for versao in versoes:
        testar(versao, uv, argumentos_pytest)
    print(f"\ntestar_versoes: OK em {', '.join(versoes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
