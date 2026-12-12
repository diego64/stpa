"""=================================================================================================
 *  SPTA | tests/test_valores — saldos/lançamentos no banco local, continuidade, relatórios
 *  Gravação     → ao processar; mesmo conteúdo não conta 2 vezes; desfeito deixa de contar
 *  Segurança    → falha ao gravar valores não impede o histórico dos arquivos movidos
 *  Relatórios   → XLSX (3 abas), OFX por conta, CSV; busca por texto e por valor
 *  ============================================================================================ """
from __future__ import annotations

import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import app, eventos, historico, persistencia, servico, valores
from spta.bancos import BANCO_DO_BRASIL
from spta.interface.cli import interpretar_valor
from spta.relatorios import Periodo, exportar_lancamentos_csv, exportar_ofx, exportar_saldos_xlsx

D1, D2, D3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def processar(pasta: Path, dia: date, conta: Conta, nome: str | None = None) -> None:
    gravar(pasta, nome or f"{conta.numero}_{dia:%d}.RET", cnab200(dia, [conta]),
           datetime.combine(dia, datetime.min.time()).replace(hour=22))
    servico.processar(servico.analisar([pasta]))


@pytest.fixture
def tres_dias(tmp_path: Path) -> Path:
    """Conta 7001-0: 1000,00 → (−65,62 +584,52) → 1518,90 → (−18,90) → 1500,00 → ..."""
    pasta = tmp_path / "EXTRATO"
    processar(pasta, D1, Conta(saldo_anterior=100_000, lancamentos=[-6562, 58452]))
    processar(pasta, D2, Conta(saldo_anterior=151_890, lancamentos=[-1890]))
    processar(pasta, D3, Conta(saldo_anterior=150_000, lancamentos=[]))
    return pasta


# --------------------------------------------------------------------------- gravação
def test_processar_grava_saldos_e_lancamentos(tres_dias: Path):
    saldos = valores.consultar_saldos()
    assert [(s.data, s.saldo_anterior, s.saldo_final) for s in saldos] == [
        (D1, Decimal("1000.00"), Decimal("1518.90")),
        (D2, Decimal("1518.90"), Decimal("1500.00")),
        (D3, Decimal("1500.00"), Decimal("1500.00"))]
    assert len(valores.consultar_lancamentos()) == 3
    assert valores.conferir_continuidade() == []


def test_mesmo_conteudo_nao_conta_duas_vezes(tmp_path: Path):
    conta = Conta(saldo_anterior=0, lancamentos=[500])
    processar(tmp_path / "a", D1, conta)
    processar(tmp_path / "b", D1, conta)  # mesmo conteúdo, outra pasta
    assert len(valores.consultar_saldos()) == 1
    assert len(valores.consultar_lancamentos()) == 1


def test_desfeito_deixa_de_contar(tres_dias: Path):
    with persistencia.conectar() as conexao:
        conexao.execute("UPDATE arquivos SET desfeito_em = '2026-12-05T10:00:00' "
                        "WHERE data_conteudo = ?", (D2.isoformat(),))
    assert [s.data for s in valores.consultar_saldos()] == [D1, D3]
    assert len(valores.consultar_lancamentos()) == 2


def test_saldo_que_nao_emenda_vira_divergencia(tmp_path: Path):
    pasta = tmp_path / "EXTRATO"
    processar(pasta, D1, Conta(saldo_anterior=0, lancamentos=[10_000]))      # final 100,00
    processar(pasta, D3, Conta(saldo_anterior=9_000, lancamentos=[]))        # anterior 90,00
    divergencia, = valores.conferir_continuidade()
    assert (divergencia.dia_anterior, divergencia.dia) == (D1, D3)
    assert divergencia.diferenca == Decimal("-10.00")
    assert "diferença -10,00" in str(divergencia)


def test_falha_nos_valores_nao_impede_o_historico(tmp_path: Path,
                                                   monkeypatch: pytest.MonkeyPatch):
    def quebrar(*_args):
        raise RuntimeError("defeito simulado")

    monkeypatch.setattr(valores, "gravar_execucao", quebrar)
    pasta = tmp_path / "EXTRATO"
    gravar(pasta, "a.RET", cnab200(D1, [Conta(lancamentos=[100])]), datetime(2026, 12, 2))
    resultado = servico.processar(servico.analisar([pasta]))
    assert resultado.situacao == historico.CONCLUIDA
    assert len(historico.arquivos_da_execucao(resultado.execucao_id)) == 1
    with persistencia.conectar() as conexao:
        mensagem = conexao.execute("SELECT mensagem FROM eventos WHERE nivel = ? AND "
                                   "acao = 'gravar valores'", (eventos.WARNING,)).fetchone()[0]
    assert "defeito simulado" in mensagem
    assert valores.consultar_saldos() == []


