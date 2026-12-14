"""=================================================================================================
 *  SPTA | tests/test_cadastro — cadastro de contas e variáveis {EMPRESA}/{APELIDO}/{CNPJ}
 *  Validação   → CNPJ com dígitos verificadores, nomes seguros para pasta, conta com DV
 *  Planejamento→ conta cadastrada vai para a pasta da empresa; sem cadastro fica BLOQUEADA
 *                (e as outras contas do mesmo .RET também), nada é movido
 *  ============================================================================================ """
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import cadastro, nomenclatura, servico
from spta.cadastro import ContaCadastrada
from spta.dominio import Status

CNPJ_VALIDO = "11.222.333/0001-81"
REGRA_EMPRESA = nomenclatura.RegraNomenclatura(
    "Por empresa", pasta="{EMPRESA}\\{MES}.{ANO}\\{DIA}.{MES}", arquivo="{CONTA} {APELIDO}")


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


@pytest.mark.parametrize(("cnpj", "valido"), [
    (CNPJ_VALIDO, True), ("11222333000181", True), ("11.222.333/0001-82", False),
    ("11111111111111", False), ("123", False)])
def test_cnpj(cnpj: str, valido: bool):
    assert cadastro.cnpj_valido(cnpj) is valido


def test_salvar_normaliza_e_altera():
    salva = cadastro.salvar(ContaCadastrada("BB", " 7001-0 ", "1234", "  movimento ",
                                            "ACME  LTDA", CNPJ_VALIDO))
    assert (salva.banco, salva.conta, salva.apelido, salva.empresa, salva.cnpj) == (
        "bb", "7001-0", "movimento", "ACME LTDA", "11222333000181")
    assert salva.cnpj_formatado == CNPJ_VALIDO
    cadastro.salvar(ContaCadastrada("bb", "7001-0", empresa="OUTRA"))  # mesma conta = altera
    assert [c.empresa for c in cadastro.listar()] == ["OUTRA"]
    cadastro.salvar(ContaCadastrada("bb", "10101-3", "3001-9", empresa="ACME"))  # agência c/ DV
    with pytest.raises(ValueError, match="Agência"):
        cadastro.salvar(ContaCadastrada("bb", "10101-3", "22A4", empresa="ACME"))
    cadastro.excluir("bb", "10101-3")
    assert cadastro.excluir("bb", "7001-0") and cadastro.listar() == []


@pytest.mark.parametrize(("conta", "trecho"), [
    (ContaCadastrada("bb", "7001", empresa="X"), "Conta"),
    (ContaCadastrada("bb", "7001-0", empresa="A/B"), "caracteres não permitidos"),
    (ContaCadastrada("bb", "7001-0", empresa="ACME."), "ponto"),
    (ContaCadastrada("bb", "7001-0", cnpj="11.222.333/0001-82"), "CNPJ"),
    (ContaCadastrada("bb", "7001-0"), "ao menos")])
def test_salvar_recusa_invalida(conta: ContaCadastrada, trecho: str):
    with pytest.raises(ValueError, match=trecho):
        cadastro.salvar(conta)


def test_regra_com_variaveis_do_cadastro_e_valida():
    assert nomenclatura.validar_regra(REGRA_EMPRESA) == []
    assert nomenclatura.exemplo(REGRA_EMPRESA) == (
        "EMPRESA EXEMPLO\\12.2026\\01.12\\551 MOVIMENTO.txt")
    consolidado = nomenclatura.RegraNomenclatura("x", consolidado="cnab_{EMPRESA}")
    assert any("não existe no arquivo consolidado" in e
               for e in nomenclatura.validar_regra(consolidado))


def _planejar(pasta: Path, contas: list[Conta]):
    gravar(pasta, "extrato.RET", cnab200(date(2026, 12, 1), contas), datetime(2026, 12, 2, 8))
    plano, = servico.analisar([pasta], regra=REGRA_EMPRESA)
    return plano


def test_conta_cadastrada_vai_para_pasta_da_empresa(tmp_path: Path):
    cadastro.salvar(ContaCadastrada("bb", "7001-0", apelido="MOVIMENTO", empresa="ACME"))
    item, = _planejar(tmp_path, [Conta(numero="7001", dv="0", lancamentos=[100])]).itens
    assert item.status is Status.PRONTO
    assert item.destino == tmp_path / "ACME" / "12.2026" / "01.12" / "7001 MOVIMENTO.txt"


