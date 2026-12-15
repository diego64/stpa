"""=================================================================================================
 *  SPTA | tests/test_telas_web — ponte das telas da interface web (spta.telas_web)
 *  Arquivos     → processamento com progresso em segundo plano, resumo, remover e limpar
 *  Renomear PDF → carregar, digitar (com limpeza do que o campo não aceita), lote, renomear
 *                 com progresso, desfazer, prévia (PPM → BMP) e uma chamada por vez (trava)
 *  Consultas    → Histórico (busca, arquivos, desfazer), Contas, Painel, Lançamentos, Logs
 *  Sistema      → regras de nomenclatura (conferir, salvar, ativar, excluir), Layouts, Ajuda
 *  Obs: banco local isolado em tmp_path (SPTA_DADOS); só dados fictícios.
 *  ============================================================================================ """
from __future__ import annotations

import struct
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta.ponte_web import Api
from spta.telas_web.renomear import ppm_para_bmp


@pytest.fixture(autouse=True)
def _dados_isolados(monkeypatch, tmp_path):
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def _extratos(pasta: Path) -> Path:
    gravar(pasta, "a.RET", cnab200(date(2026, 12, 1), [Conta(lancamentos=[100, -50])]),
           datetime(2026, 12, 2, 8))
    return pasta


def _processar(api: Api, pasta: Path) -> dict:
    assert api.listar([str(pasta)], False, "bb")["resumo"]["prontos"] == 1
    assert "pergunta" in api.arquivos_confirmacao()
    assert api.arquivos_processar_iniciar()["ultimo"]
    api._tarefa_proc.esperar(30)
    return api.arquivos_progresso()


