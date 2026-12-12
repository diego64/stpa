"""=================================================================================================
 *  SPTA | tests/test_navegacao — estrutura do menu lateral (interface/navegacao)
 *  Cobre: chaves únicas, seções na ordem, Operação com os itens pedidos no mesmo nível,
 *         atalhos Ctrl+N sem conflito e ligados de verdade, chaves antigas migradas, menu
 *         montado a partir da estrutura (sem rota órfã) e navegação na janela de verdade
 *  ============================================================================================ """
from __future__ import annotations

import pytest

from spta.interface import atalhos, icones, navegacao
from spta.interface.componentes.menu_lateral import GrupoMenu, ItemMenu, SecaoMenu, montar_itens


def test_chaves_unicas_e_icones_existem():
    chaves = navegacao.chaves()
    assert len(chaves) == len(set(chaves))
    assert all(destino.icone in icones.GLIFOS for destino in navegacao.todos())
    assert navegacao.PAGINA_INICIAL in chaves


def test_operacao_sem_submenu_e_na_ordem_pedida():
    secoes = dict(navegacao.por_secao())
    assert [s for s, _d in navegacao.por_secao()] == ["Operação", "Consultas", "Sistema"]
    operacao = [(d.chave, d.rotulo) for d in secoes["Operação"]]
    assert operacao == [("processamento", "Arquivos bancários"),
                        ("renomear_pdf", "Renomear PDF"), ("agendamento", "Agendamento"),
                        ("monitoramento", "Monitoramento")]
    assert not any(d.subitens for d in navegacao.DESTINOS)
    icones_operacao = [d.icone for d in secoes["Operação"]]
    assert len(icones_operacao) == len(set(icones_operacao))  # reconhecíveis só pelo ícone


def test_menu_montado_da_estrutura_sem_rota_orfa():
    itens = montar_itens()
    assert not any(isinstance(i, GrupoMenu) for i in itens)
    assert [i.titulo for i in itens if isinstance(i, SecaoMenu)] == list(navegacao.SECOES)
    no_menu = [i.chave for i in itens if isinstance(i, ItemMenu)]
    assert no_menu == navegacao.chaves()
    renomear = next(i for i in itens if isinstance(i, ItemMenu) and i.chave == "renomear_pdf")
    assert renomear.dica.startswith("Renomear PDF (Ctrl+2)")


def test_subitens_viram_submenu():
    filho = navegacao.Destino("filho", "Filho", "banco", "Operação")
    pai = navegacao.Destino("pai", "Pai", "banco", "Operação", subitens=(filho,))
    itens = montar_itens((pai,))
    assert isinstance(itens[1], GrupoMenu) and itens[1].itens[0].chave == "filho"
    assert [d.chave for d in navegacao.todos((pai,))] == ["filho"]


def test_atalhos_de_navegacao():
    esperados = {"processamento": "Ctrl+1", "renomear_pdf": "Ctrl+2", "agendamento": "Ctrl+3",
                 "monitoramento": "Ctrl+4"}
    assert {d.chave: d.teclas for d in navegacao.com_atalhos()} == esperados
    for chave, teclas in esperados.items():
        atalho = atalhos.POR_ACAO[f"ir_{chave}"]
        assert atalho.teclas == teclas and atalho.grupo == "Geral"
        assert atalho.sequencias == (f"<Control-Key-{teclas[-1]}>",)
    with pytest.raises(ValueError):
        navegacao.sequencias_tk("Alt+X")


@pytest.mark.parametrize(("salvo", "esperado"), [
    ("renomear_pdf", "renomear_pdf"), ("grupo_processamento", "processamento"),
    ("nao_existe", "processamento"), (None, "processamento"), (42, "processamento")])
def test_resolver_chaves_antigas_e_invalidas(salvo, esperado):
    assert navegacao.resolver(salvo) == esperado


def test_janela_registra_e_abre_cada_item(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path))
    from spta import preferencias
    from spta.interface import gui
    preferencias.definir("menu.grupos", {"grupo_processamento": False})  # estado antigo
    try:
        root, janela = gui.criar_janela()
    except tk.TclError as erro:  # sem tela (ex.: CI sem display)
        pytest.skip(f"Tk indisponível: {erro}")
    try:
        root.withdraw()
        for chave in navegacao.chaves():
            janela._menu.selecionar(chave)
            root.update_idletasks()
            assert janela._pagina_atual == chave
            assert janela._pagina_visivel == chave
            assert janela._paginas[chave].winfo_manager() == "grid"
        assert set(janela._paginas) | set(janela._fabricas) == set(navegacao.chaves())
        root.event_generate("<Control-Key-2>")
        root.update()
        assert janela._pagina_atual == "renomear_pdf"
    finally:
        janela._fechar()
