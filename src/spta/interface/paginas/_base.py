"""=================================================================================================
 *  SPTA | paginas/_base — blocos de layout comuns às páginas
 *  CabecalhoPagina → faixa grafite de cantos arredondados: título e subtítulo à esquerda,
 *                    ações à direita (os filhos usam cabecalho.fundo como cor de fundo)
 *  titulo_secao | estado_vazio | paragrafo (quebra conforme a largura)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import icones, tema
from spta.interface.componentes.fundo_arredondado import FundoArredondado
from spta.interface.tema import px

MARGEM_PAGINA = 22

# Ação comum a todas as páginas (botão de tema), criada no canto direito de cada cabeçalho.
# Definida pela janela principal; None = nenhuma.
_acao_global: dict[str, Callable[[tk.Misc], tk.Widget] | None] = {"fabrica": None}


def definir_acao_global(fabrica: Callable[[tk.Misc], tk.Widget] | None) -> None:
    _acao_global["fabrica"] = fabrica


class CabecalhoPagina(tk.Frame):
    """Título e subtítulo à esquerda; botões em ``cabecalho.acoes`` (à direita).

    Em janelas estreitas o texto quebra de linha e os botões mantêm o tamanho.
    """

    def __init__(self, pai: tk.Misc, titulo: str, subtitulo: str, ajuda: str = "") -> None:
        """``ajuda``: texto longo mostrado na dica do ícone "?" ao lado do subtítulo."""
        self.fundo = fundo = tema.AZUL_MARINHO
        super().__init__(pai, bg=fundo, padx=px(tema.ESPACO_BLOCO), pady=px(tema.ESPACO_MD))
        FundoArredondado(self, fundo, tema.AZUL_MARINHO_ATIVO)  # contorno: destaca no escuro
        self.columnconfigure(0, weight=1)
        textos = tk.Frame(self, bg=fundo)
        textos.grid(row=0, column=0, rowspan=2, sticky="new")  # linha 1: extra à direita
        for texto, fonte, cor, espaco in ((titulo, "titulo", tema.SOBRE_COR, 0),
                                          (subtitulo, "subtitulo", tema.TEXTO_MENU, 2)):
            linha = tk.Frame(textos, bg=fundo)
            linha.pack(fill="x", pady=(px(espaco), 0))
            rotulo = tk.Label(linha, text=texto, bg=fundo, fg=cor,
                              font=tema.fonte(fonte), anchor="w", justify="left")
            rotulo.pack(side="left", fill="x")
            rotulo.bind("<Configure>",
                        lambda e, r=rotulo: r.configure(wraplength=max(px(120), e.width)))
            if ajuda and fonte == "subtitulo":
                self.icone_ajuda = _icone_ajuda(linha, ajuda, fundo)
        self.acoes = tk.Frame(self, bg=fundo)
        self.acoes.grid(row=0, column=1, sticky="ne", padx=(px(16), 0))
        if fabrica := _acao_global["fabrica"]:  # sempre a mais à direita
            fabrica(self.acoes).pack(side="right", padx=(px(8), 0))


def _icone_ajuda(pai: tk.Misc, texto: str, fundo: str) -> tk.Label:
    """Ícone "?" com a explicação na dica (mouse ou foco do teclado)."""
    from spta.interface.componentes.dica import associar_dica
    from spta.interface.componentes.foco import focavel

    glifo = icones.glifo("ajuda") if icones.disponivel() else "?"
    icone = tk.Label(pai, text=glifo, bg=fundo, fg=tema.AZUL, cursor="question_arrow",
                     font=icones.fonte_icone(10) if icones.disponivel() else tema.fonte("texto"))
    icone.pack(side="left", padx=(px(tema.ESPACO_SM), 0))
    focavel(icone, fundo=fundo)
    associar_dica(icone, texto)
    return icone


def cabecalho_pagina(pai: tk.Misc, titulo: str, subtitulo: str,
                     ajuda: str = "") -> CabecalhoPagina:
    return CabecalhoPagina(pai, titulo, subtitulo, ajuda)


def titulo_secao(pai: tk.Misc, texto: str, icone: str | None = None,
                 fundo: str | None = None) -> tk.Frame:
    fundo = fundo or tema.BRANCO
    linha = tk.Frame(pai, bg=fundo)
    if icone and icones.disponivel():
        tk.Label(linha, text=icones.glifo(icone), font=icones.fonte_icone(11), bg=fundo,
                 fg=tema.AZUL_TEXTO).pack(side="left", padx=(0, px(8)))
    tk.Label(linha, text=texto, font=tema.fonte("secao"), bg=fundo, fg=tema.TEXTO).pack(
        side="left")
    return linha


def estado_vazio(pai: tk.Misc, icone: str, titulo: str, texto: str,
                 fundo: str | None = None) -> tk.Frame:
    fundo = fundo or tema.BRANCO
    bloco = tk.Frame(pai, bg=fundo)
    if icones.disponivel():
        tk.Label(bloco, text=icones.glifo(icone), font=icones.fonte_icone(28), bg=fundo,
                 fg=tema.BORDA_FORTE).pack(pady=(0, px(10)))
    tk.Label(bloco, text=titulo, font=tema.fonte("secao"), bg=fundo, fg=tema.TEXTO).pack()
    tk.Label(bloco, text=texto, font=tema.fonte("texto"), bg=fundo, fg=tema.TEXTO_SECUNDARIO,
             justify="center", wraplength=px(520)).pack(pady=(px(6), 0))
    return bloco


def paragrafo(pai: tk.Misc, texto: str, fundo: str | None = None, cor: str | None = None,
              fonte: str = "texto", largura: int = 760) -> tk.Label:
    """Rótulo de várias linhas que quebra o texto conforme a largura disponível."""
    fundo, cor = fundo or tema.BRANCO, cor or tema.TEXTO
    rotulo = tk.Label(pai, text=texto, bg=fundo, fg=cor, font=tema.fonte(fonte),
                      justify="left", anchor="w", wraplength=px(largura))
    rotulo.bind("<Configure>", lambda e: rotulo.configure(wraplength=max(px(200), e.width)))
    return rotulo
