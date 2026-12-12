"""=================================================================================================
 *  SPTA | interface/fontes — Space Grotesk, Inter e JetBrains Mono (licença SIL OFL)
 *  Registrar → TTFs de assets/fontes como fontes PRIVADAS do processo (sem instalar)
 *  Pesos     → Space Grotesk 500/600/700 (títulos, números e marca)
 *              Inter 400/500/600 (textos, menu, botões, tabela)
 *              JetBrains Mono 400/500 (caminhos, layouts e trechos técnicos)
 *  Sistema   → Segoe UI 400/600/700 (fonte da interface: títulos, textos, menu, tabela)
 *  Obs: sem os arquivos (ou fora do Windows) usa a reserva: Segoe UI / Consolas.
 *  ============================================================================================ """
from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

PASTA_FONTES = Path(__file__).parent / "assets" / "fontes"
FR_PRIVATE = 0x10  # fonte visível só para este processo

TITULOS, TEXTO, MONO = "Space Grotesk", "Inter", "JetBrains Mono"
SISTEMA = "Segoe UI"
PESOS_DISPONIVEIS = {TITULOS: (500, 600, 700), TEXTO: (400, 500, 600), MONO: (400, 500),
                     SISTEMA: (400, 600, 700)}
RESERVAS = {TITULOS: ("Segoe UI", "Arial"), TEXTO: ("Segoe UI", "Arial"),
            MONO: ("Cascadia Mono", "Consolas", "Courier New"),
            SISTEMA: ("Arial", "Helvetica")}

# No Windows cada peso estático aparece como uma "família" própria
# (Inter SemiBold, Segoe UI Semibold...).
_SUFIXO_DO_PESO = {500: ("Medium",), 600: ("SemiBold", "Semibold")}

_estado = {"carregadas": False}


def registrar_fontes_privadas() -> int:
    """Registra os TTF empacotados. Chamar antes de criar a janela. Retorna a quantidade."""
    if sys.platform != "win32" or not PASTA_FONTES.is_dir():
        return 0
    try:
        import ctypes

        adicionar = ctypes.windll.gdi32.AddFontResourceExW
    except (AttributeError, OSError):
        return 0
    quantidade = sum(1 for arquivo in sorted(PASTA_FONTES.glob("*.ttf"))
                     if adicionar(str(arquivo), FR_PRIVATE, 0) > 0)
    _estado["carregadas"] = quantidade > 0
    return quantidade


def resolver(root: tk.Misc, familia: str, peso: int) -> tuple[str, str]:
    """Converte (família, peso CSS) no par (família do sistema, peso do Tk)."""
    if peso not in PESOS_DISPONIVEIS[familia]:
        raise ValueError(f"{familia} não tem o peso {peso} definido")
    instaladas = set(tkfont.families(root))
    if familia in instaladas or any(f.startswith(familia) for f in instaladas):
        for sufixo in _SUFIXO_DO_PESO.get(peso, ()):
            if f"{familia} {sufixo}" in instaladas:
                return f"{familia} {sufixo}", "normal"
        return familia, "bold" if peso >= 700 else "normal"
    reserva = next((f for f in RESERVAS[familia] if f in instaladas), "TkDefaultFont")
    return reserva, "bold" if peso >= 600 else "normal"


def criar_fonte(root: tk.Misc, familia: str, peso: int, tamanho: float) -> tkfont.Font:
    """``tamanho`` em pontos. O Tk só aceita pontos inteiros: meio ponto (ex.: 9.5) vira o
    tamanho equivalente em pixels (negativo), calculado com o DPI real do monitor."""
    nome, peso_tk = resolver(root, familia, peso)
    if float(tamanho).is_integer():
        return tkfont.Font(root, family=nome, size=int(tamanho), weight=peso_tk)
    pixels = round(tamanho * root.winfo_fpixels("1i") / 72)
    return tkfont.Font(root, family=nome, size=-pixels, weight=peso_tk)
