"""=================================================================================================
 *  SPTA | componentes/aviso_flutuante — notificação "toast" que não bloqueia e some sozinha
 *  Tipos    → sucesso | aviso | erro | info (ícone e faixa coloridos + texto: não depende só
 *             da cor)
 *  Posição  → canto inferior direito da janela principal; vários avisos se empilham
 *  Fechar   → some após alguns segundos; clique fecha na hora; mouse em cima pausa o tempo
 *  Visual   → cartão branco de cantos arredondados (no Windows, os cantos ficam transparentes
 *             por -transparentcolor); faixa verde-limão no sucesso, ícone oliva legível
 *  Obs: janela "transient" da principal (não fica por cima de outros programas) e sem foco.
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import tkinter as tk

from spta.interface import icones, tema
from spta.interface.componentes.fundo_arredondado import FundoArredondado, recuo
from spta.interface.tema import px

DURACAO_MS = {"sucesso": 4000, "info": 4000, "aviso": 7000, "erro": 9000}
DURACAO_APOS_PAUSA_MS = 2500
LARGURA, MARGEM_JANELA, ESPACO_ENTRE = 380, 16, 8
ROTULO_TIPO = {"sucesso": "Sucesso", "info": "Informação", "aviso": "Atenção", "erro": "Erro"}
ICONE_TIPO = {"sucesso": "sucesso", "info": "info", "aviso": "aviso", "erro": "erro"}


COR_TRANSPARENTE = "#FF00FE"  # some da tela (Windows): só os cantos usam esta cor


def _cor(tipo: str) -> str:
    """Cor do ícone (texto legível sobre o branco)."""
    return {"sucesso": tema.VERDE, "aviso": tema.LARANJA, "erro": tema.VERMELHO,
            "info": tema.AZUL_TEXTO}[tipo]


def _cor_faixa(tipo: str) -> str:
    """Faixa lateral: o sucesso usa o verde-limão da identidade."""
    return tema.AZUL if tipo == "sucesso" else _cor(tipo)


class AvisoFlutuante(tk.Toplevel):
    _ativos: dict[str, list[AvisoFlutuante]] = {}  # por janela principal

    def __init__(self, master: tk.Misc, texto: str, tipo: str = "info",
                 titulo: str | None = None, duracao_ms: int | None = None) -> None:
        principal = master.winfo_toplevel()
        super().__init__(principal, bg=tema.BRANCO)
        self._principal = principal
        self.withdraw()
        self.transient(principal)
        self.overrideredirect(True)
        fora = tema.BRANCO
        with contextlib.suppress(tk.TclError):  # só o Windows tem -transparentcolor
            self.wm_attributes("-transparentcolor", COR_TRANSPARENTE)
            fora = COR_TRANSPARENTE
        self.configure(bg=fora)
        cor = _cor(tipo)
        corpo = tk.Frame(self, padx=recuo(), pady=recuo())
        corpo.pack(fill="both", expand=True)
        FundoArredondado(corpo, tema.BRANCO, tema.BORDA_FORTE, fora=fora)
        tk.Frame(corpo, width=px(4), bg=_cor_faixa(tipo)).pack(side="left", fill="y",
                                                               padx=(px(2), 0))
        interno = tk.Frame(corpo, bg=tema.BRANCO)
        interno.pack(side="left", fill="both", expand=True, padx=px(tema.ESPACO_MD),
                     pady=px(tema.ESPACO_SM + 2))
        topo = tk.Frame(interno, bg=tema.BRANCO)
        topo.pack(fill="x")
        if icones.disponivel():
            tk.Label(topo, text=icones.glifo(ICONE_TIPO[tipo]), font=icones.fonte_icone(11),
                     bg=tema.BRANCO, fg=cor).pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        tk.Label(topo, text=titulo or ROTULO_TIPO[tipo], font=tema.fonte("texto_negrito"),
                 bg=tema.BRANCO, fg=tema.TEXTO).pack(side="left")
        fechar = tk.Label(topo, text="✕", font=tema.fonte("texto"), bg=tema.BRANCO,
                          fg=tema.TEXTO_SECUNDARIO, cursor="hand2")
        fechar.pack(side="right")
        tk.Label(interno, text=texto, font=tema.fonte("texto"), bg=tema.BRANCO, fg=tema.TEXTO,
                 justify="left", anchor="w", wraplength=px(LARGURA - 48)).pack(
            fill="x", pady=(px(tema.ESPACO_XS), 0))

        self._restante = duracao_ms or DURACAO_MS[tipo]
        self._agendamento: str | None = None
        for widget in (self, corpo, interno, topo, *interno.winfo_children(),
                       *topo.winfo_children()):
            widget.bind("<Button-1>", lambda _e: self.fechar(), add="+")
        self.bind("<Enter>", lambda _e: self._pausar())
        self.bind("<Leave>", lambda _e: self._contar())

        self._lista().append(self)
        self._reposicionar_todos()
        self.deiconify()
        self._contar()

    def _lista(self) -> list[AvisoFlutuante]:
        return AvisoFlutuante._ativos.setdefault(str(self._principal), [])

    def _contar(self) -> None:
        self._pausar()
        self._agendamento = self.after(self._restante, self.fechar)
        self._restante = DURACAO_APOS_PAUSA_MS  # depois de uma pausa, some mais rápido

    def _pausar(self) -> None:
        if self._agendamento:
            self.after_cancel(self._agendamento)
            self._agendamento = None

    def fechar(self) -> None:
        self._pausar()
        lista = self._lista()
        if self in lista:
            lista.remove(self)
        if self.winfo_exists():
            self.destroy()
        self._reposicionar_todos()

    def _reposicionar_todos(self) -> None:
        principal = self._principal
        try:
            principal.update_idletasks()
            direita = principal.winfo_rootx() + principal.winfo_width() - px(MARGEM_JANELA)
            base = principal.winfo_rooty() + principal.winfo_height() - px(MARGEM_JANELA + 28)
        except tk.TclError:
            return
        for aviso in reversed(self._lista()):  # o mais recente fica embaixo
            if not aviso.winfo_exists():
                continue
            aviso.update_idletasks()
            largura, altura = px(LARGURA), aviso.winfo_reqheight()
            base -= altura
            aviso.geometry(f"{largura}x{altura}+{direita - largura}+{base}")
            base -= px(ESPACO_ENTRE)


def mostrar_aviso(master: tk.Misc, texto: str, tipo: str = "info", titulo: str | None = None,
                  duracao_ms: int | None = None) -> AvisoFlutuante | None:
    try:
        return AvisoFlutuante(master, texto, tipo, titulo, duracao_ms)
    except tk.TclError:  # janela fechando: o aviso não é essencial
        return None
