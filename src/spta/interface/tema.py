"""=================================================================================================
 *  SPTA | interface/tema — identidade visual: cores, fontes, escala de DPI e estilos ttk
 *  Temas   → CLARO (padrão) e ESCURO; aplicar_tema() troca as cores deste módulo
 *  Uso     → sempre ler tema.COR na hora de desenhar (nunca guardar o valor em constante
 *            de módulo ou valor padrão de parâmetro), para acompanhar a troca de tema
 *  BRANCO  → cor de SUPERFÍCIE (cartões, campos, tabela): fica escura no tema escuro
 *  SOBRE_COR → texto/ícone sobre fundo escuro (menu grafite, dica): sempre claro
 *  SOBRE_DESTAQUE → texto/ícone sobre o turquesa (botão principal, item ativo, seleção):
 *            grafite (branco sobre turquesa não tem contraste)
 *  Paleta  → 60/30/10: grafite #292D32 (AZUL_MARINHO*, TEXTO), branco/gelo #F5F7F8 / #FFFFFF
 *            (FUNDO, BRANCO) e turquesa #14D9C4 (AZUL*) só nos destaques; ver IDENTIDADE
 *  AZUL x AZUL_FORTE x AZUL_TEXTO → AZUL é preenchimento turquesa (botão, item ativo,
 *            progresso); AZUL_FORTE é contorno/foco/linha (>= 3:1 sobre o branco);
 *            AZUL_TEXTO é texto ou ícone turquesa sobre superfície (>= 4.5:1)
 *  Contraste → todo texto >= 4.5:1 sobre FUNDO, BRANCO, CINZA_CLARO, CABECALHO_TABELA e
 *            AZUL_CLARO nos dois temas; bordas e ícones >= 3:1 (tests/test_contraste_tema.py)
 *  Exceção  → TEXTO_DESABILITADO (controle inativo; a WCAG não exige contraste)
 *  BORDA_CONTROLE → contorno de controles (campos, botão secundário, chips, checkbox,
 *            cartões do seletor de banco): >= 3:1 (WCAG 1.4.11). BORDA/BORDA_FORTE ficam para
 *            divisórias e molduras decorativas
 *  Fontes  → tamanhos em pontos (o Tk converte conforme o DPI do monitor)
 *  Medidas → em pixels, sempre por px() para acompanhar a escala do Windows
 *  ============================================================================================ """
from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from spta.interface import fontes, icones

