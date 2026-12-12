"""=================================================================================================
 *  SPTA | componentes/etapas — indicador do fluxo "1. Selecionar → 2. Analisar → 3. Processar"
 *  Concluída → círculo verde com check | Atual → círculo azul com o número e texto em negrito
 *  Futura    → círculo vazado cinza
 *  Acessível → o estado não depende só da cor: a etapa atual tem "(atual)" na dica e
 *              a concluída troca o número pelo check
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from spta.interface import tema
from spta.interface.componentes.dica import associar_dica
from spta.interface.selecao import ROTULOS_ETAPAS, Etapa
from spta.interface.tema import px

DIAMETRO, ESPACO_ROTULO, LARGURA_CONECTOR = 20, 6, 28


class IndicadorEtapas(tk.Canvas):
    def __init__(self, master: tk.Misc, descricao: Callable[[Etapa], str],
                 fundo: str | None = None) -> None:
        super().__init__(master, bg=fundo or tema.FUNDO, highlightthickness=0, bd=0,
                         height=px(DIAMETRO) + 2)
        self._atual, self._em_andamento = Etapa.SELECIONAR, False
        self._descricao = descricao
        associar_dica(self, self._texto_dica)
        self._desenhar()

    def definir(self, etapa: Etapa, em_andamento: bool = False) -> None:
        if (etapa, em_andamento) != (self._atual, self._em_andamento):
            self._atual, self._em_andamento = etapa, em_andamento
            self._desenhar()

    @property
    def atual(self) -> Etapa:
        return self._atual

    def _texto_dica(self) -> str:
        linhas = []
        for etapa in Etapa:
            marca = ("✓ " if etapa.value < self._atual.value else
                     "▶ " if etapa is self._atual else "   ")
            sufixo = "  (atual)" if etapa is self._atual else ""
            linhas.append(f"{marca}{etapa.value}. {ROTULOS_ETAPAS[etapa]}{sufixo}")
        return "\n".join(linhas) + "\n\n" + self._descricao(self._atual)

    def _desenhar(self) -> None:
        self.delete("all")
        diametro, x = px(DIAMETRO), 1
        meio = diametro / 2 + 1
        for etapa in Etapa:
            concluida, atual = etapa.value < self._atual.value, etapa is self._atual
            if concluida:
                cor_circulo, cor_numero, preenchido = tema.VERDE, tema.SOBRE_COR, True
            elif atual:
                cor_circulo, cor_numero, preenchido = tema.AZUL, tema.SOBRE_DESTAQUE, True
            else:
                cor_circulo, cor_numero, preenchido = tema.BORDA_FORTE, tema.TEXTO_SECUNDARIO, False
            self.create_oval(x, 1, x + diametro, 1 + diametro, width=max(1, px(1.5)),
                             outline=cor_circulo, fill=cor_circulo if preenchido else "")
            if concluida:  # check desenhado (não depende da fonte de ícones)
                self.create_line(x + diametro * .28, meio + diametro * .02,
                                 x + diametro * .44, meio + diametro * .18,
                                 x + diametro * .72, meio - diametro * .16,
                                 fill=cor_numero, width=max(2, px(2)), capstyle="round",
                                 joinstyle="round")
            else:
                self.create_text(x + diametro / 2, meio, text=str(etapa.value), fill=cor_numero,
                                 font=tema.fonte("badge"))
            x += diametro + px(ESPACO_ROTULO)
            texto = ROTULOS_ETAPAS[etapa] + ("…" if atual and self._em_andamento else "")
            fonte = "texto_negrito" if atual else "texto"
            self.create_text(x, meio, text=texto, anchor="w", font=tema.fonte(fonte),
                             fill=tema.TEXTO if atual or concluida else tema.TEXTO_SECUNDARIO)
            x += tema.fonte(fonte).measure(texto)
            if etapa is not Etapa.PROCESSAR:
                x += px(ESPACO_ROTULO)
                self.create_line(x, meio, x + px(LARGURA_CONECTOR), meio,
                                 fill=tema.VERDE if concluida else tema.BORDA_FORTE,
                                 width=max(1, px(1.5)))
                x += px(LARGURA_CONECTOR) + px(ESPACO_ROTULO)
        # largura extra para o "…" não mudar o tamanho a cada estado
        self.configure(width=x + tema.fonte("texto_negrito").measure("…") + 1)
