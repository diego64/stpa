"""=================================================================================================
 *  SPTA | tests/test_seguranca — regressão das correções de segurança (ver .github/SECURITY.md)
 *  PowerShell  → aspas tipográficas e valores com "-" não escapam do literal (agendamento)
 *  E-mail      → seguranca inválida ou login sem TLS são recusados antes de conectar
 *  Planilha    → arquivo grande, parte descompactada grande ("zip bomb") e DTD recusados
 *  CSV         → texto que vira fórmula no Excel recebe ' (lançamentos, logs, resumos)
 *  Extrato     → DV fora de [0-9A-Z] não entra no número da conta (nem no nome do arquivo)
 *  Obs: nada sai da máquina (SMTP e PowerShell substituídos por falsos).
 *  ============================================================================================ """
from __future__ import annotations

import csv
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from spta import agendamento, notificacao, planilha, relatorios
from spta.exportacao import celula_segura
from spta.formatacao import formatar_agencia, formatar_conta


# --------------------------------------------------------------------------- PowerShell
@pytest.mark.parametrize("aspa", ["'", "\u2018", "\u2019", "\u201a", "\u201b"])
def test_aspas_dobra_todas_as_aspas_simples_do_powershell(aspa: str):
    texto = f"C:\\Diego{aspa}; calc; {aspa}"
    resultado = agendamento._aspas(texto)
    assert resultado == "'" + texto.replace(aspa, aspa * 2) + "'"
    assert resultado[1:-1].count(aspa) == 4  # as 2 aspas do nome, dobradas: nenhuma fecha


def test_aspas_recusa_caractere_nulo():
    with pytest.raises(ValueError):
        agendamento._aspas("a\0b")


def test_registrar_poe_aspas_em_valor_que_comeca_com_hifen(tmp_path: Path,
                                                         monkeypatch: pytest.MonkeyPatch):
    pasta = tmp_path / "-Exe calc"
    pasta.mkdir()
    comandos: list[str] = []
    monkeypatch.setattr(agendamento, "_powershell",
                        lambda c: comandos.append(c) or SimpleNamespace(
                            returncode=0, stdout="", stderr=""))
    assert agendamento.registrar(agendamento.Parametros(str(pasta))).ok
    assert f" -Pasta {agendamento._aspas(str(pasta))} " in comandos[0]
    assert " -HoraInicio '07:30' -IntervaloMinutos '30'" in comandos[0]


# --------------------------------------------------------------------------- e-mail
class _SmtpQueNaoPodeSerUsado:
    def __init__(self, *_args, **_kwargs):
        raise AssertionError("não devia conectar")


