"""=================================================================================================
 *  SPTA | componentes/chip — etiqueta arredondada (tag), informativa ou de filtro
 *  Informativo → fundo cinza claro, texto escuro, sem clique (ex.: "COMPE 001")
 *  Filtro      → contorno; ativo = fundo verde-limão, texto grafite e "✓" antes do texto
 *                (o estado não depende só da cor); sob o mouse, fundo limão suave e borda
 *                oliva; clique, Enter ou Espaço alternam
 *  Foco        → borda oliva mais grossa (navegação por Tab)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.componentes.dica import associar_dica
from spta.interface.tema import px

ALTURA_CHIP, MARGEM_CHIP = 24, 10
MARCA_ATIVO = "✓ "


class Chip(tk.Canvas):
    def __init__(self, master: tk.Misc, texto: str,
                 ao_alternar: Callable[[bool], None] | None = None, ativo: bool = False,
                 dica: str | Callable[[], str] = "",
                 fundo_externo: str | None = None) -> None:
        super().__init__(master, bg=fundo_externo or tema.FUNDO, highlightthickness=0, bd=0,
                         height=px(ALTURA_CHIP), takefocus=1 if ao_alternar else 0)
        self._texto, self._ao_alternar, self._ativo = texto, ao_alternar, ativo
        self._habilitado, self._sobre, self._foco = True, False, False
        self.configure(width=self._largura())
        if ao_alternar:
            for evento, acao in (("<Enter>", lambda _e: self._marcar("_sobre", True)),
                                 ("<Leave>", lambda _e: self._marcar("_sobre", False)),
                                 ("<FocusIn>", lambda _e: self._marcar("_foco", True)),
                                 ("<FocusOut>", lambda _e: self._marcar("_foco", False)),
                                 ("<ButtonRelease-1>", lambda _e: self.alternar()),
                                 ("<Return>", lambda _e: self.alternar()),
                                 ("<space>", lambda _e: self.alternar())):
                self.bind(evento, acao, add="+")
        if dica:
            associar_dica(self, dica)
        self._desenhar()

    @property
    def filtro(self) -> bool:
        return self._ao_alternar is not None

    @property
    def ativo(self) -> bool:
        return self._ativo

    @property
    def texto(self) -> str:
        return self._texto

    def definir_texto(self, texto: str) -> None:
        if texto != self._texto:
            self._texto = texto
            self.configure(width=self._largura())
            self._desenhar()

    def definir_ativo(self, ativo: bool) -> None:
        if ativo != self._ativo:
            self._ativo = ativo
            self._desenhar()

    def habilitar(self, ativo: bool) -> None:
        self._habilitado = ativo
        self.configure(takefocus=1 if ativo and self.filtro else 0)
        self._desenhar()

    def alternar(self) -> None:
        if self._ao_alternar and self._habilitado:
            self._ativo = not self._ativo
            self._desenhar()
            self._ao_alternar(self._ativo)

    def _marcar(self, atributo: str, valor: bool) -> None:
        setattr(self, atributo, valor)
        self._desenhar()

    def _rotulo(self) -> str:
        return (MARCA_ATIVO if self._ativo else "") + self._texto

    def _largura(self) -> int:
        # reserva o espaço do "✓" para o chip não mudar de largura ao alternar
        texto = (MARCA_ATIVO if self.filtro else "") + self._texto
        return 2 * px(MARGEM_CHIP) + tema.fonte("pequeno_negrito").measure(texto) + 2

    def _desenhar(self) -> None:
        largura, altura = int(self.cget("width")), int(self.cget("height"))
        if not self.filtro:
            fundo, borda, cor = tema.CINZA_CLARO, tema.CINZA_CLARO, tema.TEXTO
        elif self._ativo and self._habilitado:
            fundo, borda, cor = tema.AZUL, tema.AZUL_FORTE, tema.SOBRE_DESTAQUE
        elif self._ativo:  # desabilitado: neutro, sem parecer clicável
            fundo, borda, cor = tema.CINZA_CLARO, tema.BORDA, tema.TEXTO
        elif self._sobre and self._habilitado:
            fundo, borda, cor = tema.AZUL_CLARO, tema.AZUL_FORTE, tema.TEXTO
        else:
            fundo, borda, cor = tema.BRANCO, tema.BORDA_CONTROLE, tema.TEXTO
        if not self._habilitado:
            cor = tema.TEXTO_DESABILITADO
        espessura = px(tema.ESPESSURA_FOCO) if self._foco else 1
        if self._foco:
            borda = tema.AZUL_FORTE
        self.configure(cursor="hand2" if self.filtro and self._habilitado else "")
        self.delete("all")
        retangulo_arredondado(self, 1, 1, largura - 1, altura - 1, altura / 2, fill=fundo,
                              outline=borda, width=espessura)
        self.create_text(largura / 2, altura / 2, text=self._rotulo(), fill=cor,
                         font=tema.fonte("pequeno_negrito" if self._ativo else "pequeno"))
