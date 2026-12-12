"""=================================================================================================
 *  SPTA | tests/test_renomear_pdf_extras — resumo final e visualização da tela Renomear PDF
 *  Cobre: contagens/título do resumo (normal e cancelado), CSV exportado (cabeçalho, linhas,
 *         utf-8 com BOM e ";"), visualização da 1ª página com texto extraído e PDF danificado
 *         (os testes de visualização são pulados sem a dependência opcional pypdfium2)
 *  ============================================================================================ """
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from spta import renomeacao
from spta.interface import pdf_modelo
from spta.interface import visualizacao_pdf as visualizacao
from spta.interface.resumo_pdf import CABECALHO_CSV, ResumoPdf
from spta.renomeacao import DadosPdf, ItemPdf

DADOS = DadosPdf("ALFA", "12", "3", "45")


def _item(tmp_path: Path, nome: str, situacao: str, motivo: str = "") -> ItemPdf:
    destino = tmp_path / f"ALFA - {nome}"
    return ItemPdf(tmp_path / nome, DADOS, destino, situacao, motivo)


def test_resumo_conta_e_descreve(tmp_path):
    itens = (_item(tmp_path, "a.pdf", renomeacao.RENOMEADO),
             _item(tmp_path, "b.pdf", renomeacao.ERRO, "arquivo em uso por outro programa"),
             _item(tmp_path, "c.pdf", renomeacao.PRONTO))
    resumo = ResumoPdf(itens, 2.0, "EXEC-1", cancelado=True)
    assert (resumo.renomeados, resumo.erros, resumo.nao_executados) == (1, 1, 1)
    assert resumo.titulo == "Renomeação cancelada"
    assert "1 não executado(s)" in resumo.frase()
    rotulos = [rotulo for rotulo, _texto in resumo.linhas_problema()]
    assert rotulos == ["ERRO", "NÃO EXECUTADO"]  # erros antes dos que não rodaram
    assert resumo.pastas == [tmp_path]


def test_resumo_sem_problemas_e_sucesso(tmp_path):
    resumo = ResumoPdf((_item(tmp_path, "a.pdf", renomeacao.RENOMEADO),), 1.0)
    assert (resumo.titulo, resumo.tipo) == ("Renomeação concluída", "sucesso")
    assert resumo.linhas_problema() == []


def test_resumo_grava_csv(tmp_path):
    itens = (_item(tmp_path, "a.pdf", renomeacao.RENOMEADO),
             _item(tmp_path, "b.pdf", renomeacao.BLOQUEADO, "já existe um arquivo com esse nome"))
    resumo = ResumoPdf(itens, 1.0)
    caminho = tmp_path / resumo.nome_csv()
    resumo.gravar_csv(caminho)
    assert caminho.read_bytes().startswith(b"\xef\xbb\xbf")  # o Excel reconhece os acentos
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))
    assert tuple(linhas[0]) == CABECALHO_CSV
    assert len(linhas) == 3
    assert linhas[1][0] == "a.pdf" and "ALFA" in linhas[1][1]
    assert "já existe" in linhas[2][-1]
    assert resumo.nome_csv().startswith("SPTA_renomear_pdf_")


# --- visualização (opcional) -------------------------------------------------------------- #
def _pdf_com_texto(linhas: list[str]) -> bytes:
    conteudo = "BT /F1 14 Tf 60 780 Td 18 TL " + " ".join(f"({t}) Tj T*" for t in linhas) + " ET"
    objetos = ["<< /Type /Catalog /Pages 2 0 R >>",
               "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(conteudo)} >>\nstream\n{conteudo}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    saida, posicoes = b"%PDF-1.4\n", []
    for numero, objeto in enumerate(objetos, 1):
        posicoes.append(len(saida))
        saida += f"{numero} 0 obj\n{objeto}\nendobj\n".encode("latin-1")
    xref = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    saida += b"".join(f"{p:010d} 00000 n \n".encode() for p in posicoes)
    saida += (f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n"
              f"%%EOF").encode()
    return saida


sem_pdfium = pytest.mark.skipif(not visualizacao.disponivel(),
                                reason="pypdfium2 (opcional) não instalado")


@sem_pdfium
def test_visualizacao_gera_imagem_e_texto(tmp_path):
    caminho = tmp_path / "nota.pdf"
    caminho.write_bytes(_pdf_com_texto(["NOTA FISCAL DE SERVICOS", "NFS-e N 1200",
                                        "Contrato n 4455", "CNPJ 12.345.678/0001-90"]))
    resultado = visualizacao.gerar(caminho, 300)
    assert not resultado.erro
    assert resultado.ppm.startswith(b"P6") and resultado.largura == 300
    assert resultado.paginas == 1
    sugestoes = pdf_modelo.sugestoes_do_texto(resultado.texto)
    assert "1200" in sugestoes["nota_fiscal"]
    assert "4455" in sugestoes["contrato"]
    assert sugestoes["cnpj"] == ["12.345.678/0001-90"]


@sem_pdfium
def test_visualizacao_pdf_danificado_tem_mensagem(tmp_path):
    caminho = tmp_path / "quebrado.pdf"
    caminho.write_bytes(b"%PDF-1.4\nisto nao e um pdf")
    resultado = visualizacao.gerar(caminho, 300)
    assert resultado.erro and not resultado.ppm


def test_sem_biblioteca_avisa(monkeypatch, tmp_path):
    monkeypatch.setattr(visualizacao, "_pdfium", None)
    assert not visualizacao.disponivel()
    assert visualizacao.gerar(tmp_path / "x.pdf", 100).erro == visualizacao.MENSAGEM_SEM_BIBLIOTECA
