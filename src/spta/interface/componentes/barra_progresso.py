"""=================================================================================================
 *  SPTA | componentes/barra_progresso — barra de progresso desenhada em Canvas (segue o tema)
 *  definir(fracao)  → determinada: preenche de 0 a 1
 *  indeterminada()  → faixa que corre de um lado ao outro (tarefa sem total conhecido)
 *  parar()          → interrompe a animação
 *  Visual           → trilho grafite e preenchimento verde-limão (o limão quase some sobre
 *                     o claro: o trilho escuro garante o contraste)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta.interface import tema
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.tema import px

ALTURA_BARRA = 8
INTERVALO_ANIMACAO_MS = 40
FRACAO_FAIXA = 0.3


class BarraProgresso(tk.Canvas):
    def __init__(self, master: tk.Misc, largura: int = 220, fundo: str | None = None) -> None:
        super().__init__(master, width=px(largura), height=px(ALTURA_BARRA),
                         bg=fundo or tema.BRANCO, highlightthickness=0, bd=0)
        self._fracao = 0.0
        self._posicao: float | None = None  # None = determinada
        self._animacao: str | None = None
        self.bind("<Configure>", lambda _e: self._desenhar())
        self.bind("<Destroy>", lambda _e: self.parar(), add="+")

    @property
    def fracao(self) -> float:
        return self._fracao

    def definir(self, fracao: float) -> None:
        self.parar()
        self._fracao = max(0.0, min(1.0, fracao))
        self._desenhar()

    def indeterminada(self) -> None:
        if self._animacao is None:
            self._posicao = -FRACAO_FAIXA
            self._animar()

    def parar(self) -> None:
        if self._animacao is not None:
            self.after_cancel(self._animacao)
            self._animacao = None
        self._posicao = None

    def _animar(self) -> None:
        self._posicao = (self._posicao or 0) + 0.025
        if self._posicao > 1:
            self._posicao = -FRACAO_FAIXA
        self._desenhar()
        self._animacao = self.after(INTERVALO_ANIMACAO_MS, self._animar)

    def _desenhar(self) -> None:
        self.delete("all")
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura <= 1:
            largura, altura = int(self.cget("width")), int(self.cget("height"))
        raio = altura / 2
        trilho = tema.AZUL_MARINHO_HOVER
        if self.cget("bg") in (tema.AZUL_MARINHO, tema.AZUL_MARINHO_HOVER):
            trilho = tema.AZUL_MARINHO_ATIVO  # sobre o grafite, um tom acima para aparecer
        retangulo_arredondado(self, 0, 0, largura, altura, raio, fill=trilho, outline=trilho)
        if self._posicao is not None:
            inicio = max(0.0, self._posicao) * largura
            fim = min(1.0, self._posicao + FRACAO_FAIXA) * largura
        else:
            inicio, fim = 0.0, self._fracao * largura
        if fim - inicio >= altura:  # abaixo disso o arredondado não cabe
            retangulo_arredondado(self, inicio, 0, fim, altura, raio, fill=tema.AZUL,
                                  outline=tema.AZUL)
        elif fim > inicio:
            self.create_rectangle(inicio, 0, fim, altura, fill=tema.AZUL, width=0)
