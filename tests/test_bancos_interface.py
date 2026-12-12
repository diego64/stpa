"""=================================================================================================
 *  SPTA | tests/test_bancos_interface — seleção de banco (Fase 2), sem abrir janelas
 *  Fichas   → dados de spta.bancos + cor/iniciais; contraste das iniciais >= 4.5
 *  Muitos   → bancos_visiveis: até 6 na linha, selecionado sempre visível; busca
 *  Chips    → Filtros.layouts_somente restringe a lista e conta como filtro ativo
 *  Contraste → cálculo WCAG conferido com valores conhecidos
 *  ============================================================================================ """
from __future__ import annotations

import pytest

from spta.bancos import BANCOS, Banco
from spta.interface import contraste, identidade_bancos
from spta.interface.apresentacao import filtrar
from spta.interface.componentes.painel_filtros import Filtros
from spta.interface.identidade_bancos import bancos_visiveis, ficha, fichas, filtrar_fichas


def test_contraste_valores_conhecidos():
    assert contraste.razao("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contraste.razao("#FFFFFF", "#FFFFFF") == pytest.approx(1.0)
    assert contraste.razao("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)
    with pytest.raises(ValueError):
        contraste.luminancia("#FFF")


def test_fichas_seguem_o_cadastro_de_bancos():
    lista = fichas()
    assert [f.codigo for f in lista] == [b.codigo for b in BANCOS]
    bb = lista[0]
    assert (bb.compe, bb.layouts, bb.tem_formato) == ("001", ("CNAB240", "CNAB200", "TEXTO"),
                                                      True)
    assert bb.logo is None  # sem arquivo de logo: usa as iniciais


@pytest.mark.parametrize("identidade", identidade_bancos.IDENTIDADES.values())
def test_iniciais_legiveis_sobre_a_cor_do_banco(identidade):
    assert contraste.razao(identidade.cor_texto, identidade.cor) >= contraste.MINIMO_TEXTO


def test_banco_sem_identidade_usa_cor_neutra_e_iniciais():
    novo = ficha(Banco(codigo="novo", nome="Banco Exemplo de Teste", sigla="X", compe="999"))
    assert (novo.cor, novo.iniciais, novo.tem_formato) == (identidade_bancos.COR_PADRAO, "BE",
                                                           False)
    assert contraste.razao(identidade_bancos.COR_TEXTO_PADRAO,
                           identidade_bancos.COR_PADRAO) >= contraste.MINIMO_TEXTO


def test_bancos_visiveis_ate_o_limite():
    codigos = [f"b{n}" for n in range(9)]
    assert bancos_visiveis(codigos[:4], "b0") == (codigos[:4], [])
    visiveis, ocultos = bancos_visiveis(codigos, "b1")
    assert visiveis == codigos[:6] and ocultos == codigos[6:]


def test_banco_selecionado_oculto_ocupa_a_ultima_vaga():
    codigos = [f"b{n}" for n in range(9)]
    visiveis, ocultos = bancos_visiveis(codigos, "b8")
    assert visiveis == ["b0", "b1", "b2", "b3", "b4", "b8"]
    assert ocultos == ["b5", "b6", "b7"]


def test_busca_de_bancos_por_nome_codigo_e_compe():
    lista = fichas()
    assert [f.codigo for f in filtrar_fichas(lista, "caixa")] == ["caixa"]
    assert [f.codigo for f in filtrar_fichas(lista, "341")] == ["itau"]
    assert [f.codigo for f in filtrar_fichas(lista, "banco brasil")] == ["bb"]
    assert len(filtrar_fichas(lista, "")) == len(lista)
    assert filtrar_fichas(lista, "inexistente") == []


def test_chips_de_layout_filtram_a_lista():
    filtros = Filtros()
    disponiveis = ["CNAB200", "CNAB240", "TEXTO"]
    assert filtros.layouts_visiveis(disponiveis) is None
    filtros.layouts_somente.add("CNAB240")
    assert filtros.layouts_visiveis(disponiveis) == {"CNAB240"}
    assert filtros.quantidade_ativa == 1
    filtros.layouts_ocultos.add("CNAB240")  # desmarcado no painel: o painel prevalece
    assert filtros.layouts_visiveis(disponiveis) == set()
    filtros.limpar()
    assert filtros.layouts_visiveis(disponiveis) is None and filtros.quantidade_ativa == 0


def test_filtro_de_layout_aplicado_nas_linhas():
    class Linha:
        def __init__(self, layout):
            self.layout, self.status = layout, "PRONTO"

        def campos_pesquisa(self):
            return (self.layout,)

    linhas = [Linha("CNAB240"), Linha("CNAB200"), Linha("CNAB240")]
    filtros = Filtros()
    filtros.layouts_somente.add("CNAB240")
    visiveis = filtrar(linhas, "", filtros.layouts_visiveis(["CNAB200", "CNAB240"]), None)
    assert [linha.layout for linha in visiveis] == ["CNAB240", "CNAB240"]
