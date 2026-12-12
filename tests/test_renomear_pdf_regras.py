"""=================================================================================================
 *  SPTA | tests/test_renomear_pdf_regras — regras novas da tela Renomear PDF
 *  Cobre: limpeza do que é colado/importado, prévia em partes, mensagens de erro do disco,
 *         progresso e cancelamento, conflitos, entrada de arquivos/pastas, filtros e busca,
 *         aplicação em lote, Ctrl+D, sugestões do nome e do texto, memória de empresas,
 *         navegação, importação de planilha (CSV e XLSX) e desfazer a última renomeação
 *  ============================================================================================ """
from __future__ import annotations

import errno
import zipfile
from pathlib import Path

import pytest

from spta import desfazer, historico, planilha, renomeacao
from spta.interface import pdf_modelo as m
from spta.renomeacao import DadosPdf, ItemPdf

COMPLETO = DadosPdf("alfa", "1", "2", "3")
VAZIO = DadosPdf()


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def criar_pdf(pasta: Path, nome: str, conteudo: bytes = b"x") -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(b"%PDF-1.7\n" + conteudo + b"\n%%EOF")
    return caminho


def item(nome: str = "a.pdf", dados: DadosPdf = VAZIO, situacao=renomeacao.PENDENTE):
    novo = ItemPdf(Path("C:/pasta") / nome, dados)
    novo.situacao = situacao
    return novo


# --------------------------------------------------------------------------- campos
def test_limpar_texto_remove_proibidos_e_explica():
    limpo, motivo = renomeacao.limpar_texto("empresa", ' acme/ltda:  "sa" ')
    assert limpo == "ACME LTDA SA"
    assert "proibidos" in motivo and "/" in motivo
    assert renomeacao.limpar_texto("empresa", "Alfa  Beta") == ("ALFA BETA",
                                                               "espaços extras removidos")
    assert renomeacao.limpar_texto("contrato", "12/2025") == ("122025", "só números são aceitos")
    assert renomeacao.limpar_texto("medicao", "7") == ("7", "")


def test_partes_do_nome_montam_o_mesmo_nome():
    partes = renomeacao.partes_do_nome(COMPLETO)
    assert "".join(t for _c, t, _p in partes) == renomeacao.nome_padronizado(COMPLETO)
    vazias = renomeacao.partes_do_nome(DadosPdf("alfa"))
    assert [c for c, _t, preenchido in vazias if not preenchido] == [
        "contrato", "medicao", "nota_fiscal"]
    assert "[medição]" in "".join(t for _c, t, _p in vazias)


@pytest.mark.parametrize(("erro", "trecho"), [
    (FileExistsError(errno.EEXIST, "x"), "já existe"),
    (PermissionError(errno.EACCES, "x"), "sem permissão"),
    (OSError(errno.ENAMETOOLONG, "x"), "muito longo"),
])
def test_mensagens_de_erro_especificas(erro, trecho):
    assert trecho in renomeacao.mensagem_erro(erro)


def test_arquivo_em_uso_no_windows():
    erro = OSError(13, "x")
    erro.winerror = 32
    assert "em uso" in renomeacao.mensagem_erro(erro)


# --------------------------------------------------------------------------- renomear
def _prontos(pasta: Path, quantidade: int) -> list[ItemPdf]:
    itens = renomeacao.carregar([criar_pdf(pasta, f"s{n}.pdf", bytes([65 + n]))
                                 for n in range(quantidade)])
    for n, it in enumerate(itens):
        it.dados = DadosPdf("alfa", "1", "2", str(n + 1))
    renomeacao.planejar(itens)
    return itens


def test_progresso_e_cancelamento(tmp_path: Path):
    itens = _prontos(tmp_path / "in", 4)
    vistos = []
    resultado = renomeacao.renomear(
        itens, ao_progredir=lambda f, t, nome: vistos.append((f, t)),
        cancelado=lambda: len(vistos) >= 2)
    assert vistos == [(1, 4), (2, 4)]
    assert resultado.renomeados == 2 and resultado.cancelado and resultado.nao_executados == 2
    assert [i.situacao for i in itens].count(renomeacao.PRONTO) == 2  # os outros ficam prontos
    assert sorted(p.name for p in (tmp_path / "in").iterdir())[:2] == ["ALFA - CONTRATO - 1 - "
                                                                       "MEDICAO - 2 - NF 1.pdf",
                                                                       "ALFA - CONTRATO - 1 - "
                                                                       "MEDICAO - 2 - NF 2.pdf"]
    registros = historico.arquivos_da_execucao(resultado.execucao_id)
    assert len(registros) == 2


