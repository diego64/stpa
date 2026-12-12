"""=================================================================================================
 *  SPTA | tests/test_nucleo — leitura, plano (D-1, sufixos), execução, duplicidade e --json
 *  Desempenho → cada arquivo é lido UMA vez na análise; destino existente só é lido (hash)
 *               quando tem o mesmo tamanho da origem
 *  Obs: banco local isolado por teste (SPTA_DADOS numa pasta temporária); extratos sintéticos.
 *  ============================================================================================ """
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import arquivos, planejador, servico
from spta.bancos import BANCO_DO_BRASIL
from spta.dominio import Status
from spta.interface.cli import executar_cli
from spta.leitores import cnab200 as leitor_cnab200

DIA = date(2026, 12, 3)
CHEGADA = datetime(2026, 12, 4, 10, 0)  # regra D-1 → pasta 12.2026/03.12


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    pasta = tmp_path / "EXTRATO"
    pasta.mkdir()
    return pasta


def extrato(raiz: Path, nome: str, *contas: Conta, chegada: datetime = CHEGADA) -> Path:
    return gravar(raiz, nome, cnab200(DIA, list(contas)), chegada)


def rel(*partes: str) -> str:
    """Caminho relativo com o separador do SO (\\ no Windows, / no Linux do CI)."""
    return str(Path(*partes))


def destinos(planos) -> list[str]:
    return [str(i.destino.relative_to(p.raiz)) for p in planos for i in p.itens if i.destino]


# --------------------------------------------------------------------------- leitura
def test_leitor_cnab200_sintetico():
    lido = leitor_cnab200.ler(cnab200(DIA, [Conta(lancamentos=[100]), Conta(numero="11404",
                                                                         dv="4")]))
    assert lido is not None
    assert [c.numero for c in lido.contas] == ["7001-0", "11404-4"]
    assert lido.data_referencia == DIA
    assert [c.numero for c in lido.contas_sem_movimento] == ["11404-4"]


def test_ler_extrato_uma_leitura_da_texto_hash_e_data(raiz: Path):
    caminho = extrato(raiz, "a.RET", Conta(lancamentos=[1]))
    leitura = arquivos.ler_extrato(caminho)
    assert leitura.sha256 == hashlib.sha256(caminho.read_bytes()).hexdigest()
    assert leitura.modificado_em == CHEGADA.date()
    assert leitor_cnab200.ler(leitura.conteudo) is not None


def test_arquivo_vazio_nao_e_lido(raiz: Path):
    vazio = raiz / "vazio.RET"
    vazio.write_bytes(b"")
    assert arquivos.ler_extrato(vazio).conteudo is None


# --------------------------------------------------------------------------- plano
def test_destino_d1_e_sem_movimento(raiz: Path):
    extrato(raiz, "com.RET", Conta(lancamentos=[100]))
    extrato(raiz, "sem.RET", Conta(numero="11404", dv="4"))
    planos = servico.analisar([raiz], banco=BANCO_DO_BRASIL)
    assert destinos(planos) == [rel("12.2026", "03.12", "7001.txt"),
                                rel("12.2026", "03.12", "11404.1.txt")]


def test_nao_ret_ignorado_sem_abrir(raiz: Path):
    (raiz / "nota.txt").write_text("x")
    item = servico.analisar([raiz])[0].itens[0]
    assert item.status is Status.IGNORADO
    assert item.hash_sha256 is None


def test_mesmo_conteudo_ja_no_destino_vira_identico(raiz: Path):
    conta = Conta(lancamentos=[100])
    pasta_dia = raiz / "12.2026" / "03.12"
    gravar(pasta_dia, "7001.txt", cnab200(DIA, [conta]), CHEGADA)
    extrato(raiz, "a.RET", conta)
    item = servico.analisar([raiz])[0].itens[0]
    assert item.destino.name == "7001 (1).txt"
    assert "conteúdo IDÊNTICO a arquivo já existente" in item.avisos


def test_destino_com_outro_conteudo_so_ganha_sufixo(raiz: Path):
    pasta_dia = raiz / "12.2026" / "03.12"
    gravar(pasta_dia, "7001.txt", "outro conteúdo", CHEGADA)
    extrato(raiz, "a.RET", Conta(lancamentos=[100]))
    item = servico.analisar([raiz])[0].itens[0]
    assert item.destino.name == "7001 (1).txt"
    assert "nome já existia; sufixo adicionado" in item.avisos


# --------------------------------------------------------------------------- execução
def test_executar_move_e_copia_varias_contas(raiz: Path):
    um = extrato(raiz, "um.RET", Conta(lancamentos=[100]))
    dois = extrato(raiz, "dois.RET", Conta(numero="10831", dv="6", lancamentos=[5]),
                   Conta(numero="204655", dv="5", lancamentos=[7]))
    hash_dois = hashlib.sha256(dois.read_bytes()).hexdigest()
    planos = servico.analisar([raiz])
    servico.processar(planos)
    itens = planos[0].itens
    assert {i.status for i in itens} == {Status.MOVIDO, Status.COPIADO}
    assert not um.exists() and not dois.exists()
    copias = [raiz / "12.2026" / "03.12" / n for n in ("10831.txt", "655.txt")]
    assert all(hashlib.sha256(c.read_bytes()).hexdigest() == hash_dois for c in copias)


