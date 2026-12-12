"""=================================================================================================
 *  SPTA | tests/test_arquivamento — meses antigos em zip, conferência SHA-256 e desfazer
 *  Candidatos → só MM.AAAA anteriores aos meses mantidos, com arquivos e sem zip
 *  Arquivar   → zip com manifesto, originais removidos, histórico (Arquivamento) e evento
 *  Segurança  → falha na conferência não apaga nada; zip existente não é sobrescrito;
 *               zip alterado ou destino ocupado bloqueiam o desfazer
 *  Desfazer   → arquivos, conteúdo e data de modificação de volta; zip removido
 *  ============================================================================================ """
from __future__ import annotations

import json
import os
import zipfile
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import gravar
from spta import arquivamento, desfazer, historico, persistencia
from spta.arquivos import calcular_sha256

HOJE = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """EXTRATO com 08.2026 (2 dias), 09.2026, 10.2026, 12.2026 e um zip de 07.2026."""
    raiz = tmp_path / "EXTRATO"
    gravar(raiz / "08.2026" / "01.08", "7001.txt", "conteudo A\r\n", datetime(2026, 8, 2, 8))
    gravar(raiz / "08.2026" / "02.08", "11404.txt", "conteudo B\r\n", datetime(2026, 8, 3, 8))
    gravar(raiz / "09.2026" / "01.09", "7001.txt", "conteudo C\r\n", datetime(2026, 9, 2, 8))
    gravar(raiz / "10.2026" / "01.10", "7001.txt", "conteudo D\r\n", datetime(2026, 10, 2, 8))
    gravar(raiz / "12.2026" / "01.12", "7001.txt", "conteudo E\r\n", datetime(2026, 12, 2, 8))
    (raiz / "06.2026").mkdir()  # vazia: não é candidata
    gravar(raiz, "07.2026.zip", "zip antigo", datetime(2026, 8, 1))
    return raiz


def test_meses_arquivaveis(raiz: Path):
    nomes = [p.name for p in arquivamento.meses_arquivaveis(raiz, 3, HOJE)]
    assert nomes == ["08.2026", "09.2026"]  # mantém 10, 11 e 12
    assert [p.name for p in arquivamento.meses_arquivaveis(raiz, 1, HOJE)] == [
        "08.2026", "09.2026", "10.2026"]
    with pytest.raises(ValueError):
        arquivamento.meses_arquivaveis(raiz, 0, HOJE)


def test_arquivar_e_desfazer(raiz: Path):
    original = raiz / "08.2026" / "01.08" / "7001.txt"
    hash_original, mtime = calcular_sha256(original), original.stat().st_mtime_ns

    resultado = arquivamento.arquivar_mes(raiz / "08.2026")
    assert resultado.arquivos == 2 and resultado.mantidos == []
    assert not (raiz / "08.2026").exists()
    with zipfile.ZipFile(raiz / "08.2026.zip") as pacote:
        manifesto = json.loads(pacote.read(arquivamento.NOME_MANIFESTO))
        assert sorted(pacote.namelist()) == ["08.2026/01.08/7001.txt",
                                             "08.2026/02.08/11404.txt", "SPTA_manifesto.json"]
    assert {a["sha256"] for a in manifesto["arquivos"]} >= {hash_original}

    execucao = historico.obter_execucao(resultado.execucao_id)
    assert (execucao.processo, execucao.situacao, execucao.processados) == (
        historico.PROCESSO_ARQUIVO, historico.CONCLUIDA, 2)
    assert {r.rotulo_status for r in historico.arquivos_da_execucao(execucao.id)} == {"Arquivado"}
    assert historico.processamentos_anteriores([hash_original]) == {}  # não é "já processado"

    plano = desfazer.planejar(resultado.execucao_id)
    assert plano.permitido and len(plano.linhas_confirmacao()) == 2
    volta = desfazer.executar(resultado.execucao_id)
    assert volta.desfeitos == 2 and volta.erros == []
    assert calcular_sha256(original) == hash_original
    assert original.stat().st_mtime_ns == mtime
    assert not (raiz / "08.2026.zip").exists()
    assert "já foi desfeito" in desfazer.planejar(resultado.execucao_id).bloqueios[0]


def test_conferencia_que_falha_nao_apaga_nada(raiz: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(arquivamento, "_sha256_da_entrada", lambda *_a: "0" * 64)
    with pytest.raises(OSError, match="conferência"):
        arquivamento.arquivar_mes(raiz / "08.2026")
    assert len(list((raiz / "08.2026").rglob("*.txt"))) == 2
    assert not (raiz / "08.2026.zip").exists()
    assert not list(raiz.glob(".spta_arquivando_*"))
    with persistencia.conectar() as conexao:
        situacao = conexao.execute("SELECT situacao FROM execucoes").fetchone()[0]
    assert situacao == historico.FALHOU


def test_nao_sobrescreve_zip_existente(raiz: Path):
    (raiz / "07.2026" / "01.07").mkdir(parents=True)
    (raiz / "07.2026" / "01.07" / "a.txt").write_text("x")
    with pytest.raises(ValueError, match="já existe"):
        arquivamento.arquivar_mes(raiz / "07.2026")
    assert (raiz / "07.2026.zip").read_text() == "zip antigo"


def test_zip_alterado_bloqueia_desfazer(raiz: Path):
    resultado = arquivamento.arquivar_mes(raiz / "08.2026")
    with open(resultado.zip, "ab") as zip_:
        zip_.write(b"x")
    plano = desfazer.planejar(resultado.execucao_id)
    assert not plano.permitido and "alterado" in plano.bloqueios[0]


def test_destino_ocupado_bloqueia_desfazer(raiz: Path):
    resultado = arquivamento.arquivar_mes(raiz / "08.2026")
    gravar(raiz / "08.2026" / "01.08", "7001.txt", "outro conteudo", datetime(2026, 12, 1))
    plano = desfazer.planejar(resultado.execucao_id)
    assert not plano.permitido and "arquivo diferente" in plano.bloqueios[0]
    assert resultado.zip.exists()


def test_arquivo_alterado_durante_fica_na_pasta(raiz: Path, monkeypatch: pytest.MonkeyPatch):
    alvo = raiz / "08.2026" / "02.08" / "11404.txt"
    gravar_e_conferir = arquivamento._gravar_e_conferir

    def alterar_no_meio(temporario, inventario):
        gravar_e_conferir(temporario, inventario)
        os.utime(alvo, ns=(1, 1))  # mudou depois do inventário

    monkeypatch.setattr(arquivamento, "_gravar_e_conferir", alterar_no_meio)
    resultado = arquivamento.arquivar_mes(raiz / "08.2026")
    assert resultado.arquivos == 1 and alvo.exists()
    assert historico.obter_execucao(resultado.execucao_id).situacao == historico.COM_ERROS


def test_arquivar_antigos_e_zip_ignorado_no_plano(raiz: Path):
    from spta import servico

    resultados = arquivamento.arquivar_antigos(raiz, 3, HOJE)
    assert [r.zip.name for r in resultados] == ["08.2026.zip", "09.2026.zip"]
    plano, = servico.analisar([raiz])
    assert plano.itens == []  # MM.AAAA.zip não aparece como "não é .RET"


def test_cli_simula_sem_executar(raiz: Path, capsys: pytest.CaptureFixture[str]):
    from spta import app

    assert app.main(["--arquivar", str(raiz), "--manter-meses", "1"]) == 0
    assert "Seriam arquivados (3)" in capsys.readouterr().out
    assert (raiz / "08.2026").is_dir() and not (raiz / "08.2026.zip").exists()
