"""=================================================================================================
 *  SPTA | componentes/fundo_arredondado — cantos arredondados para um tk.Frame comum
 *  FundoArredondado(frame, preenchimento, borda) → desenha, atrás dos filhos do frame, um
 *            retângulo arredondado; o canto fica com a cor de fora (cor do pai)
 *  Uso     → o frame continua sendo o pai dos widgets (grid/pack como antes); dê a ele
 *            padx/pady = recuo(raio) (~30% do raio) para os filhos não cobrirem os cantos
 *  Borda   → definir_borda(cor) troca só o contorno (ex.: foco, arrastar por cima);
 *            definir_preenchimento(cor) troca o fundo (ex.: item ativo do menu)
 *  Anel    → manter_anel=True: o Canvas fica dentro do highlight do frame, e o anel de foco
 *            do teclado continua visível (o frame não pode ter padx/pady)
 *  Obs: o Canvas é posto com place(bordermode="outside") e abaixado: cobre o frame
 *       inteiro, recuo incluído, e não entra no grid/pack dos filhos. Cliques e dicas no
 *       fundo: quem precisa liga os eventos em ``.canvas``.
 *  ============================================================================================ """
from __future__ import annotations

import math
import tkinter as tk

from spta.interface import tema
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.tema import px


class FundoArredondado:
    def __init__(self, frame: tk.Frame, preenchimento: str, borda: str | None = None,
                 raio: int | None = None, fora: str | None = None,
                 espessura: int = 1, manter_anel: bool = False) -> None:
        self._frame = frame
        self._preenchimento, self._borda = preenchimento, borda
        self._raio = px(tema.RAIO_CARTAO if raio is None else raio)
        self._espessura = espessura
        frame.configure(bg=preenchimento)
        if not manter_anel:
            frame.configure(highlightthickness=0)
        self._canvas = tk.Canvas(frame, bg=fora or _cor_do_pai(frame), highlightthickness=0,
                                 bd=0, takefocus=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1,
                           bordermode="inside" if manter_anel else "outside")
        self._canvas.tk.call("lower", self._canvas._w)
        self._canvas.bind("<Configure>", lambda _e: self._desenhar())

    @property
    def canvas(self) -> tk.Canvas:
        return self._canvas

    def definir_borda(self, cor: str | None, espessura: int | None = None) -> None:
        self._borda = cor
        if espessura is not None:
            self._espessura = espessura
        self._desenhar()

    def definir_preenchimento(self, cor: str) -> None:
        if cor != self._preenchimento:
            self._preenchimento = cor
            self._desenhar()

    def _desenhar(self) -> None:
        canvas = self._canvas
        largura, altura = canvas.winfo_width(), canvas.winfo_height()
        canvas.delete("all")
        if largura < 2 or altura < 2:
            return
        meio = self._espessura / 2
        retangulo_arredondado(canvas, meio, meio, largura - meio - 1, altura - meio - 1,
                              self._raio, fill=self._preenchimento,
                              outline=self._borda or self._preenchimento,
                              width=self._espessura)


def recuo(raio: int | None = None) -> int:
    """Recuo interno mínimo (px) para um filho encostado na borda não cobrir o canto."""
    return max(1, math.ceil(px(tema.RAIO_CARTAO if raio is None else raio) * 0.3))


def _cor_do_pai(frame: tk.Misc) -> str:
    try:
        return frame.master.cget("bg")
    except (tk.TclError, AttributeError):
        return tema.FUNDO
