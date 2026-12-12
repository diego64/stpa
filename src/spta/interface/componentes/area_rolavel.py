"""=================================================================================================
 *  SPTA | componentes/area_rolavel — área com rolagem vertical
 *  altura_minima    → o conteúdo preenche a altura e só rola em janelas mais baixas
 *  consome_rolagem  → widgets com esse atributo (ex.: tabela) tratam a roda do mouse
 *  Obs: a barra de rolagem só aparece quando é necessária.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from spta.interface import tema


def _consome_rolagem(widget: tk.Misc | None) -> bool:
    while widget is not None:
        if getattr(widget, "consome_rolagem", False):
            return True
        widget = widget.master
    return False


class AreaRolavel(tk.Frame):
    """Coloque os widgets em ``area.conteudo``; a largura acompanha a janela."""

    def __init__(self, master: tk.Misc, fundo: str | None = None,
                 altura_minima: int | None = None) -> None:
        fundo = fundo or tema.FUNDO
        super().__init__(master, bg=fundo)
        self._altura_minima = altura_minima
        self._canvas = tk.Canvas(self, bg=fundo, highlightthickness=0, bd=0)
        self._rolagem = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._mostrar_rolagem_se_preciso)
        self._canvas.pack(side="left", fill="both", expand=True)

        self.conteudo = tk.Frame(self._canvas, bg=fundo)
        self._janela = self._canvas.create_window(0, 0, window=self.conteudo, anchor="nw")
        self.conteudo.bind("<Configure>", lambda _e: self._canvas.configure(
            scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", self._ajustar)
        self.bind_all("<MouseWheel>", self._rolar, add="+")

    def _ajustar(self, evento: tk.Event) -> None:
        opcoes = {"width": evento.width}
        if self._altura_minima is not None:
            opcoes["height"] = max(evento.height, self._altura_minima)
        self._canvas.itemconfigure(self._janela, **opcoes)

    def _mostrar_rolagem_se_preciso(self, inicio: str, fim: str) -> None:
        self._rolagem.set(inicio, fim)
        precisa = float(inicio) > 0 or float(fim) < 1
        if precisa and not self._rolagem.winfo_ismapped():
            self._rolagem.pack(side="right", fill="y", before=self._canvas)
        elif not precisa and self._rolagem.winfo_ismapped():
            self._rolagem.pack_forget()

    def _rolar(self, evento: tk.Event) -> None:
        if not self.winfo_ismapped():
            return
        widget = self.winfo_containing(evento.x_root, evento.y_root)
        if _consome_rolagem(widget):
            return
        while widget is not None and widget is not self:
            widget = widget.master
        if widget is self:
            self._canvas.yview_scroll(int(-evento.delta / 120), "units")
