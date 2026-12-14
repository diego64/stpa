"""=================================================================================================
 *  SPTA | interface/tema — identidade visual: cores, fontes, escala de DPI e estilos ttk
 *  Temas   → CLARO (padrão) e ESCURO; aplicar_tema() troca as cores deste módulo
 *  Uso     → sempre ler tema.COR na hora de desenhar (nunca guardar o valor em constante
 *            de módulo ou valor padrão de parâmetro), para acompanhar a troca de tema
 *  BRANCO  → cor de SUPERFÍCIE (cartões, campos, tabela): fica escura no tema escuro
 *  SOBRE_COR → texto/ícone sobre fundo escuro (menu grafite, dica): sempre claro
 *  SOBRE_DESTAQUE → texto/ícone sobre o verde-limão (botão principal, item ativo, seleção):
 *            grafite (branco sobre verde-limão não tem contraste)
 *  Paleta  → 60/30/10: grafite #17171B (AZUL_MARINHO*: menu, cabeçalho, barra de status),
 *            off-white #F2F3EE / #FFFFFF (FUNDO, BRANCO) e verde-limão #B8F52A (AZUL*) só
 *            nos destaques; ver IDENTIDADE
 *  AZUL x AZUL_FORTE x AZUL_TEXTO → AZUL é preenchimento verde-limão (botão, item ativo,
 *            progresso); AZUL_FORTE é contorno/foco/linha oliva (>= 3:1 sobre o branco);
 *            AZUL_TEXTO é texto ou ícone oliva sobre superfície clara (>= 4.5:1)
 *  Raios   → RAIO_PEQUENO/MEDIO/GRANDE/CARTAO: cantos arredondados de chips, botões, campos
 *            e cartões; molduras retas viram FundoArredondado (componentes/fundo_arredondado)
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
# Identidade 60/30/10: grafite (estrutura: menu, cabeçalho, barra de status), off-white
# (conteúdo) e verde-limão (só destaques). Os nomes AZUL*/AZUL_MARINHO* foram mantidos para
# não renomear componentes: AZUL_MARINHO* = grafite; AZUL* = verde-limão.
# Nos dois temas: *_CLARO = fundo suave de selo; *_ESCURO = texto sobre esse fundo.
CLARO, ESCURO = "claro", "escuro"
PALETAS: dict[str, dict[str, str]] = {
    CLARO: {
        # menu lateral, cabeçalho e barra de status: GRAFITE (60%)
        "AZUL_MARINHO": "#17171B", "AZUL_MARINHO_HOVER": "#24252A",
        "AZUL_MARINHO_ATIVO": "#2E2F35", "TEXTO_MENU": "#C9CBC4", "TEXTO_MENU_FRACO": "#8E9188",
        "SOBRE_COR": "#FFFFFF", "TEXTO_MENU_DESABILITADO": "#4A4C52",
        # destaque: VERDE-LIMÃO (10%) — botão principal, item ativo, etapa atual, progresso
        "AZUL": "#B8F52A", "AZUL_HOVER": "#D5FF55", "AZUL_DESABILITADO": "#E3EDC8",
        "SOBRE_DESTAQUE": "#17171B", "AZUL_FORTE": "#5E8200", "AZUL_CLARO": "#EEF9D0",
        "AZUL_ESCURO": "#3D5600", "AZUL_TEXTO": "#4A6A00", "VERDE": "#3F6A00",
        "VERDE_CLARO": "#E9F6CC", "VERDE_ESCURO": "#355A00", "LARANJA": "#A35700",
        "LARANJA_CLARO": "#FDF1DC", "LARANJA_ESCURO": "#8A4B04", "VERMELHO": "#C8281C",
        "VERMELHO_CLARO": "#FCEBEA", "VERMELHO_ESCURO": "#8F1D14", "CINZA": "#5F625A",
        "CINZA_CLARO": "#ECEDE7",
        # conteúdo: OFF-WHITE (30%) — fundo, cartões, campos e tabelas
        "FUNDO": "#F2F3EE", "BRANCO": "#FFFFFF", "BORDA": "#D8DAD2", "BORDA_FORTE": "#C4C7BD",
        "BORDA_CONTROLE": "#80837A", "TEXTO": "#202124", "TEXTO_SECUNDARIO": "#686B62",
        "TEXTO_PLACEHOLDER": "#686B62", "TEXTO_DESABILITADO": "#A9ABA3",
        "CABECALHO_TABELA": "#ECEDE7", "LINHA_ALTERNADA": "#FFFFFF",
        "LINHA_DIVISORIA": "#E6E7E0", "LINHA_HOVER": "#F6FBE6", "LINHA_SELECIONADA": "#E4F6B0",
        "FUNDO_DICA": "#17171B", "BARRA_ROLAGEM": "#C4C7BD", "BARRA_ROLAGEM_ATIVA": "#A3A69C",
        # estados sobre o grafite (barra de status): claros, >= 4.5:1 sobre AZUL_MARINHO
        "SUCESSO_SOBRE_GRAFITE": "#B8F52A", "AVISO_SOBRE_GRAFITE": "#F2B45A",
        "ERRO_SOBRE_GRAFITE": "#FF8A80",
        # partes do nome do PDF (prévia e padrão): texto sobre fundo próprio
        "PARTE_EMPRESA": "#1F5FBF", "PARTE_EMPRESA_FUNDO": "#E8F0FC",
        "PARTE_CONTRATO": "#6B3FA0", "PARTE_CONTRATO_FUNDO": "#F1EAFB",
        "PARTE_MEDICAO": "#4A6A00", "PARTE_MEDICAO_FUNDO": "#EEF9D0", "PARTE_NF": "#9A3412",
        "PARTE_NF_FUNDO": "#FCEDE4",
    },
    ESCURO: {
        "AZUL_MARINHO": "#111114", "AZUL_MARINHO_HOVER": "#1E1F23",
        "AZUL_MARINHO_ATIVO": "#2A2B30", "TEXTO_MENU": "#C9CBC4", "TEXTO_MENU_FRACO": "#8E9188",
        "SOBRE_COR": "#FFFFFF", "TEXTO_MENU_DESABILITADO": "#45474D", "AZUL": "#B8F52A",
        "AZUL_HOVER": "#D5FF55", "AZUL_DESABILITADO": "#3A4420", "SOBRE_DESTAQUE": "#17171B",
        "AZUL_FORTE": "#B8F52A", "AZUL_CLARO": "#2E3A12", "AZUL_ESCURO": "#D5FF55",
        "AZUL_TEXTO": "#C6F75A", "VERDE": "#B8F52A", "VERDE_CLARO": "#2B3613",
        "VERDE_ESCURO": "#D5FF55", "LARANJA": "#E39A3B", "LARANJA_CLARO": "#3A2A12",
        "LARANJA_ESCURO": "#F2C07A", "VERMELHO": "#F2736A", "VERMELHO_CLARO": "#3F1F1D",
        "VERMELHO_ESCURO": "#F6A49D", "CINZA": "#A6A99F", "CINZA_CLARO": "#2C2D32",
        "FUNDO": "#17171B", "BRANCO": "#24252A", "BORDA": "#35363C", "BORDA_FORTE": "#45474D",
        "BORDA_CONTROLE": "#7C7F76", "TEXTO": "#F2F3EE", "TEXTO_SECUNDARIO": "#AEB1A7",
        "TEXTO_PLACEHOLDER": "#9A9D93", "TEXTO_DESABILITADO": "#5C5E57",
        "CABECALHO_TABELA": "#2C2D32", "LINHA_ALTERNADA": "#24252A",
        "LINHA_DIVISORIA": "#303136", "LINHA_HOVER": "#2C3120", "LINHA_SELECIONADA": "#3A4718",
        "FUNDO_DICA": "#2E2F35", "BARRA_ROLAGEM": "#45474D", "BARRA_ROLAGEM_ATIVA": "#5A5C63",
        "SUCESSO_SOBRE_GRAFITE": "#B8F52A", "AVISO_SOBRE_GRAFITE": "#F2B45A",
        "ERRO_SOBRE_GRAFITE": "#FF8A80",
        "PARTE_EMPRESA": "#8FBDF7", "PARTE_EMPRESA_FUNDO": "#1B2D45",
        "PARTE_CONTRATO": "#C9AEF2", "PARTE_CONTRATO_FUNDO": "#2A2140",
        "PARTE_MEDICAO": "#C6F75A", "PARTE_MEDICAO_FUNDO": "#2B3613", "PARTE_NF": "#F5AA85",
        "PARTE_NF_FUNDO": "#3A2218",
    },
}

# Variáveis globais da identidade visual (as --color-* do guia de estilo). text-secondary
# #75786F fica só como referência: sobre o off-white dá 4.0:1, então o texto pequeno usa
# TEXTO_SECUNDARIO (#686B62, mesmo tom, >= 4.5:1).
IDENTIDADE = {
    "graphite": "#17171B", "graphite-secondary": "#24252A", "background": "#F2F3EE",
    "surface": "#FFFFFF", "lime": "#B8F52A", "lime-light": "#D5FF55",
    "text-primary": "#202124", "text-secondary": "#75786F", "border": "#D8DAD2",
}

# Valores iniciais (tema claro); aplicar_tema() reescreve todos.
AZUL_MARINHO = "#17171B"
AZUL_MARINHO_HOVER = "#24252A"
AZUL_MARINHO_ATIVO = "#2E2F35"
TEXTO_MENU = "#C9CBC4"
TEXTO_MENU_FRACO = "#8E9188"
SOBRE_COR = "#FFFFFF"
TEXTO_MENU_DESABILITADO = "#4A4C52"
AZUL = "#B8F52A"
AZUL_HOVER = "#D5FF55"
AZUL_DESABILITADO = "#E3EDC8"
SOBRE_DESTAQUE = "#17171B"
AZUL_FORTE = "#5E8200"
AZUL_CLARO = "#EEF9D0"
AZUL_ESCURO = "#3D5600"
AZUL_TEXTO = "#4A6A00"
VERDE = "#3F6A00"
VERDE_CLARO = "#E9F6CC"
VERDE_ESCURO = "#355A00"
LARANJA = "#A35700"
LARANJA_CLARO = "#FDF1DC"
LARANJA_ESCURO = "#8A4B04"
VERMELHO = "#C8281C"
VERMELHO_CLARO = "#FCEBEA"
VERMELHO_ESCURO = "#8F1D14"
CINZA = "#5F625A"
CINZA_CLARO = "#ECEDE7"
FUNDO = "#F2F3EE"
BRANCO = "#FFFFFF"
BORDA = "#D8DAD2"
BORDA_FORTE = "#C4C7BD"
BORDA_CONTROLE = "#80837A"
TEXTO = "#202124"
TEXTO_SECUNDARIO = "#686B62"
TEXTO_PLACEHOLDER = "#686B62"
TEXTO_DESABILITADO = "#A9ABA3"
CABECALHO_TABELA = "#ECEDE7"
LINHA_ALTERNADA = "#FFFFFF"
LINHA_DIVISORIA = "#E6E7E0"
LINHA_HOVER = "#F6FBE6"
LINHA_SELECIONADA = "#E4F6B0"
FUNDO_DICA = "#17171B"
BARRA_ROLAGEM = "#C4C7BD"
BARRA_ROLAGEM_ATIVA = "#A3A69C"
SUCESSO_SOBRE_GRAFITE = "#B8F52A"
AVISO_SOBRE_GRAFITE = "#F2B45A"
ERRO_SOBRE_GRAFITE = "#FF8A80"
PARTE_EMPRESA = "#1F5FBF"
PARTE_EMPRESA_FUNDO = "#E8F0FC"
PARTE_CONTRATO = "#6B3FA0"
PARTE_CONTRATO_FUNDO = "#F1EAFB"
PARTE_MEDICAO = "#4A6A00"
PARTE_MEDICAO_FUNDO = "#EEF9D0"
PARTE_NF = "#9A3412"
PARTE_NF_FUNDO = "#FCEDE4"

# --- medidas (design tokens) ---------------------------------------------- #
# Em pixels base (100%); use sempre px() na hora de aplicar. Componentes novos e revisados
# leem daqui em vez de guardar números próprios.
ESPACO_XXS, ESPACO_XS, ESPACO_SM, ESPACO_MD, ESPACO_LG, ESPACO_XL = 2, 4, 8, 12, 16, 24
ESPACO_BLOCO = 20             # entre blocos de uma página (faixa de 16 a 24 px)
ESPACO_ENTRE_CONTROLES = 6    # botões/campos lado a lado numa mesma barra
RAIO_PEQUENO, RAIO_MEDIO, RAIO_GRANDE, RAIO_CARTAO = 4, 6, 8, 10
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