@pytest.fixture
def dados_isolados(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv(notificacao.VARIAVEL_SENHA, "segredo")
    monkeypatch.setattr(notificacao.smtplib, "SMTP", _SmtpQueNaoPodeSerUsado)
    monkeypatch.setattr(notificacao.smtplib, "SMTP_SSL", _SmtpQueNaoPodeSerUsado)


@pytest.mark.parametrize("seguranca", ["tls", "starttl", "none", ""])
def test_seguranca_desconhecida_nao_vira_texto_puro(dados_isolados, seguranca: str):
    config = {"servidor": "smtp.exemplo.com", "seguranca": seguranca,
              "destinatarios": ["fin@exemplo.com"]}
    with pytest.raises(ValueError, match="seguranca"):
        notificacao.enviar_email(config, notificacao.montar_resumo(com_pendencias=False))


def test_login_sem_criptografia_e_recusado(dados_isolados):
    config = {"servidor": "smtp.exemplo.com", "seguranca": "nenhuma",
              "usuario": "robo@exemplo.com", "destinatarios": ["fin@exemplo.com"]}
    with pytest.raises(ValueError, match="sem criptografia"):
        notificacao.enviar_email(config, notificacao.montar_resumo(com_pendencias=False))


def test_relay_interno_sem_login_continua_permitido(dados_isolados,
                                                    monkeypatch: pytest.MonkeyPatch):
    enviados = []

    class Relay:
        def __init__(self, *_args, **_kwargs): ...
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def starttls(self, **_): raise AssertionError("sem TLS no relay")
        def login(self, *_): raise AssertionError("sem login no relay")
        def send_message(self, mensagem): enviados.append(mensagem)

    monkeypatch.setattr(notificacao.smtplib, "SMTP", Relay)
    config = {"servidor": "relay.interno", "porta": 25, "seguranca": "nenhuma",
              "remetente": "spta@exemplo.com", "destinatarios": ["fin@exemplo.com"]}
    notificacao.enviar_email(config, notificacao.montar_resumo(com_pendencias=False))
    assert len(enviados) == 1


# --------------------------------------------------------------------------- planilha
_NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def _xlsx(caminho: Path, aba: str) -> None:
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", f'<workbook {_NS} xmlns:r="http://schemas.openxmlformats'
                   f'.org/officeDocument/2006/relationships"><sheets><sheet name="A" '
                   f'sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '</Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", aba)


def test_xlsx_com_dtd_e_recusado(tmp_path: Path):
    arquivo = tmp_path / "entidades.xlsx"
    _xlsx(arquivo, '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
                   '<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>'
                   f'<worksheet {_NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is>'
                   '<t>&b;</t></is></c></row></sheetData></worksheet>')
    with pytest.raises(planilha.ErroPlanilha, match="DTD"):
        planilha.ler(arquivo)


def test_xlsx_que_descompacta_demais_e_recusado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    arquivo = tmp_path / "bomba.xlsx"
    _xlsx(arquivo, f'<worksheet {_NS}><sheetData>' + "<row/>" * 50_000
          + "</sheetData></worksheet>")
    assert arquivo.stat().st_size < 10_000  # comprime muito: o tamanho em disco não avisa
    monkeypatch.setattr(planilha, "TAMANHO_MAXIMO_PARTE", 100_000)
    with pytest.raises(planilha.ErroPlanilha, match="grande demais"):
        planilha.ler(arquivo)


def test_arquivo_grande_demais_nem_e_lido(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    arquivo = tmp_path / "enorme.csv"
    arquivo.write_text("a;b\n" * 1000, encoding="utf-8")
    monkeypatch.setattr(planilha, "TAMANHO_MAXIMO_ARQUIVO", 100)
    with pytest.raises(planilha.ErroPlanilha, match="grande demais"):
        planilha.ler(arquivo)


# --------------------------------------------------------------------------- CSV / fórmulas
@pytest.mark.parametrize("texto", ["=1+1", "+55 11", "-2+3", "@SUM(A1)", "\tx", "\rx",
                                   "  =HYPERLINK(\"http://x\")", "\uff1dcmd", "\uff0b1",
                                   "\uff0d1", "\uff20x"])
def test_celula_segura_neutraliza_formula(texto: str):
    assert celula_segura(texto) == "'" + texto


@pytest.mark.parametrize("valor", ["-", "+", "PIX RECEBIDO", "", "C:\\pasta\\a.RET", 12,
                                   Decimal("-3.50"), None])
def test_celula_segura_mantem_o_que_nao_e_formula(valor):
    assert celula_segura(valor) == valor


def test_csv_de_lancamentos_neutraliza_descricao_do_banco(tmp_path: Path,
                                                          monkeypatch: pytest.MonkeyPatch):
    registro = SimpleNamespace(banco="bb", agencia="3001", conta="7001-0", data=date(2026, 12, 1),
                               valor=Decimal("-10.50"), descricao='=HYPERLINK("http://x","ok")',
                               documento="@123")
    monkeypatch.setattr(relatorios, "_lancamentos", lambda *_a, **_k: [registro])
    destino = tmp_path / "lancamentos.csv"
    assert relatorios.exportar_lancamentos_csv(destino, relatorios.Periodo()) == 1
    with open(destino, encoding="utf-8-sig", newline="") as arquivo:
        linha = list(csv.reader(arquivo, delimiter=";"))[1]
    assert linha[4] == "-10,50"  # número negativo continua número
    assert linha[6] == "'" + registro.descricao and linha[7] == "'@123"


# --------------------------------------------------------------------------- DV do extrato
@pytest.mark.parametrize("dv", ["/", "\\", ".", ":", "ab", "\u0663"])
def test_dv_estranho_nao_entra_na_conta(dv: str):
    assert formatar_conta("000000007001", dv) == "7001"
    assert formatar_agencia("03001", dv) == "3001"


@pytest.mark.parametrize(("dv", "esperado"), [("0", "7001-0"), ("x", "7001-X"), (" 5 ", "7001-5"),
                                              ("", "7001")])
def test_dv_valido_continua_igual(dv: str, esperado: str):
    assert formatar_conta("000000007001", dv) == esperado
