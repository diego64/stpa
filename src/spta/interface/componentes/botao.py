"""=================================================================================================
 *  SPTA | componentes/botao — botão com cantos arredondados
 *  Variantes → primario (verde-limão, texto grafite: a ação principal da tela, uma por área)
 *              secundario (contorno: ações comuns)
 *              perigo (contorno e texto vermelhos: excluir, remover, desfazer)
 *              texto (sem contorno, texto oliva: ações leves, ex.: Limpar filtros)
 *  Estados   → hover (primário: verde-limão claro; secundário: fundo limão suave e contorno
 *              oliva), desabilitado (sempre neutro: cinza claro e texto apagado, para não
 *              parecer clicável no tema escuro), foco do teclado (anel oliva); ícone opcional
 *  Fundo     → sem fundo_externo, os cantos usam a cor do pai (ex.: cabeçalho grafite)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import icones, tema
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.tema import px

ALTURA_BOTAO, RAIO_BOTAO, MARGEM_BOTAO = 32, 8, 14

VARIANTES = ("primario", "secundario", "perigo", "texto")
ESPESSURA_FOCO = 2


def cores_da_variante(variante: str) -> tuple[str, str, str, str, str, str]:
    """(fundo, fundo_hover, borda, texto, fundo_desabilitado, texto_desabilitado),
    lidos do tema atual. Desabilitado é neutro em todas as variantes."""
    if variante == "primario":
        return (tema.AZUL, tema.AZUL_HOVER, tema.AZUL, tema.SOBRE_DESTAQUE,
                tema.CINZA_CLARO, tema.TEXTO_DESABILITADO)
    if variante == "perigo":
        return (tema.BRANCO, tema.VERMELHO_CLARO, tema.VERMELHO, tema.VERMELHO,
                tema.BRANCO, tema.TEXTO_DESABILITADO)
    if variante == "texto":
        return ("", tema.AZUL_CLARO, "", tema.AZUL_TEXTO, "", tema.TEXTO_DESABILITADO)
    return (tema.BRANCO, tema.AZUL_CLARO, tema.BORDA_CONTROLE, tema.TEXTO,
            tema.BRANCO, tema.TEXTO_DESABILITADO)


def _cor_do_pai(master: tk.Misc) -> str:
    try:
        return master.cget("bg")
    except tk.TclError:  # pai ttk: sem opção bg
        return tema.FUNDO


class Botao(tk.Canvas):
    def __init__(self, master: tk.Misc, texto: str, comando: Callable[[], None],
                 icone: str | None = None, variante: str = "secundario",
                 fundo_externo: str | None = None, altura: int = ALTURA_BOTAO) -> None:
        super().__init__(master, bg=fundo_externo or _cor_do_pai(master), highlightthickness=0,
                         bd=0, height=px(altura), takefocus=1)
        self._texto, self._icone, self._comando = texto, icone, comando
        if variante not in VARIANTES:
            raise ValueError(f"variante desconhecida: {variante}")
        self._variante = variante
        self._habilitado, self._sobre, self._foco = True, False, False
        self._ajustar_largura()
        self._desenhar()
        self.bind("<FocusIn>", lambda _e: self._definir_foco(True))
        self.bind("<FocusOut>", lambda _e: self._definir_foco(False))
        self.bind("<Enter>", lambda _e: self._definir_sobre(True))
        self.bind("<Leave>", lambda _e: self._definir_sobre(False))
        self.bind("<ButtonRelease-1>", self._ao_clicar)
        self.bind("<Return>", lambda _e: self.invocar())
        self.bind("<space>", lambda _e: self.invocar())

    # --- API -------------------------------------------------------------- #
    def invocar(self) -> None:
        if self._habilitado:
            self._comando()

    def habilitar(self, ativo: bool = True) -> None:
        self._habilitado = ativo
        self.configure(takefocus=1 if ativo else 0)  # Tab pula botões desabilitados
        self._desenhar()

    def definir_variante(self, variante: str) -> None:
        """Ex.: abas — a selecionada vira "primario"."""
        if variante not in VARIANTES:
            raise ValueError(f"variante desconhecida: {variante}")
        self._variante = variante
        self._ajustar_largura()
        self._desenhar()

    def definir_texto(self, texto: str, icone: str | None = None) -> None:
        self._texto = texto
        if icone is not None:
            self._icone = icone
        self._ajustar_largura()
        self._desenhar()

    # --- interno ---------------------------------------------------------- #
    def _glifo(self) -> str:
        return icones.glifo(self._icone) if self._icone else ""

    def _fonte(self) -> str:
        """Primário em semibold; secundário em regular, para não competir com ele."""
        return "texto_negrito" if self._variante == "primario" else "texto"

    def _ajustar_largura(self) -> None:
        largura = px(MARGEM_BOTAO) * 2 + tema.fonte(self._fonte()).measure(self._texto)
        if self._glifo():
            largura += icones.fonte_icone(10).measure(self._glifo()) + px(8)
        self.configure(width=largura)

    def _definir_sobre(self, sobre: bool) -> None:
        self._sobre = sobre
        self._desenhar()

    def _definir_foco(self, foco: bool) -> None:
        self._foco = foco
        self._desenhar()

    def _ao_clicar(self, evento: tk.Event) -> None:
        if 0 <= evento.x <= self.winfo_width() and 0 <= evento.y <= self.winfo_height():
            self.invocar()

    def _desenhar(self) -> None:
        fundo, hover, borda, texto, fundo_off, texto_off = cores_da_variante(self._variante)
        if not self._habilitado:
            fundo, texto = fundo_off, texto_off
            borda = tema.BORDA if self._variante != "texto" else ""
        elif self._sobre:
            fundo = hover
            if self._variante == "secundario":
                borda = tema.AZUL_FORTE
        espessura = 1
        if self._foco and self._habilitado:  # anel de foco visível (navegação por Tab)
            borda, espessura = tema.AZUL_FORTE, px(ESPESSURA_FOCO)
        self.configure(cursor="hand2" if self._habilitado else "")
        largura, altura = int(self.cget("width")), int(self.cget("height"))
        self.delete("all")
        meio = espessura / 2
        retangulo_arredondado(self, meio + 0.5, meio + 0.5, largura - meio - 0.5,
                              altura - meio - 0.5, px(RAIO_BOTAO), fill=fundo or self.cget("bg"),
                              outline=borda or fundo or self.cget("bg"), width=espessura)
        x = px(MARGEM_BOTAO)
        if glifo := self._glifo():
            self.create_text(x, altura / 2, text=glifo, anchor="w", fill=texto,
                             font=icones.fonte_icone(10))
            x += icones.fonte_icone(10).measure(glifo) + px(8)
        self.create_text(x, altura / 2, text=self._texto, anchor="w", fill=texto,
                         font=tema.fonte(self._fonte()))