# --- cores ---------------------------------------------------------------- #
# Identidade 60/30/10: grafite (estrutura: menu, títulos, texto), branco/gelo (conteúdo) e
# turquesa (só destaques). Os nomes AZUL*/AZUL_MARINHO* foram mantidos para não renomear
# componentes: AZUL_MARINHO* = grafite; AZUL* = turquesa.
# Nos dois temas: *_CLARO = fundo suave de selo; *_ESCURO = texto sobre esse fundo.
CLARO, ESCURO = "claro", "escuro"
PALETAS: dict[str, dict[str, str]] = {
    CLARO: {
        # menu lateral e estrutura: GRAFITE (60%)
        "AZUL_MARINHO": "#292D32", "AZUL_MARINHO_HOVER": "#353A40",
        "AZUL_MARINHO_ATIVO": "#40464D", "TEXTO_MENU": "#C9D0D4", "TEXTO_MENU_FRACO": "#9AA4AA",
        "SOBRE_COR": "#FFFFFF", "TEXTO_MENU_DESABILITADO": "#5A6168",
        # destaque: TURQUESA (10%) — botão principal, item ativo, etapa atual, progresso
        "AZUL": "#14D9C4", "AZUL_HOVER": "#10C4B1", "AZUL_DESABILITADO": "#B5EFE8",
        "SOBRE_DESTAQUE": "#292D32", "AZUL_FORTE": "#0F9988", "AZUL_CLARO": "#E6FAF8",
        "AZUL_ESCURO": "#0A6E64", "AZUL_TEXTO": "#0A7A6F", "VERDE": "#0F7A5A",
        "VERDE_CLARO": "#E2F6EE", "VERDE_ESCURO": "#0B5E45", "LARANJA": "#A35700",
        "LARANJA_CLARO": "#FDF1DC", "LARANJA_ESCURO": "#8A4B04", "VERMELHO": "#C8281C",
        "VERMELHO_CLARO": "#FCEBEA", "VERMELHO_ESCURO": "#8F1D14", "CINZA": "#5E6A72",
        "CINZA_CLARO": "#F2F5F6",
        # conteúdo: BRANCO/GELO (30%) — fundo, cartões, campos e tabelas
        "FUNDO": "#F5F7F8", "BRANCO": "#FFFFFF", "BORDA": "#D9E0E3", "BORDA_FORTE": "#C5CED2",
        "BORDA_CONTROLE": "#7F8990", "TEXTO": "#292D32", "TEXTO_SECUNDARIO": "#65717A",
        "TEXTO_PLACEHOLDER": "#65717A", "TEXTO_DESABILITADO": "#A3ACB1",
        "CABECALHO_TABELA": "#F5F7F8", "LINHA_ALTERNADA": "#FFFFFF",
        "LINHA_DIVISORIA": "#E8EDEF", "LINHA_HOVER": "#F0FBFA", "LINHA_SELECIONADA": "#D9F7F3",
        "FUNDO_DICA": "#292D32", "BARRA_ROLAGEM": "#C5CED2", "BARRA_ROLAGEM_ATIVA": "#A6B1B7",
        # partes do nome do PDF (prévia e padrão): texto sobre fundo próprio
        "PARTE_EMPRESA": "#1F5FBF", "PARTE_EMPRESA_FUNDO": "#E8F0FC",
        "PARTE_CONTRATO": "#6B3FA0", "PARTE_CONTRATO_FUNDO": "#F1EAFB",
        "PARTE_MEDICAO": "#0F6B63", "PARTE_MEDICAO_FUNDO": "#E3F5F3", "PARTE_NF": "#9A3412",
        "PARTE_NF_FUNDO": "#FCEDE4",
    },
    ESCURO: {
        "AZUL_MARINHO": "#1A1D21", "AZUL_MARINHO_HOVER": "#24282D",
        "AZUL_MARINHO_ATIVO": "#2E3338", "TEXTO_MENU": "#C2CACF", "TEXTO_MENU_FRACO": "#8C979E",
        "SOBRE_COR": "#FFFFFF", "TEXTO_MENU_DESABILITADO": "#4A5157", "AZUL": "#14D9C4",
        "AZUL_HOVER": "#3FE3D1", "AZUL_DESABILITADO": "#1F4A46", "SOBRE_DESTAQUE": "#292D32",
        "AZUL_FORTE": "#14D9C4", "AZUL_CLARO": "#143834", "AZUL_ESCURO": "#7FEDE1",
        "AZUL_TEXTO": "#4FE0D0", "VERDE": "#3FCF8E", "VERDE_CLARO": "#143327",
        "VERDE_ESCURO": "#86E3B6", "LARANJA": "#E39A3B", "LARANJA_CLARO": "#3A2A12",
        "LARANJA_ESCURO": "#F2C07A", "VERMELHO": "#F2736A", "VERMELHO_CLARO": "#3F1F1D",
        "VERMELHO_ESCURO": "#F6A49D", "CINZA": "#A3ADB3", "CINZA_CLARO": "#2A2F35",
        "FUNDO": "#1F2226", "BRANCO": "#25292E", "BORDA": "#343A40", "BORDA_FORTE": "#434A51",
        "BORDA_CONTROLE": "#737D84", "TEXTO": "#E6EAEC", "TEXTO_SECUNDARIO": "#A7B1B7",
        "TEXTO_PLACEHOLDER": "#959FA6", "TEXTO_DESABILITADO": "#5C656C",
        "CABECALHO_TABELA": "#2A2E34", "LINHA_ALTERNADA": "#25292E",
        "LINHA_DIVISORIA": "#30353B", "LINHA_HOVER": "#2B3136", "LINHA_SELECIONADA": "#173D39",
        "FUNDO_DICA": "#343A40", "BARRA_ROLAGEM": "#434A51", "BARRA_ROLAGEM_ATIVA": "#555D65",
        "PARTE_EMPRESA": "#8FBDF7", "PARTE_EMPRESA_FUNDO": "#1B2D45",
        "PARTE_CONTRATO": "#C9AEF2", "PARTE_CONTRATO_FUNDO": "#2A2140",
        "PARTE_MEDICAO": "#72D6CA", "PARTE_MEDICAO_FUNDO": "#13302D", "PARTE_NF": "#F5AA85",
        "PARTE_NF_FUNDO": "#3A2218",
    },
}

