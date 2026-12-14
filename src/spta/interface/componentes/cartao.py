"""=================================================================================================
 *  SPTA | componentes/cartao — cartão branco com borda clara e cantos arredondados
 *  conteudo → frame interno onde os outros widgets são colocados
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta.interface import tema
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.tema import px


class Cartao(tk.Canvas):
    """Use ``cartao.conteudo`` como pai dos widgets internos.

    ``expandir_altura=True``: o cartão ocupa a altura que o layout der (ex.: tabela).
    ``expandir_altura=False``: a altura acompanha o conteúdo.
    """

    def __init__(self, master: tk.Misc, espacamento: int = 14, raio: int | None = None,
                 expandir_altura: bool = False, fundo_externo: str | None = None) -> None:
        super().__init__(master, bg=fundo_externo or tema.FUNDO, highlightthickness=0, bd=0)
        self._espacamento = px(espacamento)
        self._raio = px(tema.RAIO_CARTAO if raio is None else raio)
        self._expandir_altura = expandir_altura
        self.conteudo = tk.Frame(self, bg=tema.BRANCO)
        self._janela = self.create_window(self._espacamento, self._espacamento,
                                          window=self.conteudo, anchor="nw")
        self.bind("<Configure>", self._redesenhar)
        if not expandir_altura:
            self.conteudo.bind("<Configure>", self._acompanhar_conteudo)

    def _acompanhar_conteudo(self, _evento=None) -> None:
        altura = self.conteudo.winfo_reqheight() + 2 * self._espacamento
        if self.winfo_reqheight() != altura:
            self.configure(height=altura)

    def _redesenhar(self, evento: tk.Event) -> None:
        largura, altura = evento.width, evento.height
        self.delete("fundo")
        retangulo_arredondado(self, 1, 1, largura - 2, altura - 2, self._raio,
                              fill=tema.BRANCO, outline=tema.BORDA, width=1, tags="fundo")
        self.tag_lower("fundo")
        opcoes = {"width": max(1, largura - 2 * self._espacamento)}
        if self._expandir_altura:
            opcoes["height"] = max(1, altura - 2 * self._espacamento)
        self.itemconfigure(self._janela, **opcoes)
