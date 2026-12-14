"""=================================================================================================
 *  SPTA | tests/test_verificar_segredos — o verificador barra segredos e dados reais (repo público)
 *  Amostras → montadas em tempo de execução (o próprio teste não pode conter um segredo)
 *  Repo     → todos os arquivos versionados passam limpos (o CI roda isto a cada push/PR)
 *  ============================================================================================ """
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("verificar_segredos",
                                               RAIZ / "scripts" / "verificar_segredos.py")
vs = importlib.util.module_from_spec(_spec)
# registrado ANTES de executar: no Python 3.10-3.13 o @dataclass busca o módulo em sys.modules
# (com anotações adiadas) e quebra a coleta se ele não estiver lá
sys.modules[_spec.name] = vs
_spec.loader.exec_module(vs)


def _motivos(texto: str, termos: list[str] | None = None) -> list[str]:
    return [a.motivo for a in vs.verificar_conteudo("x.py", texto.encode(), termos or [])]


@pytest.mark.parametrize(("amostra", "motivo"), [
    ("-----BEGIN " + "RSA PRIVATE KEY-----", "chave privada"),
    ("token = '" + "ghp_" + "a1B2" * 9 + "'", "token do GitHub"),
    ("AKIA" + "ABCDEFGHIJKLMNOP", "chave da AWS"),
    ("xox" + "b-1234567890-abcdef", "token do Slack"),
    ('SMTP_SENHA = "' + "Pr0dSenh@" + '"', "senha no código"),
    ("https://prod-01.brazilsouth.logic.azure.com/workflows/abc/triggers/manual/paths/invoke"
     "?api-version=2016-06-01&sig=" + "AbCdEf123456" * 3, "webhook com assinatura"),
])
def test_detecta_segredos(amostra, motivo):
    assert motivo in _motivos(amostra)


@pytest.mark.parametrize("texto", [
    'VARIAVEL_SENHA = "SPTA_SMTP_SENHA"',  # nome de variável de ambiente, não o valor
    'senha = os.environ.get("SPTA_SMTP_SENHA", "")',
    '"teams": { "webhook": "https://...logic.azure.com/workflows/..." }',
    "cmdkey /generic:SPTA/SMTP /user:automacao@empresa.com.br /pass",
])
def test_nao_acusa_exemplos_ficticios(texto):
    assert _motivos(texto) == []


def test_termo_proibido_local_e_marca_de_excecao():
    assert _motivos("pasta G:\\Drives\\EmpresaX\\EDI", ["empresax"]) == [
        "termo proibido (lista local)"]
    assert _motivos("EmpresaX  # verificar-segredos: ignorar", ["EmpresaX"]) == []


@pytest.mark.parametrize("nome", ["extrato.RET", "spta.db", "saldos.xlsx", "cert.pfx",
                                  ".env", ".env.producao", "config/notificacao.json"])
def test_tipos_de_arquivo_proibidos(nome):
    assert vs.verificar_nome(nome, 10)


def test_arquivo_grande_e_binario():
    assert vs.verificar_nome("image/foto.png", vs.LIMITE_BYTES + 1)
    assert vs.verificar_nome("image/foto.png", 1000) == []
    assert vs.verificar_conteudo("a.png", b"\x89PNG\0" + b"ghp_" + b"x" * 40, []) == []


@pytest.mark.skipif(shutil.which("git") is None or not (RAIZ / ".git").exists(),
                    reason="fora de um clone git")
def test_arquivos_versionados_estao_limpos():
    try:
        achados = vs.verificar(RAIZ)
    except subprocess.CalledProcessError:
        pytest.skip("git indisponível neste ambiente")
    assert achados == [], "\n".join(map(str, achados))