# Variáveis globais da identidade visual (equivalentes às --color-* do guia de estilo)
IDENTIDADE = {
    "graphite": "#292D32", "background": "#F5F7F8", "surface": "#FFFFFF",
    "turquoise": "#14D9C4", "text-primary": "#292D32", "text-secondary": "#65717A",
    "border": "#D9E0E3",
}

# Valores iniciais (tema claro); aplicar_tema() reescreve todos.
AZUL_MARINHO = "#292D32"
AZUL_MARINHO_HOVER = "#353A40"
AZUL_MARINHO_ATIVO = "#40464D"
TEXTO_MENU = "#C9D0D4"
TEXTO_MENU_FRACO = "#9AA4AA"
SOBRE_COR = "#FFFFFF"
TEXTO_MENU_DESABILITADO = "#5A6168"
AZUL = "#14D9C4"
AZUL_HOVER = "#10C4B1"
AZUL_DESABILITADO = "#B5EFE8"
SOBRE_DESTAQUE = "#292D32"
AZUL_FORTE = "#0F9988"
AZUL_CLARO = "#E6FAF8"
AZUL_ESCURO = "#0A6E64"
AZUL_TEXTO = "#0A7A6F"
VERDE = "#0F7A5A"
VERDE_CLARO = "#E2F6EE"
VERDE_ESCURO = "#0B5E45"
LARANJA = "#A35700"
LARANJA_CLARO = "#FDF1DC"
LARANJA_ESCURO = "#8A4B04"
VERMELHO = "#C8281C"
VERMELHO_CLARO = "#FCEBEA"
VERMELHO_ESCURO = "#8F1D14"
CINZA = "#5E6A72"
CINZA_CLARO = "#F2F5F6"
FUNDO = "#F5F7F8"
BRANCO = "#FFFFFF"
BORDA = "#D9E0E3"
BORDA_FORTE = "#C5CED2"
BORDA_CONTROLE = "#7F8990"
TEXTO = "#292D32"
TEXTO_SECUNDARIO = "#65717A"
TEXTO_PLACEHOLDER = "#65717A"
TEXTO_DESABILITADO = "#A3ACB1"
CABECALHO_TABELA = "#F5F7F8"
LINHA_ALTERNADA = "#FFFFFF"
LINHA_DIVISORIA = "#E8EDEF"
LINHA_HOVER = "#F0FBFA"
LINHA_SELECIONADA = "#D9F7F3"
FUNDO_DICA = "#292D32"
BARRA_ROLAGEM = "#C5CED2"
BARRA_ROLAGEM_ATIVA = "#A6B1B7"
PARTE_EMPRESA = "#1F5FBF"
PARTE_EMPRESA_FUNDO = "#E8F0FC"
PARTE_CONTRATO = "#6B3FA0"
PARTE_CONTRATO_FUNDO = "#F1EAFB"
PARTE_MEDICAO = "#0F6B63"
PARTE_MEDICAO_FUNDO = "#E3F5F3"
PARTE_NF = "#9A3412"
PARTE_NF_FUNDO = "#FCEDE4"

