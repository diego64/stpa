"""=================================================================================================
 *  SPTA | componentes/caixa_selecao — checkbox com rótulo ligado a uma BooleanVar
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.componentes.desenho import DESMARCADO, MARCADO, desenhar_checkbox
from spta.interface.componentes.foco import focavel
from spta.interface.tema import px


class CaixaSelecao(tk.Frame):
    def __init__(self, master: tk.Misc, texto: str, variavel: tk.BooleanVar,
                 comando: Callable[[], None] | None = None, fundo: str | None = None) -> None:
        fundo = fundo or tema.BRANCO
        super().__init__(master, bg=fundo, cursor="hand2")
        self._variavel, self._comando = variavel, comando
        self._caixa = tk.Canvas(self, width=px(18), height=px(18), bg=fundo,
                                highlightthickness=0, bd=0)
        self._caixa.pack(side="left")
        self._rotulo = tk.Label(self, text=texto, bg=fundo, fg=tema.TEXTO,
                                font=tema.fonte("texto"))
        self._rotulo.pack(side="left", padx=(px(8), 0))
        for widget in (self, self._caixa, self._rotulo):
            widget.bind("<Button-1>", self._alternar)
        focavel(self, self._alternar, fundo=fundo)  # Tab + Espaço/Enter, anel oliva no foco
        self._variavel.trace_add("write", lambda *_: self._desenhar())
        self._desenhar()

    def _alternar(self, _evento=None) -> None:
        self._variavel.set(not self._variavel.get())
        if self._comando:
            self._comando()

    def _desenhar(self) -> None:
        self._caixa.delete("all")
        desenhar_checkbox(self._caixa, 1, 1, MARCADO if self._variavel.get() else DESMARCADO)
