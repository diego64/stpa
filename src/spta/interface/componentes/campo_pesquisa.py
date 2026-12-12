"""=================================================================================================
 *  SPTA | componentes/campo_pesquisa — campo de texto com lupa e texto de exemplo
 *  Esc → limpa a pesquisa
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta.interface import icones, tema
from spta.interface.tema import px


class CampoPesquisa(tk.Frame):
    def __init__(self, master: tk.Misc, variavel: tk.StringVar,
                 placeholder: str = "Pesquisar arquivo...", largura: int = 240,
                 altura: int = 32) -> None:
        super().__init__(master, bg=tema.BRANCO, highlightthickness=1,
                         highlightbackground=tema.BORDA_CONTROLE, highlightcolor=tema.AZUL_FORTE,
                         width=px(largura), height=px(altura))
        self.pack_propagate(False)
        self._variavel = variavel
        if glifo := icones.glifo("pesquisa"):
            tk.Label(self, text=glifo, font=icones.fonte_icone(10), bg=tema.BRANCO,
                     fg=tema.TEXTO_SECUNDARIO).pack(side="left", padx=(px(10), 0))
        self.entrada = tk.Entry(self, textvariable=variavel, relief="flat", bd=0,
                                bg=tema.BRANCO, fg=tema.TEXTO, insertbackground=tema.TEXTO,
                                font=tema.fonte("texto"))
        self.entrada.pack(side="left", fill="both", expand=True, padx=px(8))
        self._exemplo = tk.Label(self, text=placeholder, bg=tema.BRANCO,
                                 fg=tema.TEXTO_PLACEHOLDER, font=tema.fonte("texto"))
        self._exemplo.bind("<Button-1>", lambda _e: self.entrada.focus_set())
        self.entrada.bind("<FocusIn>", lambda _e: self._atualizar_exemplo())
        self.entrada.bind("<FocusOut>", lambda _e: self._atualizar_exemplo())
        self.entrada.bind("<Escape>", lambda _e: variavel.set(""))
        variavel.trace_add("write", lambda *_: self._atualizar_exemplo())
        self.after_idle(self._atualizar_exemplo)

    def _atualizar_exemplo(self) -> None:
        if self._variavel.get():
            self._exemplo.place_forget()
        else:
            self._exemplo.place(in_=self.entrada, x=0, rely=0.5, anchor="w")

    def focar(self) -> None:
        self.entrada.focus_set()
        self.entrada.select_range(0, "end")