def test_conta_sem_cadastro_bloqueia_o_arquivo_inteiro(tmp_path: Path):
    cadastro.salvar(ContaCadastrada("bb", "7001-0", apelido="MOVIMENTO", empresa="ACME"))
    plano = _planejar(tmp_path, [Conta(numero="7001", dv="0", lancamentos=[100]),
                                 Conta(numero="11404", dv="4", lancamentos=[200])])
    cadastrada, sem_cadastro = plano.itens
    assert sem_cadastro.status is Status.ERRO
    assert "{APELIDO}, {EMPRESA}" in sem_cadastro.detalhe
    assert cadastrada.status is Status.BLOQUEADO  # o .RET não sai pela metade
    servico.processar([plano])
    assert (tmp_path / "extrato.RET").exists() and not (tmp_path / "ACME").exists()


def test_contas_conhecidas_sem_cadastro(tmp_path: Path):
    gravar(tmp_path, "a.RET", cnab200(date(2026, 12, 1), [Conta(numero="7001", dv="0",
                                                                 lancamentos=[1])]),
           datetime(2026, 12, 2))
    servico.processar(servico.analisar([tmp_path]))
    assert ("bb", "", "7001-0") in [(b, "", c) for b, _a, c in cadastro.contas_conhecidas()]
    cadastro.salvar(ContaCadastrada("bb", "7001-0", empresa="ACME"))
    assert cadastro.contas_conhecidas() == []


def test_aplicar_padrao_a_todas(tmp_path: Path):
    gravar(tmp_path, "a.RET", cnab200(date(2026, 12, 1), [Conta(numero="7001", dv="0",
                                                                 lancamentos=[1])]),
           datetime(2026, 12, 2))
    servico.processar(servico.analisar([tmp_path]))
    cadastro.salvar(ContaCadastrada("bb", "10101-3", apelido="X", empresa="ACME"))
    with pytest.raises(ValueError, match="padrão"):  # sem padrão definido: nada é gravado
        cadastro.aplicar_padrao_a_todas()
    with pytest.raises(ValueError, match="CNPJ"):
        cadastro.definir_padrao("Matriz", "EMPRESA EXEMPLO", "11.222.333/0001-82")
    cadastro.definir_padrao(" Matriz ", "EMPRESA  EXEMPLO", CNPJ_VALIDO)
    assert cadastro.obter_padrao() == cadastro.DadosPadrao("Matriz", "EMPRESA EXEMPLO",
                                                           "11222333000181")
    assert cadastro.aplicar_padrao_a_todas() == 2
    assert {(c.conta, c.apelido, c.empresa, c.cnpj) for c in cadastro.listar()} == {
        (conta, "Matriz", "EMPRESA EXEMPLO", "11222333000181")
        for conta in ("7001-0", "10101-3")}
    assert cadastro.contas_conhecidas() == []


CNPJS_FICTICIOS = {"11222333000181", "11222333000182", "12345678000195", "12345678000190"}


def test_so_cnpj_ficticio_no_codigo_fonte():
    """CNPJ real fica só no banco local (padrão do cadastro), nunca no repositório."""
    raiz = Path(__file__).resolve().parents[1]
    padrao = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
    for arquivo in [*raiz.glob("src/spta/**/*.py"), *raiz.glob("tests/*.py"), raiz / "README.md",
                    *raiz.glob("docs/*.md")]:
        for achado in padrao.findall(arquivo.read_text(encoding="utf-8")):
            if cadastro.cnpj_valido(achado):  # número inválido não identifica ninguém
                assert cadastro.so_digitos(achado) in CNPJS_FICTICIOS, (arquivo, achado)


def test_pagina_contas_lista_e_salva():
    tk = pytest.importorskip("tkinter")
    try:
        raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela para o Tk")
    raiz.withdraw()
    try:
        from spta.interface import tema
        from spta.interface.paginas.contas import PaginaContas

        tema.inicializar(raiz)
        cadastro.definir_padrao("Matriz", "EMPRESA EXEMPLO", CNPJ_VALIDO)
        pagina = PaginaContas(raiz)
        pagina._campos["conta"].set("7001-0")
        pagina._campos["empresa"].set("ACME")
        pagina._salvar()
        assert pagina._mensagem.cget("text").startswith("Salvo")
        linhas = [pagina._grade.item(i, "values") for i in pagina._grade.get_children()]
        assert linhas == [("bb", "", "7001-0", "Matriz", "ACME",
                           CNPJ_VALIDO)]  # apelido e CNPJ já vêm do padrão local
        pagina._campos["cnpj"].set("123")
        pagina._salvar()
        assert "CNPJ" in pagina._mensagem.cget("text")
    finally:
        raiz.destroy()
