"""=================================================================================================
 *  SPTA | tests/test_renomeacao — renomeação de PDF, histórico por processo e painel
 *  Obs: banco local isolado por teste (SPTA_DADOS numa pasta temporária); PDFs sintéticos.
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path

import pytest

from spta import desfazer, historico, painel, renomeacao
from spta.renomeacao import DadosPdf

DADOS = DadosPdf(empresa="construtora  alfa", contrato="1234", medicao="1", nota_fiscal="12")
NOME = "CONSTRUTORA ALFA - CONTRATO - 1234 - MEDICAO - 1 - NF 12.pdf"


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def criar_pdf(pasta: Path, nome: str = "scan001.pdf", conteudo: bytes = b"um") -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(b"%PDF-1.7\n" + conteudo + b"\n%%EOF")
    return caminho


# --------------------------------------------------------------------------- campos
def test_nome_padronizado_sempre_em_caixa_alta():
    assert renomeacao.nome_padronizado(DADOS) == NOME


@pytest.mark.parametrize(("campo", "valor"), [
    ("empresa", "ALFA 2"), ("empresa", "ALFA-BETA"), ("empresa", ""),
    ("contrato", "12a"), ("contrato", ""), ("medicao", "1.5"), ("nota_fiscal", "-3")])
def test_campos_invalidos(campo: str, valor: str):
    dados = DadosPdf(**{**DADOS.__dict__, campo: valor})
    assert campo in renomeacao.validar(dados)
    with pytest.raises(ValueError):
        renomeacao.nome_padronizado(dados)


def test_empresa_aceita_acentos():
    assert renomeacao.validar(DadosPdf("construção são joão", "1", "2", "3")) == {}


def test_digitacao_bloqueia_o_que_nao_vale():
    assert renomeacao.texto_permitido("empresa", "Alfa Beta")
    assert not renomeacao.texto_permitido("empresa", "Alfa 1")
    assert renomeacao.texto_permitido("contrato", "0012")
    assert not renomeacao.texto_permitido("nota_fiscal", "12a")


# --------------------------------------------------------------------------- plano
def test_planejar_situacoes(tmp_path: Path):
    pdf = criar_pdf(tmp_path / "in")
    falso = tmp_path / "in" / "falso.pdf"
    falso.write_bytes(b"nao sou pdf")
    itens = renomeacao.carregar([pdf, falso])
    assert itens[0].situacao == renomeacao.PENDENTE
    assert itens[1].situacao == renomeacao.BLOQUEADO
    itens[0].dados = DADOS
    renomeacao.planejar(itens)
    assert itens[0].situacao == renomeacao.PRONTO
    assert itens[0].destino == pdf.with_name(NOME)


def test_nao_sobrescreve_nem_repete_nome(tmp_path: Path):
    a = criar_pdf(tmp_path, "a.pdf", b"a")
    b = criar_pdf(tmp_path, "b.pdf", b"b")
    itens = renomeacao.carregar([a, b])
    for item in itens:
        item.dados = DADOS
    renomeacao.planejar(itens)
    assert {i.situacao for i in itens} == {renomeacao.BLOQUEADO}
    criar_pdf(tmp_path, NOME, b"ocupado")
    itens[1].dados = DadosPdf("ALFA", "1", "1", "2")
    renomeacao.planejar(itens)
    assert itens[0].situacao == renomeacao.BLOQUEADO  # já existe na pasta
    assert itens[1].situacao == renomeacao.PRONTO


# --------------------------------------------------------------------------- renomear
def test_renomear_registra_no_historico_e_pode_desfazer(tmp_path: Path):
    pdf = criar_pdf(tmp_path)
    conteudo = pdf.read_bytes()
    itens = renomeacao.carregar([pdf])
    itens[0].dados = DADOS
    renomeacao.planejar(itens)
    resultado = renomeacao.renomear(itens)

    novo = tmp_path / NOME
    assert resultado.renomeados == 1 and not pdf.exists()
    assert novo.read_bytes() == conteudo
    execucao = historico.obter_execucao(resultado.execucao_id)
    assert execucao.processo == historico.PROCESSO_PDF
    registro = historico.arquivos_da_execucao(execucao.id)[0]
    assert (registro.empresa, registro.contrato, registro.medicao, registro.nota_fiscal) == (
        "CONSTRUTORA ALFA", "1234", "1", "12")
    assert registro.rotulo_status == "Renomeado"

    so_pdf = historico.FiltroHistorico(processo=historico.PROCESSO_PDF)
    so_banco = historico.FiltroHistorico(processo=historico.PROCESSO_BANCARIO)
    assert historico.buscar_execucoes(so_pdf)[1] == 1
    assert historico.buscar_execucoes(so_banco)[1] == 0

    desfeito = desfazer.executar(execucao.id)
    assert desfeito.desfeitos == 1 and pdf.read_bytes() == conteudo and not novo.exists()
    assert historico.obter_execucao(desfeito.execucao_id).processo == historico.PROCESSO_PDF


def test_pdf_alterado_depois_de_carregar_e_bloqueado(tmp_path: Path):
    pdf = criar_pdf(tmp_path)
    itens = renomeacao.carregar([pdf])
    itens[0].dados = DADOS
    renomeacao.planejar(itens)
    pdf.write_bytes(b"%PDF-1.7\noutro conteudo")
    resultado = renomeacao.renomear(itens)
    assert resultado.bloqueados == 1 and pdf.exists()


def test_duplicidade_pelo_conteudo(tmp_path: Path):
    pdf = criar_pdf(tmp_path / "1")
    itens = renomeacao.carregar([pdf])
    itens[0].dados = DADOS
    renomeacao.planejar(itens)
    renomeacao.renomear(itens)
    copia = criar_pdf(tmp_path / "2")  # mesmo conteúdo
    novo = renomeacao.carregar([copia])[0]
    assert novo.duplicidade and novo.avisos[0].startswith(renomeacao.AVISO_JA_RENOMEADO)


# --------------------------------------------------------------------------- painel
def test_painel_separa_os_processos(tmp_path: Path):
    for indice, empresa in enumerate(("ALFA", "BETA")):
        pdf = criar_pdf(tmp_path, f"{indice}.pdf", str(indice).encode())
        itens = renomeacao.carregar([pdf])
        itens[0].dados = DadosPdf(empresa, "10", "1", str(indice + 1))
        renomeacao.planejar(itens)
        renomeacao.renomear(itens)

    dados = painel.montar(agrupamento=painel.POR_EMPRESA, processo=historico.PROCESSO_PDF)
    assert dados.processamentos == 2 and dados.total.processados == 2
    assert dados.empresas == 2 and dados.contratos == 2
    assert [nome for nome, _c in dados.grupos] == ["ALFA", "BETA"]
    assert painel.montar(processo=historico.PROCESSO_BANCARIO).vazio
    with pytest.raises(ValueError):
        painel.montar(agrupamento=painel.POR_BANCO, processo=historico.PROCESSO_PDF)
