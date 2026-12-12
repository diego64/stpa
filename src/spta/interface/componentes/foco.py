"""=================================================================================================
 *  SPTA | componentes/foco — foco do teclado visível em widgets simples (Label, Frame)
 *  focavel → entra na ordem do Tab, desenha um anel (AZUL por padrão) quando tem o foco e
 *            ativa com Enter/Espaço. Fora do foco o anel tem a cor do fundo (some).
 *  Obs: no Windows o tk.Label não mostra foco sozinho; botões e chips desenham o próprio anel.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.tema import px

ESPESSURA_ANEL = 2


def focavel(widget: tk.Misc, ao_ativar: Callable[[], object] | None = None,
            fundo: str | None = None, cor: str | None = None) -> None:
    widget.configure(takefocus=1, highlightthickness=px(ESPESSURA_ANEL),
                     highlightbackground=fundo or widget.cget("bg"),
                     highlightcolor=cor or tema.AZUL_FORTE)
    if ao_ativar is not None:
        for tecla in ("<Return>", "<space>"):
            widget.bind(tecla, lambda _e: (ao_ativar(), "break")[1])