def test_dois_itens_com_o_mesmo_nome_ficam_bloqueados(tmp_path: Path):
    itens = _prontos(tmp_path / "in", 2)
    for it in itens:
        it.dados = COMPLETO
    renomeacao.planejar(itens)
    assert {i.situacao for i in itens} == {renomeacao.BLOQUEADO}
    assert all("mesmo nome" in i.motivo for i in itens)


def test_desfazer_ultima_renomeacao(tmp_path: Path):
    itens = _prontos(tmp_path / "in", 2)
    resultado = renomeacao.renomear(itens)
    execucao = m.ultima_renomeacao_desfazivel()
    assert execucao is not None and execucao.id == resultado.execucao_id
    desfazer.executar(execucao.id)
    assert sorted(p.name for p in (tmp_path / "in").iterdir()) == ["s0.pdf", "s1.pdf"]
    assert m.ultima_renomeacao_desfazivel() is None


# --------------------------------------------------------------------------- entrada
def test_expandir_entrada(tmp_path: Path):
    a = criar_pdf(tmp_path / "p", "a.pdf")
    criar_pdf(tmp_path / "p" / "sub", "b.PDF")
    (tmp_path / "p" / "nota.txt").write_text("x")
    entrada = m.expandir_entrada([tmp_path / "p", tmp_path / "p" / "nota.txt",
                                  tmp_path / "nao_existe.pdf"])
    assert [p.name for p in entrada.pdfs] == ["a.pdf"]
    assert [motivo for _c, motivo in entrada.ignorados] == [m.MOTIVO_NAO_PDF,
                                                           m.MOTIVO_INEXISTENTE]
    com_sub = m.expandir_entrada([tmp_path / "p"], ja_carregados=[a], subpastas=True)
    assert [p.name for p in com_sub.pdfs] == ["b.PDF"] and com_sub.repetidos == 1
    assert "1 PDF(s) já estavam" in m.descrever_entrada(com_sub)


# --------------------------------------------------------------------------- filtros
def test_filtros_busca_e_contagem():
    itens = [item("x.pdf", DadosPdf("ALFA"), renomeacao.PENDENTE),
             item("y.pdf", COMPLETO, renomeacao.PRONTO),
             item("z.pdf", COMPLETO, renomeacao.ERRO),
             item("w.pdf", COMPLETO, renomeacao.IGNORADO)]
    contagem = m.contar(itens)
    assert contagem == {m.TODOS: 4, m.INCOMPLETOS: 1, m.PRONTOS: 1, m.BLOQUEADOS: 1,
                        m.RENOMEADOS: 0}
    assert m.filtrar(itens, m.BLOQUEADOS) == [itens[2]]
    assert m.filtrar(itens, termo="alfa") == itens
    assert m.filtrar(itens, termo="Y.PDF") == [itens[1]]
    assert m.campos_faltando(itens[0]) == {"contrato", "medicao", "nota_fiscal"}
    assert m.campos_faltando(itens[3]) == set()


# --------------------------------------------------------------------------- lote
def test_aplicar_em_lote_conta_sobrescritas():
    itens = [item("a.pdf", DadosPdf("ALFA")), item("b.pdf"),
             item("c.pdf", COMPLETO, renomeacao.RENOMEADO)]
    plano = m.planejar_aplicacao(itens, {"empresa": "BETA"})
    assert plano.afetados == itens[:2] and plano.sobrescritos == 1
    so_vazios = m.planejar_aplicacao(itens, {"empresa": "BETA"}, so_vazios=True)
    assert so_vazios.afetados == [itens[1]] and so_vazios.sobrescritos == 0
    assert m.aplicar(itens, {"empresa": "BETA", "contrato": "9"}, so_vazios=True) == 2
    assert itens[0].dados.empresa == "ALFA" and itens[0].dados.contrato == "9"
    assert itens[1].dados.empresa == "BETA"
    assert itens[2].dados == COMPLETO  # renomeado não muda


def test_preencher_para_baixo():
    itens = [item("a.pdf", DadosPdf(contrato="5")), item("b.pdf"), item("c.pdf", DadosPdf(
        contrato="7"))]
    um = m.preencher_para_baixo(itens, [itens[1]], "contrato")
    assert um.afetados == [itens[1]] and um.sobrescritos == 0
    varios = m.preencher_para_baixo(itens, [itens[0], itens[2], itens[1]], "contrato")
    assert varios.afetados == [itens[1], itens[2]] and varios.sobrescritos == 1
    assert m.preencher_para_baixo(itens, [itens[0]], "contrato") is None


