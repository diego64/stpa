"""=================================================================================================
 *  SPTA | componentes/painel_filtros — painel suspenso de filtros por Layout e Status
 *  Obs: as opções vêm dos dados carregados; nada é inventado.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.caixa_selecao import CaixaSelecao
from spta.interface.tema import px


class Filtros:
    """Guarda os valores desmarcados; o que não estiver desmarcado aparece.
    ``layouts_somente`` (chips de layout do banco): se tiver algum, só esses layouts aparecem."""

    def __init__(self) -> None:
        self.layouts_ocultos: set[str] = set()
        self.status_ocultos: set[str] = set()
        self.layouts_somente: set[str] = set()

    @property
    def quantidade_ativa(self) -> int:
        return len(self.layouts_ocultos) + len(self.status_ocultos) + len(self.layouts_somente)

    @staticmethod
    def _visiveis(disponiveis: list[str], ocultos: set[str]) -> set[str] | None:
        return None if not ocultos else set(disponiveis) - ocultos

    def layouts_visiveis(self, disponiveis: list[str]) -> set[str] | None:
        visiveis = self._visiveis(disponiveis, self.layouts_ocultos)
        if self.layouts_somente:
            return (set(disponiveis) if visiveis is None else visiveis) & self.layouts_somente
        return visiveis

    def status_visiveis(self, disponiveis: list[str]) -> set[str] | None:
        return self._visiveis(disponiveis, self.status_ocultos)

    def limpar(self) -> None:
        self.layouts_ocultos.clear()
        self.status_ocultos.clear()
        self.layouts_somente.clear()


class PainelFiltros(tk.Toplevel):
    def __init__(self, master: tk.Misc, ancora: tk.Widget, filtros: Filtros,
                 layouts: list[str], status: list[str], ao_mudar: Callable[[], None]) -> None:
        super().__init__(master, bg=tema.BORDA_FORTE)
        # Sem "transient": no Windows (Tk 9) ele torna invisível uma janela sem moldura.
        self.wm_overrideredirect(True)
        self.attributes("-topmost", True)
        self._filtros, self._ao_mudar = filtros, ao_mudar
        corpo = tk.Frame(self, bg=tema.BRANCO, padx=px(18), pady=px(14))
        corpo.pack(fill="both", expand=True, padx=1, pady=1)

        if not layouts and not status:
            tk.Label(corpo, text="Analise uma pasta ou arquivos para\nfiltrar pelos dados "
                                 "carregados.", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                     justify="left", font=tema.fonte("texto")).pack(anchor="w")
        self._secao(corpo, "Layout", layouts, filtros.layouts_ocultos)
        self._secao(corpo, "Status", status, filtros.status_ocultos)

        rodape = tk.Frame(corpo, bg=tema.BRANCO)
        rodape.pack(fill="x", pady=(px(12), 0))
        Botao(rodape, "Limpar filtros", self._limpar, variante="texto",
              fundo_externo=tema.BRANCO, altura=32).pack(side="left")
        Botao(rodape, "Fechar", self.destroy, fundo_externo=tema.BRANCO,
              altura=32).pack(side="right", padx=(px(8), 0))

        self.update_idletasks()
        x = ancora.winfo_rootx() + ancora.winfo_width() - self.winfo_reqwidth()
        self.geometry(f"+{max(0, x)}+{ancora.winfo_rooty() + ancora.winfo_height() + px(6)}")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()

    def _secao(self, pai: tk.Misc, titulo: str, valores: list[str], ocultos: set[str]) -> None:
        if not valores:
            return
        tk.Label(pai, text=titulo.upper(), bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("badge"), anchor="w").pack(fill="x", pady=(px(6), px(4)))
        for valor in valores:
            variavel = tk.BooleanVar(value=valor not in ocultos)
            CaixaSelecao(pai, valor, variavel,
                         comando=lambda v=valor, var=variavel: self._alternar(ocultos, v, var)
                         ).pack(anchor="w", pady=px(3))

    def _alternar(self, ocultos: set[str], valor: str, variavel: tk.BooleanVar) -> None:
        if variavel.get():
            ocultos.discard(valor)
        else:
            ocultos.add(valor)
        self._ao_mudar()

    def _limpar(self) -> None:
        self._filtros.limpar()
        self._ao_mudar()
        self.destroy()

    def contem(self, widget: tk.Misc | None) -> bool:
        while widget is not None:
            if widget is self:
                return True
            widget = widget.master
        return False
