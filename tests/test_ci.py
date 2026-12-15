"""=================================================================================================
 *  SPTA | tests/test_ci — regras dos workflows do GitHub Actions que não podem regredir
 *  CI OK     → depende de TODOS os jobs do ci.yml (job novo fora dele não seria exigido no merge)
 *  Actions   → todas fixadas pelo SHA de 40 caracteres (tag pode ser movida por quem a controla)
 *  Matriz    → começa no requires-python do pyproject.toml; a do PR tem a menor e a maior versão
 *  Permissão → cada workflow declara permissions e nenhum usa pull_request_target
 *  Obs: leitura por expressão regular (sem PyYAML nas dependências).
 *  ============================================================================================ """
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((RAIZ / ".github" / "workflows").glob("*.yml"))
CI = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def _jobs(texto: str) -> list[str]:
    bloco = texto.split("\njobs:\n", 1)[1]
    return re.findall(r"^  ([a-z][a-z0-9-]*):\s*$", bloco, flags=re.MULTILINE)


def _matriz(nome: str) -> list[str]:
    """Versões do Python na variável MATRIZ_<nome> do job plano."""
    bloco = re.search(rf"{nome}: >-\n(.*?\]\}})\s*\n", CI, flags=re.DOTALL).group(1)
    dados = json.loads("".join(linha.strip() for linha in bloco.splitlines()))
    return sorted({item["python"] for item in dados["include"]},
                  key=lambda v: tuple(map(int, v.split("."))))


def test_ci_ok_depende_de_todos_os_jobs():
    jobs = set(_jobs(CI)) - {"ci-ok"}
    bloco = CI.split("\n  ci-ok:\n", 1)[1]
    needs = re.search(r"^    needs: \[([^\]]+)\]", bloco, flags=re.MULTILINE).group(1)
    assert {n.strip() for n in needs.split(",")} == jobs
    assert re.search(r"^    if: always\(\)$", bloco, flags=re.MULTILINE)  # roda mesmo com falha


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_actions_fixadas_por_sha(workflow):
    for linha in workflow.read_text(encoding="utf-8").splitlines():
        if achado := re.search(r"uses:\s*([^\s#]+)", linha):
            alvo = achado.group(1)
            if alvo.startswith("./"):
                continue  # workflow do próprio repositório
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", alvo), (workflow.name, alvo)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_permissoes_minimas(workflow):
    texto = workflow.read_text(encoding="utf-8")
    assert re.search(r"^permissions:", texto, flags=re.MULTILINE), workflow.name
    assert "pull_request_target" not in texto, workflow.name


def test_matriz_coerente_com_o_pyproject():
    minima = re.search(r'requires-python\s*=\s*">=\s*(3\.\d+)"',
                       (RAIZ / "pyproject.toml").read_text(encoding="utf-8")).group(1)
    completa, pr = _matriz("MATRIZ_COMPLETA"), _matriz("MATRIZ_PR")
    assert completa[0] == minima
    assert pr[0] == completa[0] and pr[-1] == completa[-1]  # o PR testa as pontas


def test_script_de_versoes_le_a_mesma_matriz():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("testar_versoes",
                                                  RAIZ / "scripts" / "testar_versoes.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    assert modulo.versao_minima() == _matriz("MATRIZ_COMPLETA")[0]
    assert modulo.versoes_da_matriz()[-1] == _matriz("MATRIZ_COMPLETA")[-1]
