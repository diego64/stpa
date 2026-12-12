"""=================================================================================================
 *  SPTA | tests/test_pendencias — feriados, dias úteis e alerta de extrato faltando
 *  Histórico → extratos sintéticos processados de verdade pelo serviço (banco isolado)
 *  Legado    → linhas sem data_conteudo/contas_cobertas são lidas dos avisos
 *  ============================================================================================ """
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import app, pendencias, persistencia, servico

HOJE = date(2026, 12, 7)  # segunda-feira
A = Conta(numero="7001", dv="0", lancamentos=[100])
B = Conta(numero="11404", dv="4", lancamentos=[200])


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def processar_dias(pasta: Path, dias: list[date], *contas: Conta) -> None:
    """Um arquivo por conta e por dia de movimento, processado pelo serviço."""
    for dia in dias:
        for conta in contas:
            gravar(pasta, f"{conta.numero}_{dia:%Y%m%d}.RET", cnab200(dia, [conta]),
                   datetime.combine(dia, datetime.min.time()).replace(hour=23))
    servico.processar(servico.analisar([pasta]))


# --------------------------------------------------------------------------- calendário
def test_pascoa_e_feriados_moveis():
    assert pendencias.pascoa(2026) == date(2026, 4, 5)
    feriados = pendencias.feriados_bancarios(2026)
    assert {date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3),
            date(2026, 6, 4), date(2026, 11, 20)} <= set(feriados)


@pytest.mark.parametrize(("dia", "util"), [
    (date(2026, 12, 7), True), (date(2026, 12, 5), False), (date(2026, 12, 6), False),
    (date(2026, 12, 25), False), (date(2026, 11, 20), False), (date(2026, 2, 17), False)])
def test_dia_util(dia: date, util: bool):
    assert pendencias.eh_dia_util(dia) is util


def test_dias_uteis_antes_pula_fim_de_semana():
    assert pendencias.dias_uteis_antes(HOJE, 3) == [date(2026, 12, 2), date(2026, 12, 3),
                                                     date(2026, 12, 4)]


# --------------------------------------------------------------------------- verificação
def test_sem_historico_nada_falta():
    resultado = pendencias.verificar(HOJE)
    assert resultado.pendencias == [] and resultado.contas_esperadas == 0
    assert len(resultado.dias_conferidos) == 5


def test_conta_regular_que_nao_chegou_vira_pendencia(tmp_path: Path):
    uteis = pendencias.dias_uteis_antes(HOJE, 15)
    processar_dias(tmp_path / "e1", uteis, A)
    processar_dias(tmp_path / "e2", [d for d in uteis if d != date(2026, 12, 3)], B)
    resultado = pendencias.verificar(HOJE)
    assert resultado.contas_esperadas == 2
    assert [(p.conta.numero, p.dia) for p in resultado.pendencias] == [
        ("11404-4", date(2026, 12, 3))]
    assert "1 extrato(s) faltando" in resultado.resumo


def test_conta_nova_nao_alerta(tmp_path: Path):
    uteis = pendencias.dias_uteis_antes(HOJE, 15)
    processar_dias(tmp_path / "e1", uteis, A)
    processar_dias(tmp_path / "e2", uteis[-2:], B)  # só apareceu nos 2 últimos dias
    assert pendencias.verificar(HOJE).pendencias == []


def test_filtro_por_banco(tmp_path: Path):
    uteis = pendencias.dias_uteis_antes(HOJE, 15)
    processar_dias(tmp_path / "e1", uteis[:-1], A)  # faltou no último dia
    assert len(pendencias.verificar(HOJE, banco="bb").pendencias) == 1
    assert pendencias.verificar(HOJE, banco="itau").pendencias == []


def test_linhas_antigas_sao_lidas_dos_avisos(tmp_path: Path):
    uteis = pendencias.dias_uteis_antes(HOJE, 15)
    processar_dias(tmp_path / "e1", uteis[:-1], A)
    with persistencia.conectar() as conexao:  # como se fossem gravadas antes do esquema v6
        conexao.execute("UPDATE arquivos SET data_conteudo = '', contas_cobertas = ''")
    resultado = pendencias.verificar(HOJE)
    assert [(p.conta.numero, p.dia) for p in resultado.pendencias] == [("7001-0", uteis[-1])]


def test_contas_do_cnab_consolidado_antigo():
    linha = {"contas_cobertas": "", "conta": "",
             "avisos": "3 contas sem movimento (10101-3, 10202-5, 10303-0); arquivo único"}
    assert pendencias._contas_da_linha(linha) == ["10101-3", "10202-5", "10303-0"]


def test_desfeito_nao_conta(tmp_path: Path):
    uteis = pendencias.dias_uteis_antes(HOJE, 15)
    processar_dias(tmp_path / "e1", uteis, A)
    with persistencia.conectar() as conexao:
        conexao.execute("UPDATE arquivos SET desfeito_em = '2026-12-06T10:00:00' "
                        "WHERE data_conteudo = ?", (uteis[-1].isoformat(),))
    assert [p.dia for p in pendencias.verificar(HOJE).pendencias] == [uteis[-1]]


def test_cli_pendencias_json(capsys: pytest.CaptureFixture[str]):
    assert app.main(["--pendencias", "--dias", "3", "--json"]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert len(saida["dias_conferidos"]) == 3 and saida["pendencias"] == []
