"""=================================================================================================
 *  SPTA | componentes/dica — dica flutuante (tooltip) com o texto completo
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.tema import px

ATRASO_MS = 450


class Dica:
    def __init__(self, master: tk.Misc) -> None:
        self._master = master
        self._janela: tk.Toplevel | None = None
        self._agendamento: str | None = None

    def agendar(self, x_tela: int, y_tela: int, texto: str) -> None:
        self.esconder()
        if texto:
            self._agendamento = self._master.after(ATRASO_MS, self.mostrar, x_tela, y_tela, texto)

    def mostrar(self, x_tela: int, y_tela: int, texto: str) -> None:
        self.esconder()
        janela = tk.Toplevel(self._master)
        janela.wm_overrideredirect(True)
        janela.attributes("-topmost", True)
        tk.Label(janela, text=texto, justify="left", bg=tema.FUNDO_DICA, fg=tema.SOBRE_COR,
                 font=tema.fonte("pequeno"), wraplength=px(520), padx=px(10),
                 pady=px(7)).pack()
        janela.update_idletasks()
        # mantém a dica dentro da tela
        largura, altura = janela.winfo_reqwidth(), janela.winfo_reqheight()
        x = min(x_tela + px(14), janela.winfo_screenwidth() - largura - px(8))
        y = y_tela + px(18)
        if y + altura > janela.winfo_screenheight() - px(8):
            y = y_tela - altura - px(8)
        janela.geometry(f"+{max(0, x)}+{max(0, y)}")
        self._janela = janela

    def esconder(self) -> None:
        if self._agendamento:
            self._master.after_cancel(self._agendamento)
            self._agendamento = None
        if self._janela is not None:
            self._janela.destroy()
            self._janela = None


def associar_dica(widget: tk.Misc, texto: str | Callable[[], str]) -> Dica:
    """Mostra a dica ao parar o mouse sobre o widget. ``texto`` pode ser uma função."""
    dica = Dica(widget)

    def ao_entrar(evento: tk.Event) -> None:
        conteudo = texto() if callable(texto) else texto
        dica.agendar(evento.x_root, evento.y_root, conteudo)

    widget.bind("<Enter>", ao_entrar, add="+")
    widget.bind("<Leave>", lambda _e: dica.esconder(), add="+")
    widget.bind("<ButtonPress>", lambda _e: dica.esconder(), add="+")
    return dica
