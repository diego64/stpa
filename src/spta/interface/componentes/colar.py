"""=================================================================================================
 *  SPTA | componentes/colar — colar com limpeza em campos de digitação restrita
 *  Problema → com validação por tecla, colar um texto com um caractere inválido era recusado
 *             inteiro, sem explicação
 *  Solução  → colar_limpo: o texto colado passa por ``limpar`` (ex.: renomeacao.limpar_texto),
 *             entra só o que vale e ``avisar`` recebe a explicação do que foi removido
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable


def colar_limpo(entrada: tk.Misc, limpar: Callable[[str], tuple[str, str]],
                avisar: Callable[[str], None] | None = None) -> None:
    def colar(_evento: tk.Event) -> str:
        try:
            texto = entrada.clipboard_get()
        except tk.TclError:
            return "break"
        limpo, motivo = limpar(texto)
        try:
            if entrada.selection_present():
                entrada.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        entrada.insert("insert", limpo)
        if motivo and avisar is not None:
            avisar(f"Texto colado ajustado: {motivo}.")
        return "break"

    entrada.bind("<<Paste>>", colar)
