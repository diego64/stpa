"""=================================================================================================
 *  SPTA | interface/contraste — razão de contraste entre duas cores (WCAG 2.x)
 *  razao(texto, fundo) → 1.0 a 21.0; texto comum precisa de pelo menos 4.5 (MINIMO_TEXTO)
 *  Obs: só cálculo (sem Tk); usado nos testes das paletas e das cores dos bancos.
 *  ============================================================================================ """
from __future__ import annotations

MINIMO_TEXTO = 4.5
MINIMO_GRAFICO = 3.0  # ícones, bordas de controles e texto grande


def _canal(valor: int) -> float:
    c = valor / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminancia(cor: str) -> float:
    cor = cor.lstrip("#")
    if len(cor) != 6:
        raise ValueError(f"cor inválida: #{cor} (use #RRGGBB)")
    r, g, b = (int(cor[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _canal(r) + 0.7152 * _canal(g) + 0.0722 * _canal(b)


def razao(cor_a: str, cor_b: str) -> float:
    clara, escura = sorted((luminancia(cor_a), luminancia(cor_b)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)
