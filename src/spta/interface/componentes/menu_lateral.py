"""=================================================================================================
 *  SPTA | componentes/menu_lateral — menu vertical azul-marinho com botão hambúrguer
 *  Conteúdo  → botão ☰, "Menu" (fonte menor e mais leve), itens de navegação (com selo
 *              opcional) e versão no rodapé
 *  Ativo     → fundo azul e texto branco
 *  Hambúrguer → alterna aberto (ícone + texto) e recolhido (só ícones) num único passo:
 *              cada mudança de largura refaz o layout da página, então animar em vários
 *              passos deixava o menu lento
 *  Início    → recolhido (só ícones); o ☰ abre
 *  Submenu   → GrupoMenu: linha com seta que abre/fecha os itens filhos (recuados); o grupo
 *              abre sozinho quando um filho é selecionado. Recolhido, o título do grupo some
 *              e os filhos aparecem só como ícones.
 *  Seções    → SecaoMenu: título discreto em maiúsculas (aberto) ou linha fina (recolhido)
 *              separando Operação, Consultas e Sistema
 *  Estado    → ao_mudar_estado avisa quando o usuário abre/recolhe o menu ou um submenu
 *              (a janela salva nas preferências e restaura na próxima abertura)
 *  Teclado   → ☰, grupos e itens entram no Tab (anel branco no foco); ↑/↓ andam entre eles;
 *              Enter ou Espaço ativa
 *  Itens     → montar_itens(navegacao.DESTINOS): a estrutura vem de interface/navegacao
 *  Dica      → recolhido, o nome (e o atalho); aberto, o atalho e a descrição do item
 *  Estados   → normal, mouse em cima, ativo (fundo azul + barra), foco (anel) e desabilitado
 *              (texto apagado, sem clique e fora do Tab); cores do tema (claro/escuro)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from spta.interface import icones, navegacao, tema
from spta.interface.componentes.dica import associar_dica
from spta.interface.componentes.fundo_arredondado import FundoArredondado
from spta.interface.tema import px

LARGURA_MENU = 220
LARGURA_RECOLHIDO = 56
INICIA_ABERTO = False
TEXTO_TOPO = "Menu"
GLIFO_HAMBURGUER_TEXTO = "☰"  # sem a fonte de ícones do Windows


@dataclass(frozen=True)
class ItemMenu:
    chave: str
    texto: str
    icone: str
    etiqueta: str = ""  # ex.: "em breve"
    dica: str = ""      # nome + atalho + descrição (navegacao.dica)


@dataclass(frozen=True)
class GrupoMenu:
    """Item com submenu: não abre página; mostra/esconde os ``itens``."""

    chave: str
    texto: str
    icone: str
    itens: tuple[ItemMenu, ...]
    inicia_aberto: bool = True


@dataclass(frozen=True)
class SecaoMenu:
    """Título que separa grupos de itens (não é clicável)."""

    titulo: str


MARGEM_ITEM = 8  # entre a borda do menu e a "pílula" do item (cantos arredondados)
RECUO_ICONE = 16 - MARGEM_ITEM  # ícone na mesma posição de antes das margens
RECUO_SUBITEM = 20  # px a mais à esquerda dos itens de submenu (menu aberto)
X_GUIA_SUBITEM = 26  # linha vertical fina que liga os filhos ao grupo (menu aberto)
GLIFO_ABERTO, GLIFO_FECHADO = "▾", "▸"
ANEL_FOCO = 2


def _focavel(widget: tk.Misc, ao_ativar: Callable[[], None]) -> None:
    """Entra no Tab, mostra anel claro no foco e ativa com Enter/Espaço."""
    widget.configure(takefocus=1, highlightthickness=px(ANEL_FOCO),
                     highlightbackground=tema.AZUL_MARINHO, highlightcolor=tema.SOBRE_COR)
    for tecla in ("<Return>", "<space>"):
        widget.bind(tecla, lambda _e: (ao_ativar(), "break")[1])


class _LinhaGrupo(tk.Frame):
    """Título de um submenu: ícone, texto e seta (aberto/fechado)."""

    def __init__(self, master: tk.Misc, grupo: GrupoMenu, ao_clicar: Callable[[], None]) -> None:
        super().__init__(master, bg=tema.AZUL_MARINHO, height=px(38), cursor="hand2")
        self.pack_propagate(False)
        self._destaque = False  # algum filho está ativo
        tk.Frame(self, width=px(3), bg=tema.AZUL_MARINHO).pack(side="left", fill="y")
        self._icone = tk.Label(self, text=icones.glifo(grupo.icone) or grupo.texto[:1],
                               font=icones.fonte_icone(12), bg=tema.AZUL_MARINHO,
                               fg=tema.TEXTO_MENU, width=2)
        self._icone.pack(side="left", padx=(px(RECUO_ICONE - 3), px(8)))  # 3: faixa à esq.
        self._seta = tk.Label(self, text=GLIFO_ABERTO, font=tema.fonte("menu"),
                              bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU)
        self._seta.pack(side="right", padx=px(14))
        self._texto = tk.Label(self, text=grupo.texto, font=tema.fonte("menu"),
                               bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU, anchor="w")
        self._texto.pack(side="left", fill="x", expand=True)
        for parte in (self, self._icone, self._texto, self._seta):
            parte.bind("<Button-1>", lambda _e: ao_clicar())
            parte.bind("<Enter>", lambda _e: self._pintar(sobre=True))
            parte.bind("<Leave>", lambda _e: self._pintar(sobre=False))
        _focavel(self, ao_clicar)

    def definir_aberto(self, aberto: bool) -> None:
        self._seta.configure(text=GLIFO_ABERTO if aberto else GLIFO_FECHADO)

    def definir_destaque(self, destaque: bool) -> None:
        self._destaque = destaque
        self._pintar(sobre=False)

    def _pintar(self, sobre: bool) -> None:
        fundo = tema.AZUL_MARINHO_HOVER if sobre else tema.AZUL_MARINHO
        self.configure(highlightbackground=fundo)
        for parte in (self, self._icone, self._texto, self._seta):
            parte.configure(bg=fundo)
        cor = tema.SOBRE_COR if self._destaque else tema.TEXTO_MENU
        self._icone.configure(fg=cor)
        self._texto.configure(fg=cor, font=tema.fonte("texto_negrito" if self._destaque
                                                      else "menu"))


class _LinhaSecao(tk.Frame):
    """Aberto: título em maiúsculas; recolhido: só uma linha fina centralizada."""

    def __init__(self, master: tk.Misc, secao: SecaoMenu, primeira: bool) -> None:
        super().__init__(master, bg=tema.AZUL_MARINHO)
        self._topo = 4 if primeira else 14
        self._titulo = tk.Label(self, text=secao.titulo.upper(), bg=tema.AZUL_MARINHO,
                                fg=tema.TEXTO_MENU_FRACO, font=tema.fonte("pequeno_negrito"),
                                anchor="w")
        self._linha = tk.Frame(self, height=1, bg=tema.AZUL_MARINHO_ATIVO)
        self.mostrar_texto(True)

    def mostrar_texto(self, visivel: bool) -> None:
        if visivel:
            self._linha.pack_forget()
            self._titulo.pack(fill="x", padx=(px(19), px(12)), pady=(px(self._topo), px(4)))
        else:
            self._titulo.pack_forget()
            self._linha.pack(fill="x", padx=px(14), pady=(px(self._topo // 2 + 4), px(6)))


def _texto_dica(item: ItemMenu, recolhido: bool) -> str:
    """Recolhido: o nome (com atalho e descrição). Aberto: só se houver algo além do nome."""
    if recolhido:
        return item.dica or item.texto
    return item.dica if item.dica and item.dica != item.texto else ""


class _LinhaMenu(tk.Frame):
    def __init__(self, master: tk.Misc, item: ItemMenu, ao_clicar: Callable[[str], None],
                 recolhido: Callable[[], bool], subitem: bool = False) -> None:
        super().__init__(master, bg=tema.AZUL_MARINHO, height=px(38), cursor="hand2")
        self.pack_propagate(False)
        self._ativo = False
        self._subitem = subitem
        # sem pack: a pílula arredondada substitui a antiga faixa lateral (cobria o canto)
        self._indicador = tk.Frame(self, width=px(3), bg=tema.AZUL_MARINHO)
        self._icone = tk.Label(self, text=icones.glifo(item.icone) or item.texto[:1],
                               font=icones.fonte_icone(11 if subitem else 12),
                               bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU, width=2)
        self._icone.pack(side="left",
                         padx=(px(RECUO_ICONE + (RECUO_SUBITEM if subitem else 0)), px(8)))
        self._guia = (tk.Frame(self, width=max(1, px(1)), bg=tema.AZUL_MARINHO_ATIVO)
                      if subitem else None)
        self._texto = tk.Label(self, text=item.texto, font=tema.fonte("menu"),
                               bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU, anchor="w")
        self._texto.pack(side="left", fill="x", expand=True, padx=(0, px(MARGEM_ITEM)))
        _focavel(self, self._ativar)
        self._fundo = FundoArredondado(self, tema.AZUL_MARINHO, raio=tema.RAIO_GRANDE,
                                       fora=tema.AZUL_MARINHO, manter_anel=True)
        self._partes = [self, self._fundo.canvas, self._icone, self._texto]
        self._recolhido = recolhido
        self._ao_clicar, self._chave = ao_clicar, item.chave
        self._destaque = False  # etiqueta dinâmica (ex.: arquivos novos no monitoramento)
        self._etiqueta: tk.Label | None = None
        if item.etiqueta:
            self._criar_etiqueta(item.etiqueta)
            self._etiqueta.pack(side="right", padx=px(14))
        self._habilitado = True
        for parte in self._partes:
            self._ligar(parte)
            associar_dica(parte, lambda: _texto_dica(item, recolhido()))

    def _ativar(self) -> None:
        if self._habilitado:
            self._ao_clicar(self._chave)

    def habilitar(self, habilitado: bool) -> None:
        self._habilitado = habilitado
        self.configure(takefocus=1 if habilitado else 0,
                       cursor="hand2" if habilitado else "arrow")
        self._pintar(sobre=False)

    def _ligar(self, parte: tk.Misc) -> None:
        parte.bind("<Button-1>", lambda _e: self._ativar())
        parte.bind("<Enter>", lambda _e: self._pintar(sobre=True))
        parte.bind("<Leave>", lambda _e: self._pintar(sobre=False))

    def _criar_etiqueta(self, texto: str) -> None:
        self._etiqueta = tk.Label(self, text=texto, font=tema.fonte("badge"),
                                  bg=tema.AZUL_MARINHO_ATIVO, fg=tema.TEXTO_MENU,
                                  padx=px(6), pady=px(1))
        self._partes.append(self._etiqueta)

    def definir_etiqueta(self, texto: str) -> None:
        """Etiqueta em destaque (laranja); com o menu recolhido, o ícone fica laranja."""
        if self._etiqueta is None:
            if not texto:
                return
            self._criar_etiqueta(texto)
            self._ligar(self._etiqueta)
        self._destaque = bool(texto)
        self._etiqueta.configure(text=texto, bg=tema.LARANJA if texto else tema.AZUL_MARINHO_ATIVO,
                                 fg=tema.SOBRE_COR if texto else tema.TEXTO_MENU)
        self.mostrar_texto(not self._recolhido())
        self._pintar(sobre=False)

    def mostrar_texto(self, visivel: bool) -> None:
        if self._subitem:  # recolhido, o ícone do subitem fica alinhado aos demais
            recuo = RECUO_ICONE + (RECUO_SUBITEM if visivel else 0)
            self._icone.pack_configure(padx=(px(recuo), px(8)))
            if self._guia is not None and visivel:
                self._guia.place(x=px(X_GUIA_SUBITEM - MARGEM_ITEM), y=0, relheight=1)
            elif self._guia is not None:
                self._guia.place_forget()
        if visivel:
            if self._etiqueta is not None and self._etiqueta.cget("text"):
                self._etiqueta.pack(side="right", padx=px(14))
            self._texto.pack(side="left", fill="x", expand=True, padx=(0, px(MARGEM_ITEM)))
        else:
            self._texto.pack_forget()
            if self._etiqueta is not None:
                self._etiqueta.pack_forget()

    def definir_ativo(self, ativo: bool) -> None:
        self._ativo = ativo
        self._pintar(sobre=False)

    def _pintar(self, sobre: bool) -> None:
        sobre = sobre and self._habilitado
        if self._ativo:
            fundo, texto = tema.AZUL, tema.SOBRE_DESTAQUE
        else:
            fundo = tema.AZUL_MARINHO_HOVER if sobre else tema.AZUL_MARINHO
            texto = tema.TEXTO_MENU if self._habilitado else tema.TEXTO_MENU_DESABILITADO
        self.configure(highlightbackground=tema.AZUL_MARINHO)  # fora da pílula
        self._fundo.definir_preenchimento(fundo)
        for parte in (self, self._icone, self._texto, self._indicador):
            parte.configure(bg=fundo)
        self._icone.configure(fg=tema.SOBRE_DESTAQUE if self._ativo
                              else tema.LARANJA if self._destaque else texto)
        self._texto.configure(fg=texto, font=tema.fonte("texto_negrito" if self._ativo else "menu"))


class MenuLateral(tk.Frame):
    def __init__(self, master: tk.Misc, itens: list[ItemMenu | GrupoMenu | SecaoMenu],
                 ao_selecionar: Callable[[str], None], versao: str,
                 inicia_aberto: bool | None = None,
                 grupos_abertos: dict[str, bool] | None = None,
                 ao_mudar_estado: Callable[[], None] | None = None) -> None:
        super().__init__(master, bg=tema.AZUL_MARINHO, width=px(LARGURA_MENU))
        self.grid_propagate(False)
        self.pack_propagate(False)
        self._ao_selecionar = ao_selecionar
        self._ao_mudar_estado = ao_mudar_estado
        grupos_abertos = grupos_abertos or {}
        self._aberto = True  # montado aberto; recolhe logo abaixo se INICIA_ABERTO = False
        self._criar_topo()
        self._rotulo_menu = tk.Frame(self, height=px(14), bg=tema.AZUL_MARINHO)  # respiro
        self._rotulo_menu.pack(fill="x")
        self._separador_itens = tk.Frame(self, height=px(14), bg=tema.AZUL_MARINHO)
        self._linhas: dict[str, _LinhaMenu] = {}
        self._grupos: dict[str, _LinhaGrupo] = {}
        self._grupo_aberto: dict[str, bool] = {}
        self._grupo_do_item: dict[str, str] = {}
        self._ordem: list[tuple[str, str, tk.Frame]] = []  # (tipo, chave do grupo, linha)
        self._secoes: list[_LinhaSecao] = []
        for item in itens:
            if isinstance(item, SecaoMenu):
                secao = _LinhaSecao(self, item, primeira=not self._secoes)
                self._secoes.append(secao)
                self._ordem.append(("secao", "", secao))
            elif isinstance(item, GrupoMenu):
                cabecalho = _LinhaGrupo(self, item, lambda g=item.chave: self.alternar_grupo(g))
                self._grupos[item.chave] = cabecalho
                aberto = bool(grupos_abertos.get(item.chave, item.inicia_aberto))
                self._grupo_aberto[item.chave] = aberto
                cabecalho.definir_aberto(aberto)
                self._ordem.append(("grupo", item.chave, cabecalho))
                for filho in item.itens:
                    linha = _LinhaMenu(self, filho, self.selecionar, self._esta_recolhido,
                                       subitem=True)
                    self._linhas[filho.chave] = linha
                    self._grupo_do_item[filho.chave] = item.chave
                    self._ordem.append(("filho", item.chave, linha))
            else:
                linha = _LinhaMenu(self, item, self.selecionar, self._esta_recolhido)
                self._linhas[item.chave] = linha
                self._ordem.append(("item", "", linha))
        self._empacotar_itens()
        self._ligar_setas()
        self._versao = tk.Label(self, text=f"SPTA v{versao}", font=tema.fonte("pequeno"),
                                bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU_FRACO, anchor="w")
        self._versao.pack(side="bottom", fill="x", padx=px(18), pady=px(12))
        self._linha_rodape = tk.Frame(self, height=1, bg=tema.AZUL_MARINHO_ATIVO)
        self._linha_rodape.pack(side="bottom", fill="x")
        if not (INICIA_ABERTO if inicia_aberto is None else inicia_aberto):
            self._aberto = False
            self._mostrar_textos(False)
            self.configure(width=px(LARGURA_RECOLHIDO))

    # ------------------------------------------------------------------ montagem
    def _criar_topo(self) -> None:
        topo = tk.Frame(self, bg=tema.AZUL_MARINHO)
        topo.pack(fill="x", padx=(px(8), px(12)), pady=(px(12), 0))
        self.botao_hamburguer = tk.Label(
            topo, text=icones.glifo("menu") or GLIFO_HAMBURGUER_TEXTO,
            font=icones.fonte_icone(14) if icones.disponivel() else tema.fonte("marca"),
            bg=tema.AZUL_MARINHO, fg=tema.SOBRE_COR, width=2, cursor="hand2", pady=px(6))
        self.botao_hamburguer.pack(side="left")
        self.botao_hamburguer.bind("<Button-1>", lambda _e: self.alternar())
        _focavel(self.botao_hamburguer, self.alternar)
        self.botao_hamburguer.bind(
            "<Enter>", lambda _e: self.botao_hamburguer.configure(bg=tema.AZUL_MARINHO_HOVER))
        self.botao_hamburguer.bind(
            "<Leave>", lambda _e: self.botao_hamburguer.configure(bg=tema.AZUL_MARINHO))
        associar_dica(self.botao_hamburguer,
                      lambda: "Recolher menu" if self._aberto else "Abrir menu")

        self._marca = tk.Label(topo, text=TEXTO_TOPO, font=tema.fonte("marca_menu"),
                               bg=tema.AZUL_MARINHO, fg=tema.SOBRE_COR, anchor="w")
        self._marca.pack(side="left", padx=(px(6), 0))

    def definir_etiqueta(self, chave: str, texto: str) -> None:
        self._linhas[chave].definir_etiqueta(texto)

    def habilitar(self, chave: str, habilitado: bool) -> None:
        self._linhas[chave].habilitar(habilitado)

    # ------------------------------------------------------------------ teclado
    def _focaveis(self) -> list[tk.Misc]:
        """Na ordem da tela: ☰, títulos de grupo e itens visíveis e habilitados."""
        linhas = [linha for tipo, _g, linha in self._ordem
                  if tipo != "secao" and linha.winfo_manager()
                  and str(linha.cget("takefocus")) not in ("0", "")]
        return [self.botao_hamburguer, *linhas]

    def _ligar_setas(self) -> None:
        for widget in [self.botao_hamburguer] + [ln for t, _g, ln in self._ordem if t != "secao"]:
            widget.bind("<Down>", lambda _e, w=widget: self._mover_foco(w, 1))
            widget.bind("<Up>", lambda _e, w=widget: self._mover_foco(w, -1))

    def _mover_foco(self, atual: tk.Misc, passo: int) -> str:
        focaveis = self._focaveis()
        if atual in focaveis:
            focaveis[(focaveis.index(atual) + passo) % len(focaveis)].focus_set()
        return "break"

    # ------------------------------------------------------------------ submenu
    def _empacotar_itens(self) -> None:
        """(Re)coloca as linhas na ordem: títulos de grupo só com o menu aberto; filhos só
        com o grupo aberto (ou sempre, com o menu recolhido: viram ícones)."""
        for _tipo, _grupo, linha in self._ordem:
            linha.pack_forget()
        ancora = self._linha_rodape if hasattr(self, "_linha_rodape") else None
        for tipo, grupo, linha in self._ordem:
            if tipo == "grupo" and not self._aberto:
                continue
            if tipo == "filho" and self._aberto and not self._grupo_aberto[grupo]:
                continue
            margem = {"padx": px(MARGEM_ITEM), "pady": px(1)} if tipo != "secao" else {}
            if ancora is not None:
                linha.pack(fill="x", before=ancora, **margem)
            else:
                linha.pack(fill="x", **margem)

    def _primeira_linha(self) -> tk.Frame:
        return next(linha for _t, _g, linha in self._ordem if linha.winfo_manager())

    def alternar_grupo(self, chave: str) -> None:
        self.definir_grupo_aberto(chave, not self._grupo_aberto[chave])
        self._avisar_estado()

    @property
    def grupos_abertos(self) -> dict[str, bool]:
        return dict(self._grupo_aberto)

    def _avisar_estado(self) -> None:
        if self._ao_mudar_estado:
            self._ao_mudar_estado()

    def definir_grupo_aberto(self, chave: str, aberto: bool) -> None:
        self._grupo_aberto[chave] = aberto
        self._grupos[chave].definir_aberto(aberto)
        self._empacotar_itens()

    def grupo_aberto(self, chave: str) -> bool:
        return self._grupo_aberto[chave]

    # ------------------------------------------------------------------ navegação
    def selecionar(self, chave: str) -> None:
        for nome, linha in self._linhas.items():
            linha.definir_ativo(nome == chave)
        grupo_ativo = self._grupo_do_item.get(chave, "")
        for nome, cabecalho in self._grupos.items():
            cabecalho.definir_destaque(nome == grupo_ativo)
        if grupo_ativo and not self._grupo_aberto[grupo_ativo]:
            self.definir_grupo_aberto(grupo_ativo, True)
        self._ao_selecionar(chave)

    # ------------------------------------------------------------------ hambúrguer
    @property
    def aberto(self) -> bool:
        return self._aberto

    def _esta_recolhido(self) -> bool:
        return not self._aberto

    def definir_aberto(self, aberto: bool) -> None:
        """Abre ou recolhe num único passo (um só recálculo do layout da página)."""
        self._aberto = aberto
        if not aberto:
            self._mostrar_textos(False)  # some antes de encolher, para não quebrar o texto
        self.configure(width=px(LARGURA_MENU if aberto else LARGURA_RECOLHIDO))
        if aberto:
            self._mostrar_textos(True)  # o texto volta só com o menu já aberto

    def alternar(self) -> None:
        """Ação do usuário (☰ ou Ctrl+M): muda e avisa para salvar."""
        self.definir_aberto(not self._aberto)
        self._avisar_estado()

    def abrir(self) -> None:
        self.definir_aberto(True)

    def recolher(self) -> None:
        self.definir_aberto(False)

    def _mostrar_textos(self, visivel: bool) -> None:
        for linha in self._linhas.values():
            linha.mostrar_texto(visivel)
        for secao in self._secoes:
            secao.mostrar_texto(visivel)
        self._empacotar_itens()  # títulos de grupo aparecem/somem com o texto
        if visivel:
            self._separador_itens.pack_forget()
            self._marca.pack(side="left", padx=(px(6), 0))
            self._rotulo_menu.pack(fill="x", before=self._primeira_linha())
            self._versao.pack(side="bottom", fill="x", padx=px(18), pady=px(12),
                              before=self._linha_rodape)
        else:
            self._marca.pack_forget()
            self._rotulo_menu.pack_forget()
            self._versao.pack_forget()
            # mantém os ícones na mesma altura de quando o menu está aberto
            self._separador_itens.pack(fill="x", before=self._primeira_linha())

def montar_itens(destinos: tuple[navegacao.Destino, ...] = navegacao.DESTINOS
                 ) -> list[ItemMenu | GrupoMenu | SecaoMenu]:
    """Seções, itens e (se um destino tiver subitens) submenus, na ordem de ``destinos``."""
    def item(destino: navegacao.Destino) -> ItemMenu:
        return ItemMenu(destino.chave, destino.rotulo, destino.icone,
                        dica=navegacao.dica(destino))

    itens: list[ItemMenu | GrupoMenu | SecaoMenu] = []
    secao_atual = None
    for destino in destinos:
        if destino.secao != secao_atual:
            secao_atual = destino.secao
            itens.append(SecaoMenu(destino.secao))
        if destino.subitens:
            itens.append(GrupoMenu(destino.chave, destino.rotulo, destino.icone,
                                   tuple(item(filho) for filho in destino.subitens)))
        else:
            itens.append(item(destino))
    return itens
