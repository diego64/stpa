"""=================================================================================================
 *  SPTA | componentes/desenho — primitivas de desenho em Canvas
 *  retangulo_arredondado | desenhar_checkbox | desenhar_badge | abreviar (reticências)
 *  ============================================================================================ """
from __future__ import annotations

import math
import tkinter as tk

from spta.interface import icones, tema
from spta.interface.apresentacao import TipoBadge
from spta.interface.tema import px


def cores_badge(tipo: TipoBadge) -> tuple[str, str]:
    """(fundo suave, texto) do selo, lidos do tema atual — discretos, sem cor forte."""
    return {
        TipoBadge.SUCESSO: (tema.VERDE_CLARO, tema.VERDE_ESCURO),
        TipoBadge.AVISO: (tema.LARANJA_CLARO, tema.LARANJA_ESCURO),
        TipoBadge.ERRO: (tema.VERMELHO_CLARO, tema.VERMELHO_ESCURO),
        TipoBadge.INFO: (tema.AZUL_CLARO, tema.AZUL_ESCURO),
        TipoBadge.NEUTRO: (tema.CINZA_CLARO, tema.CINZA),
    }[tipo]
MARGEM_BADGE, ALTURA_BADGE, RAIO_BADGE = 7, 18, 6

MARCADO, DESMARCADO, PARCIAL = "marcado", "desmarcado", "parcial"


def retangulo_arredondado(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                          raio: float, **opcoes) -> int:
    """Retângulo com cantos de raio ``raio`` (limitado à metade do lado: vira pílula).
    Cada canto é um arco de verdade (pontos calculados): o polígono suavizado do Tk só
    curvava metade do raio pedido."""
    raio = max(0.0, min(raio, (x2 - x1) / 2, (y2 - y1) / 2))
    passos = max(2, min(12, round(raio)))  # mais pontos em cantos maiores
    pontos: list[float] = []
    for cx, cy, inicio in ((x2 - raio, y1 + raio, -90), (x2 - raio, y2 - raio, 0),
                           (x1 + raio, y2 - raio, 90), (x1 + raio, y1 + raio, 180)):
        for i in range(passos + 1):
            angulo = math.radians(inicio + 90 * i / passos)
            pontos += [cx + raio * math.cos(angulo), cy + raio * math.sin(angulo)]
    return canvas.create_polygon(pontos, **opcoes)


def desenhar_checkbox(canvas: tk.Canvas, x: float, y: float, estado: str,
                      tags: tuple[str, ...] = (), habilitado: bool = True) -> None:
    """Desenha uma caixa de seleção com canto superior esquerdo em (x, y)."""
    lado = px(16)
    ativo = estado in (MARCADO, PARCIAL)
    cor = tema.AZUL if habilitado else tema.TEXTO_DESABILITADO
    contorno = tema.AZUL_FORTE if habilitado else cor  # verde-limão: contorno mais forte
    retangulo_arredondado(canvas, x, y, x + lado, y + lado, px(4), tags=tags,
                          fill=cor if ativo else tema.BRANCO,
                          outline=contorno if ativo else tema.BORDA_CONTROLE, width=1)
    if estado == MARCADO:
        canvas.create_line(x + lado * .25, y + lado * .52, x + lado * .43, y + lado * .7,
                           x + lado * .76, y + lado * .32, fill=tema.SOBRE_DESTAQUE,
                           width=max(2, px(2)), capstyle="round", joinstyle="round", tags=tags)
    elif estado == PARCIAL:
        canvas.create_line(x + lado * .27, y + lado / 2, x + lado * .73, y + lado / 2,
                           fill=tema.SOBRE_DESTAQUE, width=max(2, px(2)), capstyle="round",
                           tags=tags)


TAMANHO_ICONE_BADGE = 8


def _glifo_badge(icone: str | None) -> str:
    return icones.glifo(icone) if icone else ""


def largura_badge(texto: str, icone: str | None = None) -> int:
    largura = 2 * px(MARGEM_BADGE) + tema.fonte("badge").measure(texto)
    if glifo := _glifo_badge(icone):
        largura += icones.fonte_icone(TAMANHO_ICONE_BADGE).measure(glifo) + px(4)
    return largura


def desenhar_badge(canvas: tk.Canvas, x: float, y_centro: float, texto: str,
                   tipo: TipoBadge, tags: tuple[str, ...] = (), icone: str | None = None) -> int:
    """Selo pequeno: fundo claro, texto escuro, cantos levemente arredondados; com
    ``icone``, o ícone vem antes do texto (o estado não depende só da cor).
    Retorna a largura usada."""
    fundo, cor = cores_badge(tipo)
    largura, altura = largura_badge(texto, icone), px(ALTURA_BADGE)
    topo = y_centro - altura / 2
    retangulo_arredondado(canvas, x, topo, x + largura, topo + altura, px(RAIO_BADGE),
                          fill=fundo, outline=fundo, tags=tags)
    texto_x = x + px(MARGEM_BADGE)
    if glifo := _glifo_badge(icone):
        fonte_icone = icones.fonte_icone(TAMANHO_ICONE_BADGE)
        canvas.create_text(texto_x, y_centro, text=glifo, anchor="w", fill=cor,
                           font=fonte_icone, tags=tags)
        texto_x += fonte_icone.measure(glifo) + px(4)
    canvas.create_text(texto_x, y_centro, text=texto, anchor="w",
                       fill=cor, font=tema.fonte("badge"), tags=tags)
    return largura


_cache_abreviacao: dict[tuple[str, str, int], str] = {}


def abreviar(texto: str, nome_fonte: str, largura_maxima: int) -> str:
    """Corta o texto com reticências para caber na largura (só para exibição)."""
    chave = (texto, nome_fonte, largura_maxima)
    if chave in _cache_abreviacao:
        return _cache_abreviacao[chave]
    fonte = tema.fonte(nome_fonte)
    if largura_maxima <= 0:
        resultado = ""
    elif fonte.measure(texto) <= largura_maxima:
        resultado = texto
    else:
        baixo, alto = 0, len(texto)
        while baixo < alto:
            meio = (baixo + alto + 1) // 2
            if fonte.measure(texto[:meio] + "…") <= largura_maxima:
                baixo = meio
            else:
                alto = meio - 1
        resultado = texto[:baixo] + "…" if baixo else ""
    if len(_cache_abreviacao) > 20000:
        _cache_abreviacao.clear()
    _cache_abreviacao[chave] = resultado
    return resultado