# --- medidas (design tokens) ---------------------------------------------- #
# Em pixels base (100%); use sempre px() na hora de aplicar. Componentes novos e revisados
# leem daqui em vez de guardar números próprios.
ESPACO_XXS, ESPACO_XS, ESPACO_SM, ESPACO_MD, ESPACO_LG, ESPACO_XL = 2, 4, 8, 12, 16, 24
ESPACO_BLOCO = 20             # entre blocos de uma página (faixa de 16 a 24 px)
ESPACO_ENTRE_CONTROLES = 6    # botões/campos lado a lado numa mesma barra
RAIO_PEQUENO, RAIO_MEDIO, RAIO_GRANDE = 4, 5, 8
ALTURA_CONTROLE = 32          # botões, campos, abas
ESPESSURA_FOCO = 2            # anel de foco visível
TRACEJADO = (6, 4)            # borda tracejada das zonas de soltar arquivos

_tema_atual = {"nome": CLARO}


def tema_atual() -> str:
    return _tema_atual["nome"]


def aplicar_tema(nome: str, root: tk.Tk | None = None) -> None:
    """Troca as cores deste módulo. Com ``root``, também reconfigura fundo e estilos ttk.
    Os widgets já criados não mudam sozinhos: a janela é remontada (ver gui.py)."""
    if nome not in PALETAS:
        raise ValueError(f"tema desconhecido: {nome}")
    globals().update(PALETAS[nome])
    _tema_atual["nome"] = nome
    if root is not None:
        root.configure(bg=FUNDO)
        _configurar_estilos_ttk(root)

# nome: (família, peso CSS, tamanho em pontos; meio ponto é aceito, ver fontes.criar_fonte).
# Pesos conforme fontes.PESOS_DISPONIVEIS. Textos secundários com 9.5 a 10.5 pt (legibilidade).
# Interface em Segoe UI (fonte nativa do Windows); monoespaçada só em trechos técnicos.
_SISTEMA = fontes.SISTEMA
_ESTILOS_DE_TEXTO = {
    "titulo": (_SISTEMA, 600, 15),                # título da página, semibold
    "secao": (_SISTEMA, 600, 10),                 # títulos de seções e painéis
    "marca": (_SISTEMA, 700, 13),
    "marca_menu": (_SISTEMA, 400, 11),            # "Menu" no topo do menu lateral
    "indicador": (_SISTEMA, 600, 18),             # números dos indicadores
    "indicador_texto": (_SISTEMA, 600, 13),       # Status (texto) nos indicadores
    "subtitulo": (_SISTEMA, 400, 10.5),
    "texto": (_SISTEMA, 400, 10),
    "texto_negrito": (_SISTEMA, 600, 10),         # botões, item ativo do menu
    "menu": (_SISTEMA, 400, 10),
    "pequeno": (_SISTEMA, 400, 9.5),
    "pequeno_negrito": (_SISTEMA, 600, 9.5),      # chips ativos, rótulos curtos
    "tabela": (_SISTEMA, 400, 9.5),
    "tabela_cabecalho": (_SISTEMA, 600, 9.5),
    "badge": (_SISTEMA, 600, 8),
    "mono": (fontes.MONO, 400, 9),                # caminhos e trechos técnicos
    "mono_destaque": (fontes.MONO, 500, 10),      # nomes de layout
}

_estado = {"escala": 1.0}
_fontes: dict[str, tkfont.Font] = {}


