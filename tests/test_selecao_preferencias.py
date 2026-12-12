"""=================================================================================================
 *  SPTA | tests/test_selecao_preferencias — seleção de arquivos (Fase 1) e preferências
 *  separar_soltos → pastas e .RET entram; demais e inexistentes são ignorados com o motivo
 *  juntar_caminhos / pastas_de → sem repetição (sem diferenciar maiúsculas)
 *  Etapas e motivo do Processar desabilitado
 *  preferencias → JSON na tabela configuracoes; últimas 5 pastas sem repetir
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path

import pytest

from spta import preferencias
from spta.interface import selecao
from spta.interface.selecao import Etapa


@pytest.fixture(autouse=True)
def _banco_isolado(tmp_path, monkeypatch):
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def test_separar_soltos_aceita_pastas_e_ret(tmp_path):
    pasta = tmp_path / "extratos"
    pasta.mkdir()
    ret_maiusculo, ret_minusculo = tmp_path / "A.RET", tmp_path / "b.ret"
    pdf = tmp_path / "c.pdf"
    for arquivo in (ret_maiusculo, ret_minusculo, pdf):
        arquivo.write_text("x")
    itens = selecao.separar_soltos([pasta, ret_maiusculo, ret_minusculo, pdf,
                                    tmp_path / "sumiu.RET"])
    assert itens.aceitos == [pasta, ret_maiusculo, ret_minusculo]
    assert itens.ignorados == [(pdf, selecao.MOTIVO_EXTENSAO),
                               (tmp_path / "sumiu.RET", selecao.MOTIVO_INEXISTENTE)]


def test_descrever_ignorados_limita_a_lista():
    ignorados = [(Path(f"C:/x/{n}.pdf"), selecao.MOTIVO_EXTENSAO) for n in range(7)]
    texto = selecao.descrever_ignorados(ignorados, limite=3)
    assert texto.startswith("7 item(ns) ignorado(s): 0.pdf (não é arquivo .RET)")
    assert texto.endswith("e mais 4")
    assert selecao.descrever_ignorados([]) == ""


def test_juntar_caminhos_sem_repetir():
    assert selecao.juntar_caminhos(["C:/A/x.RET"], ["c:/a/X.ret", "C:/B"]) == [
        str(Path("C:/A/x.RET")), str(Path("C:/B"))]


def test_pastas_de_usa_a_pasta_do_arquivo(tmp_path):
    arquivo = tmp_path / "a.RET"
    arquivo.write_text("x")
    assert selecao.pastas_de([arquivo, tmp_path]) == [str(tmp_path)]


@pytest.mark.parametrize(("argumentos", "esperada"), [
    ((False, False, 0), Etapa.SELECIONAR),
    ((True, False, 0), Etapa.ANALISAR),
    ((True, True, 0), Etapa.ANALISAR),          # analisado, mas nada pronto
    ((True, True, 3), Etapa.PROCESSAR),
])
def test_etapa_atual(argumentos, esperada):
    assert selecao.etapa_atual(*argumentos) is esperada


def test_etapa_durante_analise_e_processamento():
    assert selecao.etapa_atual(True, True, 3, analisando=True) is Etapa.ANALISAR
    assert selecao.etapa_atual(True, True, 3, processando=True) is Etapa.PROCESSAR


def test_motivo_processar_desabilitado():
    motivo = selecao.motivo_processar_desabilitado
    assert motivo(True, True, True, 5, 5).startswith("Aguarde")
    assert motivo(False, False, False, 0, 0) == "Selecione ao menos um arquivo ou pasta"
    assert "Reanalisar" in motivo(False, True, False, 0, 0)
    assert ".RET" in motivo(False, True, True, 0, 0)
    assert motivo(False, True, True, 4, 0).startswith("Nenhum item pronto")
    assert motivo(False, True, True, 4, 2) == ""
    assert "formato" in motivo(False, True, True, 4, 2, banco_tem_formato=False)


def test_preferencias_guardam_json():
    assert preferencias.obter("teste", "padrao") == "padrao"
    assert preferencias.definir("teste", {"larguras": [1, 2], "aberto": True})
    assert preferencias.obter("teste") == {"larguras": [1, 2], "aberto": True}


def test_preferencias_sem_banco_usam_padrao(monkeypatch):
    def falhar():
        raise OSError("sem acesso")
    monkeypatch.setattr(preferencias.persistencia, "conectar", falhar)
    assert preferencias.obter("x", 7) == 7
    assert preferencias.definir("x", 1) is False


def test_ultimas_pastas_cinco_sem_repetir():
    for numero in range(7):
        preferencias.registrar_pastas([f"C:/p{numero}"])
    preferencias.registrar_pastas(["c:/P3"])  # já existe: sobe para o topo, sem duplicar
    lista = preferencias.ultimas_pastas()
    assert len(lista) == preferencias.LIMITE_ULTIMAS_PASTAS
    assert lista[0] == str(Path("c:/P3"))
    assert [p.casefold() for p in lista].count(str(Path("c:/p3")).casefold()) == 1
    assert str(Path("C:/p0")) not in lista


# --- Fase 3: prévia da nomenclatura ------------------------------------------------------- #
def test_exemplo_real_usa_o_primeiro_item_com_novo_caminho():
    class Linha:
        def __init__(self, original, novo):
            self.arquivo_original, self.novo_caminho = original, novo

    linhas = [Linha("ruim.RET", ""), Linha("A.RET", r"12.2026\01.12\551.txt"),
              Linha("B.RET", r"12.2026\01.12\883.txt")]
    assert selecao.exemplo_real(linhas) == selecao.ExemploReal("A.RET", r"12.2026\01.12\551.txt")
    assert selecao.exemplo_real([Linha("x.RET", "")]) is None


def test_explicar_nomenclatura_lista_variaveis_e_exemplo():
    from spta.nomenclatura import REGRA_PADRAO
    texto = selecao.explicar_nomenclatura(
        REGRA_PADRAO, selecao.ExemploReal("A.RET", r"12.2026\01.12\551.txt"))
    assert "Regra: Padrão SPTA" in texto
    assert "{CONTA} = conta sem DV" in texto and "{MES} = mês com 2 dígitos" in texto
    assert r"A.RET  →  12.2026\01.12\551.txt" in texto
    assert "Configurações → Regras de nomenclatura" in texto
    assert "Selecione arquivos" in selecao.explicar_nomenclatura(REGRA_PADRAO, None)
