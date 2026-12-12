"""=================================================================================================
 *  SPTA | tests/test_atalhos — registro central de atalhos (Fase 6)
 *  Sem sequência do Tk repetida, atalhos pedidos presentes, dicas formatadas e grupos na
 *  ordem em que aparecem na Ajuda
 *  ============================================================================================ """
from __future__ import annotations

from spta.interface import atalhos


def test_nenhuma_sequencia_repetida():
    sequencias = [s for a in atalhos.ATALHOS for s in a.sequencias]
    assert len(sequencias) == len(set(sequencias))
    assert all(s.startswith("<") and s.endswith(">") for s in sequencias)


def test_acoes_unicas_e_atalhos_pedidos():
    acoes = [a.acao for a in atalhos.ATALHOS]
    assert len(acoes) == len(set(acoes))
    pedidos = {"pasta": "Ctrl+O", "arquivos": "Ctrl+Shift+O", "processar": "Ctrl+Enter",
               "reanalisar": "F5", "pesquisar": "Ctrl+F", "cancelar": "Esc"}
    for acao, teclas in pedidos.items():
        assert atalhos.teclas(acao) == teclas
        assert atalhos.POR_ACAO[acao].sequencias  # ligados de verdade pela janela


def test_ctrl_o_e_ctrl_shift_o_nao_se_confundem():
    pasta, arquivos = atalhos.POR_ACAO["pasta"], atalhos.POR_ACAO["arquivos"]
    assert all("Shift" not in s for s in pasta.sequencias)
    assert all("Shift" in s for s in arquivos.sequencias)


def test_dica_com_atalho_e_grupos():
    assert atalhos.com_atalho("Processar", "processar") == "Processar (Ctrl+Enter)"
    grupos = [grupo for grupo, _itens in atalhos.por_grupo()]
    assert grupos == ["Arquivos bancários", "Geral", "Lista de arquivos", "Renomear PDF"]
    assert sum(len(itens) for _g, itens in atalhos.por_grupo()) == len(atalhos.ATALHOS)