def ativar_dpi_windows() -> None:
    """Evita texto borrado em monitores com escala (125%, 150%...). Chamar antes do Tk()."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def px(valor: float) -> int:
    return round(valor * _estado["escala"])


def fonte(nome: str) -> tkfont.Font:
    return _fontes[nome]


def inicializar(root: tk.Tk) -> None:
    _estado["escala"] = max(1.0, root.winfo_fpixels("1i") / 96)
    for nome, (familia, peso, tamanho) in _ESTILOS_DE_TEXTO.items():
        _fontes[nome] = fontes.criar_fonte(root, familia, peso, tamanho)
    _fontes["link"] = _fontes["texto"].copy()  # texto sublinhado (links)
    _fontes["link"].configure(underline=True)
    icones.inicializar(root)
    root.configure(bg=FUNDO)
    root.option_add("*Font", _fontes["texto"])
    _configurar_estilos_ttk(root)


def _configurar_estilos_ttk(root: tk.Tk) -> None:
    estilo = ttk.Style(root)
    estilo.theme_use("clam")

    estilo.configure("SPTA.TEntry", fieldbackground=BRANCO, foreground=TEXTO,
                     bordercolor=BORDA_CONTROLE, lightcolor=BORDA_CONTROLE,
                     darkcolor=BORDA_CONTROLE,
                     insertcolor=TEXTO, padding=(px(8), px(5)))
    estilo.map("SPTA.TEntry",
               bordercolor=[("focus", AZUL_FORTE)], lightcolor=[("focus", AZUL_FORTE)],
               darkcolor=[("focus", AZUL_FORTE)], fieldbackground=[("readonly", BRANCO)],
               selectbackground=[("!focus", LINHA_SELECIONADA)])
    estilo.configure("SPTA.TEntry", selectbackground=AZUL, selectforeground=SOBRE_DESTAQUE)
    # editor dentro da célula da tabela: mesma aparência, sem o recuo vertical
    estilo.configure("Celula.SPTA.TEntry", padding=(px(8), 0), bordercolor=AZUL_FORTE,
                     lightcolor=AZUL_FORTE, darkcolor=AZUL_FORTE)

    for orientacao in ("Vertical", "Horizontal"):
        estilo.configure(f"{orientacao}.TScrollbar", troughcolor=BRANCO,
                         background=BARRA_ROLAGEM, bordercolor=BRANCO,
                         lightcolor=BARRA_ROLAGEM, darkcolor=BARRA_ROLAGEM,
                         arrowcolor=TEXTO_SECUNDARIO, gripcount=0, arrowsize=px(12),
                         relief="flat")
        estilo.map(f"{orientacao}.TScrollbar", background=[("active", BARRA_ROLAGEM_ATIVA)])

    estilo.configure("SPTA.TCombobox", fieldbackground=BRANCO, background=BRANCO,
                     foreground=TEXTO, arrowcolor=TEXTO_SECUNDARIO, bordercolor=BORDA_CONTROLE,
                     lightcolor=BRANCO, darkcolor=BRANCO, padding=(px(6), px(3)))
    estilo.map("SPTA.TCombobox", fieldbackground=[("readonly", BRANCO)],
               foreground=[("readonly", TEXTO)], selectbackground=[("readonly", BRANCO)],
               selectforeground=[("readonly", TEXTO)], bordercolor=[("focus", AZUL_FORTE)],
               arrowcolor=[("disabled", TEXTO_DESABILITADO)])
    root.option_add("*TCombobox*Listbox.background", BRANCO)
    root.option_add("*TCombobox*Listbox.foreground", TEXTO)
    root.option_add("*TCombobox*Listbox.selectBackground", AZUL)
    root.option_add("*TCombobox*Listbox.selectForeground", SOBRE_DESTAQUE)
    estilo.map("SPTA.TEntry", foreground=[("disabled", TEXTO_DESABILITADO)])
    estilo.configure("SPTA.Treeview", background=BRANCO, fieldbackground=BRANCO,
                     foreground=TEXTO, bordercolor=BORDA, lightcolor=BORDA, darkcolor=BORDA,
                     rowheight=px(30), font=_fontes["tabela"])
    estilo.map("SPTA.Treeview", background=[("selected", LINHA_SELECIONADA)],
               foreground=[("selected", TEXTO)])
    estilo.configure("SPTA.Treeview.Heading", background=CABECALHO_TABELA, foreground=TEXTO,
                     font=_fontes["tabela_cabecalho"], relief="flat", bordercolor=BORDA,
                     lightcolor=CABECALHO_TABELA, darkcolor=BORDA, padding=(px(8), px(6)))
    estilo.map("SPTA.Treeview.Heading", background=[("active", CINZA_CLARO)])