# --------------------------------------------------------------------------- sugestões
@pytest.mark.parametrize(("nome", "esperado"), [
    ("scan_contrato_123_med_4_NF-567.pdf", {"contrato": "123", "medicao": "4",
                                            "nota_fiscal": "567"}),
    ("CT 0045 - BM 2 - NFSe 991.pdf", {"contrato": "0045", "medicao": "2",
                                       "nota_fiscal": "991"}),
    ("Medição nº 3.pdf", {"medicao": "3"}),
    ("digitalizado.pdf", {}),
    ("ALFA BETA - CONTRATO - 1 - MEDICAO - 2 - NF 3.pdf",
     {"empresa": "ALFA BETA", "contrato": "1", "medicao": "2", "nota_fiscal": "3"}),
])
def test_sugerir_do_nome(nome, esperado):
    assert m.sugerir_do_nome(nome) == esperado


def test_padrao_configurado_invalido_volta_ao_padrao():
    padroes = m.compilar_padroes({"contrato": "(", "nota_fiscal": r"doc(\d+)", "x": "y"})
    assert m.sugerir_do_nome("ct 1 doc77.pdf", padroes) == {"contrato": "1",
                                                            "nota_fiscal": "77"}


def test_sugestoes_do_texto():
    texto = ("PRESTADOR CNPJ 12.345.678/0001-90\nNFS-e Nº 000123\nContrato nº 4455\n"
             "Nota Fiscal: 123")
    sugestoes = m.sugestoes_do_texto(texto)
    assert sugestoes["nota_fiscal"] == ["123"]
    assert sugestoes["contrato"] == ["4455"]
    assert sugestoes["cnpj"] == ["12.345.678/0001-90"]


def test_memoria_de_empresas_e_contratos():
    memoria = m.Memoria()
    memoria.registrar_varios([("alfa", "1"), ("beta", "9"), ("alfa", "2")])
    assert memoria.empresas() == ["ALFA", "BETA"]
    assert memoria.empresas("be") == ["BETA"]
    assert memoria.contratos_de("alfa")[:2] == ["1", "2"]
    assert memoria.contratos_de("alfa") == ["1", "2", "9"]  # os da empresa primeiro


def test_navegacao():
    itens = [item("a.pdf", situacao=renomeacao.PRONTO), item("b.pdf"),
             item("c.pdf", situacao=renomeacao.PRONTO), item("d.pdf")]
    assert m.texto_posicao(itens, itens[2]) == "3 de 4"
    assert m.proximo_incompleto(itens, itens[1]) is itens[3]
    assert m.proximo_incompleto(itens, itens[3]) is itens[1]
    assert m.proximo_incompleto(itens[:1], itens[0]) is None


# --------------------------------------------------------------------------- planilha
def test_importar_csv(tmp_path: Path):
    arquivo = tmp_path / "dados.csv"
    arquivo.write_text("Nome do arquivo;Empresa;Nº Contrato;Medição;NF\n"
                       "a.pdf;Alfa/Ltda;1;2;3\nB;Beta;;;\nfalta.pdf;X;1;1;1\n",
                       encoding="cp1252")
    linhas = planilha.ler(arquivo)
    itens = [item("a.pdf", DadosPdf(contrato="9")), item("b.pdf"), item("c.pdf")]
    plano = m.planejar_importacao(itens, linhas)
    assert plano.nao_encontrados == ["falta.pdf"] and plano.sem_linha == 1
    assert plano.sobrescritos == 1 and plano.ajustes
    assert m.aplicar_importacao(plano) == 2
    assert itens[0].dados == DadosPdf("ALFA LTDA", "1", "2", "3")
    assert itens[1].dados.empresa == "BETA"


def _xlsx(caminho: Path) -> None:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} xmlns:r="http://schemas.openxmlformats'
                   f'.org/officeDocument/2006/relationships"><sheets><sheet name="A" '
                   f'sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '</Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}><si><t>Arquivo</t></si><si><t>NF</t>'
                   f'</si><si><t>a.pdf</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml",
                   f'<worksheet {ns}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                   f'<c r="C1" t="s"><v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v>'
                   f'</c><c r="C2"><v>45.0</v></c></row></sheetData></worksheet>')


def test_ler_xlsx_sem_dependencias(tmp_path: Path):
    arquivo = tmp_path / "dados.xlsx"
    _xlsx(arquivo)
    assert planilha.ler(arquivo) == [["Arquivo", "", "NF"], ["a.pdf", "", "45"]]
    with pytest.raises(planilha.ErroPlanilha):
        planilha.ler(tmp_path / "velho.xls")


def test_importacao_sem_coluna_de_arquivo():
    plano = m.planejar_importacao([item()], [["Empresa", "NF"], ["A", "1"]])
    assert "nome do arquivo" in plano.erro
