"""=================================================================================================
 *  SPTA | componentes/indicador — faixa única de indicadores (sem cartões separados)
 *  FaixaIndicadores → cartão branco de cantos arredondados e borda discreta; itens separados
 *                     por linhas verticais
 *  Indicador        → faixa colorida à esquerda + ícone e título na 1ª linha; valor grande
 *                     (e legenda curta) na 2ª
 *  Cor semântica    → destacado: faixa, ícone e valor na cor da paleta (verde = sucesso,
 *                     vermelho = erro...); neutro (ex.: valor 0): sem faixa, ícone cinza e
 *                     valor na cor do texto
 *  Legenda          → detalhe do número na dica (tooltip)
 *  Clicável         → tornar_clicavel(comando): vira filtro (mouse, Tab + Enter/Espaço);
 *                     marcar_ativo: barra oliva embaixo e título em negrito (não só cor)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta.interface import icones, tema
from spta.interface.componentes.dica import associar_dica
from spta.interface.componentes.fundo_arredondado import FundoArredondado, recuo
from spta.interface.tema import px

PALETAS = ("azul", "verde", "vermelho", "laranja", "cinza")
LARGURA_FAIXA = 3


def cor_da_paleta(paleta: str) -> str:
    """Cor de texto/ícone da paleta, lida do tema atual (contraste >= 4.5 nos dois temas)."""
    return {"azul": tema.AZUL_TEXTO, "verde": tema.VERDE, "vermelho": tema.VERMELHO,
            "laranja": tema.LARANJA, "cinza": tema.CINZA}[paleta]


class FaixaIndicadores(tk.Frame):
    """Use ``faixa.adicionar(...)`` na ordem em que os indicadores devem aparecer."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.BRANCO, padx=px(tema.ESPACO_SM), pady=recuo())
        FundoArredondado(self, tema.BRANCO, tema.BORDA)
        self._quantidade = 0

    def adicionar(self, titulo: str, icone: str, paleta: str = "azul",
                  valor_inicial: str = "0", fonte_valor: str = "indicador") -> Indicador:
        if self._quantidade:
            tk.Frame(self, width=1, bg=tema.BORDA).grid(row=0, column=2 * self._quantidade - 1,
                                                       sticky="ns", pady=px(tema.ESPACO_MD))
        indicador = Indicador(self, titulo, icone, paleta, valor_inicial, fonte_valor)
        coluna = 2 * self._quantidade
        self.columnconfigure(coluna, weight=1, uniform="indicadores")
        indicador.grid(row=0, column=coluna, sticky="nsew", padx=(0, px(tema.ESPACO_LG)),
                       pady=px(tema.ESPACO_MD))
        self._quantidade += 1
        return indicador


class Indicador(tk.Frame):
    def __init__(self, master: tk.Misc, titulo: str, icone: str, paleta: str = "azul",
                 valor_inicial: str = "0", fonte_valor: str = "indicador") -> None:
        super().__init__(master, bg=tema.BRANCO)
        self._faixa = tk.Frame(self, width=px(LARGURA_FAIXA), bg=tema.BRANCO)
        self._faixa.pack(side="left", fill="y", padx=(0, px(tema.ESPACO_MD)))
        conteudo = tk.Frame(self, bg=tema.BRANCO)
        conteudo.pack(side="left", fill="both", expand=True)
        topo = tk.Frame(conteudo, bg=tema.BRANCO)
        topo.pack(fill="x")
        self._icone = tk.Label(topo, text=icones.glifo(icone), font=icones.fonte_icone(10),
                               bg=tema.BRANCO)
        if icones.disponivel():
            self._icone.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._titulo = tk.Label(topo, text=titulo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                font=tema.fonte("pequeno"), anchor="w")
        self._titulo.pack(side="left", fill="x")
        linha_valor = tk.Frame(conteudo, bg=tema.BRANCO)
        linha_valor.pack(fill="x", pady=(px(tema.ESPACO_XXS), 0))
        self._valor = tk.Label(linha_valor, text=valor_inicial, bg=tema.BRANCO, fg=tema.TEXTO,
                               font=tema.fonte(fonte_valor), anchor="w")
        self._valor.pack(side="left")
        self._legenda = tk.Label(linha_valor, text="", bg=tema.BRANCO,
                                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"))
        self._legenda.pack(side="left", padx=(px(tema.ESPACO_SM), 0), pady=(px(4), 0))
        self._texto_legenda = ""
        self._barra = tk.Frame(conteudo, height=px(3), bg=tema.BRANCO)
        self._barra.pack(fill="x", side="bottom", pady=(px(tema.ESPACO_XS), 0))
        self.paleta, self.destacado, self.ativo = paleta, False, False
        self._partes = (self, conteudo, topo, linha_valor, self._icone, self._titulo,
                        self._valor, self._legenda)
        for widget in self._partes:
            associar_dica(widget, lambda: self._texto_legenda)
        self.definir_paleta(paleta, icone_colorido=True)

    def definir_paleta(self, paleta: str, colorir_valor: bool = False,
                       icone_colorido: bool | None = None) -> None:
        """``colorir_valor`` = destacado (faixa e valor coloridos). O ícone acompanha o
        destaque, a menos que ``icone_colorido`` diga o contrário."""
        cor = cor_da_paleta(paleta)
        icone_colorido = colorir_valor if icone_colorido is None else icone_colorido
        self.paleta, self.destacado = paleta, colorir_valor
        self._faixa.configure(bg=cor if colorir_valor and paleta != "cinza" else tema.BRANCO)
        self._icone.configure(fg=cor if icone_colorido else tema.CINZA)
        self._valor.configure(fg=cor if colorir_valor else tema.TEXTO)

    def tornar_clicavel(self, comando) -> None:
        from spta.interface.componentes.foco import focavel

        for widget in self._partes:
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _e: comando(), add="+")
        focavel(self, comando)

    def marcar_ativo(self, ativo: bool) -> None:
        self.ativo = ativo
        self._barra.configure(bg=tema.AZUL_FORTE if ativo else tema.BRANCO)
        self._titulo.configure(font=tema.fonte("pequeno_negrito" if ativo else "pequeno"),
                               fg=tema.TEXTO if ativo else tema.TEXTO_SECUNDARIO)

    def definir_titulo(self, titulo: str, icone: str | None = None) -> None:
        self._titulo.configure(text=titulo)
        if icone is not None:
            self.definir_icone(icone)

    def definir_icone(self, icone: str) -> None:
        self._icone.configure(text=icones.glifo(icone))

    def atualizar(self, valor: str, legenda: str | None = None, legenda_curta: str = "") -> None:
        """``legenda`` vai para a dica; ``legenda_curta`` aparece ao lado do valor."""
        self._valor.configure(text=valor)
        if legenda is not None:
            self._texto_legenda = legenda
        self._legenda.configure(text=legenda_curta)

    @property
    def valor(self) -> str:
        return self._valor.cget("text")

    @property
    def icone(self) -> str:
        return self._icone.cget("text")