def _pdfs(pasta: Path, quantidade: int = 2) -> Path:
    pasta.mkdir(parents=True)
    for n in range(quantidade):
        (pasta / f"medicao_{n}.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    return pasta


def _preencher(api: Api, indice: int) -> None:
    for campo, valor in (("empresa", "empresa exemplo"), ("contrato", "123"), ("medicao", "1"),
                         ("nota_fiscal", str(40 + indice))):
        api.pdf_editar(indice, campo, valor)


# ------------------------------------------------------------------------ Arquivos bancários
def test_processar_em_segundo_plano_e_resumo(tmp_path):
    api = Api()
    final = _processar(api, _extratos(tmp_path / "extratos"))
    assert final["rodando"] is False and final["situacao"] == "CONCLUIDA"
    assert final["resumo_final"]["titulo"] and final["logs"]
    assert final["linhas"][0]["s"] == "s"  # Sucesso
    assert api.arquivos_progresso() == {"rodando": False}
    assert not api.ocupado()


def test_remover_e_limpar_nao_apagam_do_disco(tmp_path):
    pasta = _extratos(tmp_path / "extratos")
    api = Api()
    api.listar([str(pasta / "a.RET")], False, "bb")
    visao = api.arquivos_remover(str(pasta / "a.RET"))
    assert visao["linhas"] == [] and "Nada foi apagado" in visao["mensagem"]
    assert (pasta / "a.RET").is_file()
    assert api.arquivos_limpar()["linhas"] == []


# ------------------------------------------------------------------------ Renomear PDF
def test_renomear_pdf_do_inicio_ao_desfazer(tmp_path):
    pasta = _pdfs(tmp_path / "pdfs")
    api = Api()
    assert api.pdf_adicionar([str(pasta)])["mensagem"] == "2 PDF(s) adicionado(s) à lista."
    assert api.pdf_estado()["contagem"]["incompletos"] == 2
    _preencher(api, 0)
    assert api.pdf_editar(1, "nota_fiscal", "45a") == {
        "valor": "45", "motivo": "só números são aceitos"}
    lote = api.pdf_aplicar_lote({"empresa": "EMPRESA EXEMPLO", "contrato": "123"}, True, [])
    assert "aplicado(s) em 1 PDF(s)" in lote["mensagem"]
    api.pdf_editar(1, "medicao", "2")
    estado = api.pdf_estado()
    assert estado["prontos"] == 2 and estado["itens"][0]["dados"]["empresa"] == "EMPRESA EXEMPLO"
    assert estado["itens"][0]["previa"]["nome"] == \
        "EMPRESA EXEMPLO - CONTRATO - 123 - MEDICAO - 1 - NF 40.pdf"

    confirmacao = api.pdf_confirmacao()
    assert len(confirmacao["linhas"]) == 2 and confirmacao["pequeno"]
    assert api.pdf_renomear_iniciar() == {}
    api._tarefa_pdf.esperar(30)
    resumo = api.pdf_progresso()["resumo"]
    assert resumo["titulo"] == "Renomeação concluída" and resumo["execucao_id"]
    assert (pasta / "EMPRESA EXEMPLO - CONTRATO - 123 - MEDICAO - 2 - NF 45.pdf").is_file()
    assert api.pdf_estado()["contagem"]["renomeados"] == 2

    plano = api.pdf_desfazer_planejar()
    assert plano["id"] == resumo["execucao_id"] and len(plano["linhas"]) == 2
    assert "2 PDF(s)" in api.pdf_desfazer_executar(plano["id"])["mensagem"]
    assert sorted(p.name for p in pasta.iterdir()) == ["medicao_0.pdf", "medicao_1.pdf"]
    assert api.pdf_estado()["contagem"]["renomeados"] == 0


def test_pdf_lote_pede_confirmacao_ao_sobrescrever_e_remove_so_da_lista(tmp_path):
    pasta = _pdfs(tmp_path / "pdfs")
    api = Api()
    api.pdf_adicionar([str(pasta)])
    api.pdf_editar(0, "empresa", "ALFA")
    api.pdf_editar(1, "empresa", "BETA")
    assert "substituído" in api.pdf_aplicar_lote({"empresa": "GAMA"}, True, [])["confirmar"]
    api.pdf_aplicar_lote({"empresa": "GAMA"}, True, [], confirmado=True)
    assert {i["dados"]["empresa"] for i in api.pdf_estado()["itens"]} == {"GAMA"}
    assert "removido" in api.pdf_remover([0])["mensagem"]
    assert len(api.pdf_estado()["itens"]) == 1 and len(list(pasta.iterdir())) == 2


def test_ppm_para_bmp():
    ppm = b"P6\n# comentario\n2 1\n255\n" + bytes([255, 0, 0, 0, 0, 255])
    bmp = ppm_para_bmp(ppm)
    assert bmp[:2] == b"BM" and struct.unpack("<ii", bmp[18:26]) == (2, 1)
    assert bmp[54:60] == bytes([0, 0, 255, 255, 0, 0])  # BGR


def test_metodos_da_lista_de_pdfs_usam_a_trava():
    assert all(getattr(Api, nome).__wrapped__ for nome in (
        "pdf_estado", "pdf_editar", "pdf_aplicar_lote", "pdf_progresso", "pdf_adicionar"))


# ------------------------------------------------------------------------ Consultas
def test_historico_mostra_e_desfaz_o_processamento(tmp_path):
    pasta = _extratos(tmp_path / "extratos")
    api = Api()
    _processar(api, pasta)
    busca = api.historico_buscar({"periodo": "Todo o período"}, 0)
    execucao = busca["execucoes"][0]
    assert busca["total"] == 1 and execucao["pode_desfazer"]
    assert api.historico_arquivos(execucao["id"])[0]["valores"][0] == "a.RET"
    assert api.historico_buscar({"periodo": "Personalizado", "de": "99/99/9999"})[
        "aviso_filtro"].startswith("Período inválido")
    assert api.desfazer_planejar(execucao["id"])["permitido"]
    assert api.desfazer_executar(execucao["id"])["desfeitos"] == 1
    assert (pasta / "a.RET").is_file()


def test_contas_cadastro_e_padrao():
    api = Api()
    assert "Salvo" in api.contas_salvar({"banco": "bb", "agencia": "3001", "conta": "7001-0",
                                         "apelido": "Conta Exemplo",
                                         "empresa": "EMPRESA EXEMPLO",
                                         "cnpj": "11.222.333/0001-81"})["mensagem"]
    lista = api.contas_listar()
    assert lista["cadastradas"][0]["cnpj"] == "11.222.333/0001-81"
    assert api.contas_definir_padrao("Exemplo", "EMPRESA EXEMPLO", "11222333000181") == {
        "mensagem": "Padrão salvo neste computador."}
    assert api.contas_padrao()["vazio"] is False
    assert "excluído" in api.contas_excluir("bb", "7001-0")["mensagem"]


def test_painel_lancamentos_e_logs(tmp_path):
    api = Api()
    _processar(api, _extratos(tmp_path / "extratos"))
    painel = api.painel_dados("BANCARIO", "Todo o período", "", "", "Banco")
    indicadores = {i["chave"]: i["valor"] for i in painel["indicadores"]}
    assert indicadores["processamentos"] == "1" and indicadores["processados"] == "1"
    assert painel["tabela"]["linhas"][-1]["valores"][0] == "Total"
    lancamentos = api.lancamentos_buscar("", "", "")
    assert len(lancamentos["linhas"]) == 2
    assert api.lancamentos_buscar("", "32/13/2026", "")["erro"].startswith("Data inválida")
    logs = api.logs_listar()
    assert logs and api.logs_ler(logs[0]["caminho"])["registros"]
    assert api.eventos_buscar({"periodo": "Todo o período"})["total"] > 0


# ------------------------------------------------------------------------ Sistema
def test_regras_de_nomenclatura():
    api = Api()
    assert api.regra_conferir({"nome": "", "pasta": "", "arquivo": ""})["erros"]
    salva = api.regra_salvar({"nome": "Por conta", "pasta": "{ANO}", "arquivo": "{CONTA}",
                              "consolidado": "c_{DIA}"})
    assert salva["erros"] == [] and salva["em_uso"] is False
    regra_id = salva["regra"]["id"]
    assert api.regra_ativar(regra_id) == {}
    ativa = [r for r in api.configuracoes_dados()["regras"] if r["ativa"]]
    assert [r["nome"] for r in ativa] == ["Por conta"]
    api.regra_ativar(None)
    assert api.regra_excluir(regra_id) == {}


def test_layouts_ajuda_e_tema():
    api = Api()
    assert any(b["layouts"] for b in api.layouts_dados())
    ajuda = api.ajuda_dados()
    assert ajuda["secoes"] and ajuda["atalhos"] and ajuda["linha_de_comando"]
    assert api.tema_obter() == "claro"
    api.tema_definir("escuro")
    assert api.tema_obter() == "escuro"
