"""=================================================================================================
 *  SPTA | componentes/autocompletar — lista de sugestões embaixo de um campo de texto
 *  Uso     → Autocompletar(entrada, sugerir): a cada tecla, sugerir(texto) devolve até 8
 *            opções; a lista aparece logo abaixo do campo
 *  Teclado → ↓/↑ escolhem, Enter aceita, Esc fecha; Tab sai do campo e fecha a lista.
 *            Alt+↓ abre a lista mesmo com o campo vazio
 *  Mouse   → clique numa opção aceita
 *  Ordem   → crie o Autocompletar ANTES de outros binds de Enter no campo (com add="+"):
 *            quando a lista está aberta, o Enter é dele
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.tema import px

MAXIMO_VISIVEIS = 8
TECLAS_NAVEGACAO = {"Up", "Down", "Return", "KP_Enter", "Escape", "Tab", "Shift_L",
                    "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Left", "Right",
                    "Home", "End", "ISO_Left_Tab"}


class Autocompletar:
    def __init__(self, entrada: tk.Misc, sugerir: Callable[[str], list[str]],
                 ao_escolher: Callable[[str], None] | None = None) -> None:
        self._entrada, self._sugerir, self._ao_escolher = entrada, sugerir, ao_escolher
        self._janela: tk.Toplevel | None = None
        self._lista: tk.Listbox | None = None
        entrada.bind("<KeyRelease>", self._ao_soltar_tecla, add="+")
        entrada.bind("<Down>", lambda _e: self._mover(1))
        entrada.bind("<Up>", lambda _e: self._mover(-1))
        entrada.bind("<Alt-Down>", lambda _e: self._abrir(forcar=True))
        entrada.bind("<Return>", self._ao_enter)
        entrada.bind("<KP_Enter>", self._ao_enter)
        entrada.bind("<Escape>", self._ao_esc)
        entrada.bind("<Tab>", lambda _e: self.fechar(), add="+")
        entrada.bind("<FocusOut>", lambda _e: entrada.after(150, self._fechar_sem_foco),
                     add="+")
        entrada.bind("<Destroy>", lambda _e: self.fechar(), add="+")

    @property
    def aberta(self) -> bool:
        return self._janela is not None

    def fechar(self) -> None:
        if self._janela is not None:
            with contextlib.suppress(tk.TclError):
                self._janela.destroy()
        self._janela = self._lista = None

    # --- interno ----------------------------------------------------------- #
    def _ao_soltar_tecla(self, evento: tk.Event) -> None:
        if evento.keysym in TECLAS_NAVEGACAO:
            return
        self._abrir()

    def _abrir(self, forcar: bool = False) -> str:
        texto = self._entrada.get()
        opcoes = self._sugerir(texto) if (texto.strip() or forcar) else []
        if not opcoes or str(self._entrada.cget("state")) == "disabled":
            self.fechar()
            return "break"
        if self._janela is None:
            self._criar()
        lista = self._lista
        lista.delete(0, "end")
        for opcao in opcoes:
            lista.insert("end", opcao)
        lista.configure(height=min(MAXIMO_VISIVEIS, len(opcoes)))
        self._posicionar()
        return "break"

    def _criar(self) -> None:
        janela = tk.Toplevel(self._entrada)
        janela.wm_overrideredirect(True)
        janela.attributes("-topmost", True)
        janela.configure(bg=tema.BORDA_CONTROLE)
        lista = tk.Listbox(janela, activestyle="none", exportselection=False, relief="flat",
                           bd=0, highlightthickness=0, bg=tema.BRANCO, fg=tema.TEXTO,
                           font=tema.fonte("texto"), selectbackground=tema.AZUL,
                           selectforeground=tema.SOBRE_DESTAQUE, takefocus=0)
        lista.pack(fill="both", expand=True, padx=1, pady=1)
        lista.bind("<ButtonRelease-1>", lambda _e: self._aceitar())
        lista.bind("<Motion>", lambda e: self._destacar(lista.nearest(e.y)))
        self._janela, self._lista = janela, lista

    def _posicionar(self) -> None:
        entrada, janela = self._entrada, self._janela
        entrada.update_idletasks()
        x, y = entrada.winfo_rootx(), entrada.winfo_rooty() + entrada.winfo_height()
        janela.geometry(f"{max(entrada.winfo_width(), px(160))}x"
                        f"{self._lista.winfo_reqheight() + 2}+{x}+{y}")
        janela.deiconify()
        janela.lift()

    def _destacar(self, indice: int) -> None:
        if self._lista is None or indice < 0:
            return
        self._lista.selection_clear(0, "end")
        self._lista.selection_set(indice)
        self._lista.see(indice)

    def _mover(self, passo: int) -> str | None:
        if self._lista is None:
            return None  # sem lista aberta, ↑/↓ seguem para quem mais quiser
        atual = self._lista.curselection()
        indice = (atual[0] + passo) if atual else (0 if passo > 0 else self._lista.size() - 1)
        self._destacar(max(0, min(self._lista.size() - 1, indice)))
        return "break"

    def _ao_enter(self, _evento: tk.Event) -> str | None:
        if self._lista is not None and self._lista.curselection():
            self._aceitar()
            return "break"
        self.fechar()
        return None

    def _ao_esc(self, _evento: tk.Event) -> str | None:
        if self._janela is not None:
            self.fechar()
            return "break"
        return None

    def _aceitar(self) -> None:
        if self._lista is None or not self._lista.curselection():
            return
        valor = self._lista.get(self._lista.curselection()[0])
        self.fechar()
        self._entrada.delete(0, "end")
        self._entrada.insert(0, valor)
        self._entrada.icursor("end")
        self._entrada.focus_set()
        if self._ao_escolher is not None:
            self._ao_escolher(valor)

    def _fechar_sem_foco(self) -> None:
        try:
            foco = self._entrada.focus_get()
        except (KeyError, tk.TclError):
            foco = None
        if foco is not self._entrada:
            self.fechar()