def test_reprocessar_mesmo_conteudo_avisa_ja_processado(raiz: Path, tmp_path: Path):
    conteudo = cnab200(DIA, [Conta(lancamentos=[100])])
    gravar(raiz, "a.RET", conteudo, CHEGADA)
    servico.processar(servico.analisar([raiz]))
    gravar(raiz, "a_de_novo.RET", conteudo, CHEGADA)
    item = servico.analisar([raiz])[0].itens[0]
    assert item.avisos[0].startswith(servico.AVISO_JA_PROCESSADO)


# --------------------------------------------------------------------------- desempenho
@pytest.fixture
def contador(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Path]]:
    """Conta leituras completas: read_bytes (planejador) e calcular_sha256 (serviço/plano)."""
    chamadas: dict[str, list[Path]] = {"read_bytes": [], "sha256": []}
    ler_original, sha_original = Path.read_bytes, arquivos.calcular_sha256

    def ler(self: Path) -> bytes:
        chamadas["read_bytes"].append(self)
        return ler_original(self)

    def sha(caminho: Path) -> str:
        chamadas["sha256"].append(caminho)
        return sha_original(caminho)

    monkeypatch.setattr(Path, "read_bytes", ler)
    for modulo in (arquivos, planejador, servico):
        monkeypatch.setattr(modulo, "calcular_sha256", sha)
    return chamadas


def test_analise_le_cada_arquivo_uma_vez(raiz: Path, contador):
    for n in range(5):
        extrato(raiz, f"{n}.RET", Conta(numero=str(9000 + n), lancamentos=[n + 1]))
    servico.analisar([raiz])
    assert sorted(p.name for p in contador["read_bytes"]) == [f"{n}.RET" for n in range(5)]
    assert contador["sha256"] == []


def test_destino_de_outro_tamanho_nao_e_lido(raiz: Path, contador):
    gravar(raiz / "12.2026" / "03.12", "7001.txt", "curto", CHEGADA)
    extrato(raiz, "a.RET", Conta(lancamentos=[100]))
    servico.analisar([raiz])
    assert contador["sha256"] == []


def test_destino_do_mesmo_tamanho_e_lido_uma_vez(raiz: Path, contador):
    conta = Conta(lancamentos=[100])
    existente = gravar(raiz / "12.2026" / "03.12", "7001.txt", cnab200(DIA, [conta]), CHEGADA)
    extrato(raiz, "a.RET", conta)
    extrato(raiz, "b.RET", conta)
    servico.analisar([raiz])
    assert contador["sha256"] == [existente]


# --------------------------------------------------------------------------- caminho indisponível
def _unidade_livre() -> str:
    import os
    import string
    return next(f"{letra}:\\" for letra in reversed(string.ascii_uppercase)
                if not os.path.exists(f"{letra}:\\"))


@pytest.mark.skipif(sys.platform != "win32", reason="letra de unidade só existe no Windows")
def test_unidade_indisponivel_vira_evento_de_erro(capsys: pytest.CaptureFixture[str]):
    from spta import persistencia
    caminho = Path(_unidade_livre()) / "VAN" / "EDI" / "001" / "EXTRATO"
    assert executar_cli([caminho]) == 2
    assert "indisponível" in capsys.readouterr().err
    with persistencia.conectar() as conexao:
        nivel, mensagem = conexao.execute(
            "SELECT nivel, mensagem FROM eventos WHERE resultado = 'caminho indisponível'"
        ).fetchone()
    assert nivel == "ERROR" and "Google Drive" in mensagem


def test_pasta_inexistente_em_unidade_existente(tmp_path: Path,
                                                capsys: pytest.CaptureFixture[str]):
    assert executar_cli([tmp_path / "nao_existe"]) == 2
    assert "Pasta ou arquivo não encontrado" in capsys.readouterr().err


# --------------------------------------------------------------------------- --json
def test_cli_json(raiz: Path, capsys: pytest.CaptureFixture[str]):
    extrato(raiz, "a.RET", Conta(lancamentos=[100]))
    assert executar_cli([raiz], formato_json=True) == 0
    saida = json.loads(capsys.readouterr().out)
    item = saida["planos"][0]["itens"][0]
    assert saida["executado"] is False
    assert item["destino"] == rel("12.2026", "03.12", "7001.txt")
    assert item["status"] == "PRONTO"
    assert item["conta"] == {"agencia": "3001", "numero": "7001-0"}
    assert len(item["sha256"]) == 64


def test_cli_json_executando(raiz: Path, capsys: pytest.CaptureFixture[str]):
    extrato(raiz, "a.RET", Conta(lancamentos=[100]))
    executar_cli([raiz], executar=True, formato_json=True)
    saida = json.loads(capsys.readouterr().out)
    assert saida["executado"] is True and saida["execucao_id"]
    assert saida["planos"][0]["itens"][0]["status"] == "MOVIDO"