def test_importar_pasta_organizada(tmp_path: Path):
    organizada = tmp_path / "EXTRATO" / "12.2026" / "01.12"
    gravar(organizada, "7001.txt", cnab200(D1, [Conta(lancamentos=[100])]), datetime(2026, 12, 2))
    gravar(organizada, "leia-me.pdf", "x", datetime(2026, 12, 2))
    resultado = valores.importar_pasta(tmp_path / "EXTRATO", BANCO_DO_BRASIL)
    lidos = (resultado.arquivos_lidos, resultado.reconhecidos, resultado.contas_gravadas)
    assert lidos == (1, 1, 1)
    assert valores.importar_pasta(tmp_path / "EXTRATO", BANCO_DO_BRASIL).contas_gravadas == 1
    assert len(valores.consultar_lancamentos()) == 1  # repetir não duplica


# --------------------------------------------------------------------------- relatórios
def test_relatorio_xlsx(tres_dias: Path, tmp_path: Path):
    destino = tmp_path / "pasta_nova" / "saldos.xlsx"  # a pasta é criada
    assert exportar_saldos_xlsx(destino, Periodo()) == 3
    with zipfile.ZipFile(destino) as pacote:
        nomes = pacote.namelist()
        planilha = pacote.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert sum(n.startswith("xl/worksheets/sheet") for n in nomes) == 3
    assert planilha.count(">OK<") == 3 and "<v>1518.90</v>" in planilha


def test_ofx_por_conta(tres_dias: Path, tmp_path: Path):
    arquivo, = exportar_ofx(tmp_path / "ofx", Periodo(D1, D2))
    texto = arquivo.read_bytes().decode("cp1252")
    assert arquivo.name == "bb_7001-0_20261201_20261202.ofx"
    assert texto.count("<STMTTRN>") == 3 and "<TRNAMT>-65.62" in texto
    assert "<BANKID>001" in texto and "<BALAMT>1500.00" in texto


def test_csv_de_lancamentos(tres_dias: Path, tmp_path: Path):
    destino = tmp_path / "lanc.csv"
    assert exportar_lancamentos_csv(destino, Periodo()) == 3
    assert "-65,62;D" in destino.read_text(encoding="utf-8-sig")


# --------------------------------------------------------------------------- busca
@pytest.mark.parametrize(("texto", "esperado"), [
    ("65,62", Decimal("65.62")), ("1.234,56", Decimal("1234.56")), ("R$ 18,90", Decimal("18.90")),
    ("65.62", Decimal("65.62")), ("PIX", None), ("", None)])
def test_interpretar_valor(texto: str, esperado):
    assert interpretar_valor(texto) == esperado


def test_buscar_por_valor_e_texto(tres_dias: Path, capsys: pytest.CaptureFixture[str]):
    assert app.main(["--buscar", "65,62", "--json"]) == 0
    por_valor = json.loads(capsys.readouterr().out)
    assert [r["valor"] for r in por_valor] == ["-65.62"]
    app.main(["--buscar", "lanc 584", "--json"])
    assert [r["valor"] for r in json.loads(capsys.readouterr().out)] == ["584.52"]


def test_cli_saldos_sem_divergencia(tres_dias: Path, capsys: pytest.CaptureFixture[str]):
    assert app.main(["--saldos", "--de", "01/12/2026"]) == 0
    assert "todos emendam" in capsys.readouterr().out


# --------------------------------------------------------------------------- página
def test_pagina_lancamentos_mostra_resultado(tres_dias: Path):
    tk = pytest.importorskip("tkinter")
    try:
        raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela para o Tk")
    raiz.withdraw()
    try:
        from spta.interface import tema
        from spta.interface.paginas.lancamentos import PaginaLancamentos

        tema.inicializar(raiz)
        pagina = PaginaLancamentos(raiz)
        pagina._mostrar((valores.consultar_lancamentos(), []))
        linhas = [pagina._grade.item(i, "values") for i in pagina._grade.get_children()]
        assert len(linhas) == 3 and "-65,62" in [linha[3] for linha in linhas]
        assert pagina._situacao.cget("text") == "3 lançamento(s)"
        pagina._de.set("31/02/2026")
        monkey = pytest.MonkeyPatch()
        monkey.setattr("tkinter.messagebox.showerror", lambda *a, **k: None)
        assert pagina._periodo() is None  # data inválida não quebra
        monkey.undo()
    finally:
        raiz.destroy()
