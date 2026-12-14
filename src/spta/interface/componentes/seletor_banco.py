"""=================================================================================================
 *  SPTA | componentes/seletor_banco — escolha do banco (um por vez)
 *  Cada botão  → selo do banco (logo ou iniciais na cor do banco) + nome
 *  Selecionado → fundo verde-limão, borda oliva grossa, nome em negrito e check grafite
 *                (o estado não depende só da cor: negrito + check)
 *  Demais      → fundo branco, borda cinza; sob o mouse, fundo limão suave e borda oliva
 *  Foco        → borda azul grossa sem preenchimento (Tab); setas trocam; Enter/Espaço
 *                selecionam
 *  Muitos      → até identidade_bancos.LIMITE_VISIVEIS na linha; os demais ficam no botão
 *                "Mais bancos (N)", que abre uma lista com busca por nome, código ou COMPE
 *  Layout      → em janelas estreitas os botões quebram para a linha de baixo
 *  Obs: só exibe e informa a escolha; quem decide o que fazer é ao_mudar(codigo).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk

from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.componentes.dica import associar_dica
from spta.interface.identidade_bancos import FichaBanco, bancos_visiveis, filtrar_fichas
from spta.interface.tema import px

ALTURA, ESPACO, MARGEM, SELO, CHECK = 34, 8, 8, 20, 16
TEXTO_SEM_FORMATO = "Formato do arquivo ainda não cadastrado"


def dica_do_banco(ficha: FichaBanco) -> str:
    layouts = ", ".join(ficha.layouts) if ficha.tem_formato else TEXTO_SEM_FORMATO
    return f"{ficha.nome}\nCOMPE {ficha.compe}  •  {layouts}"


def desenhar_selo(canvas: tk.Canvas, x: float, centro_y: float, ficha: FichaBanco,
                  imagens: dict[str, tk.PhotoImage]) -> None:
    """Logo (se houver) ou círculo na cor do banco com as iniciais."""
    lado = px(SELO)
    if ficha.logo is not None:
        try:
            chave = str(ficha.logo)
            if chave not in imagens:
                imagens[chave] = tk.PhotoImage(master=canvas, file=chave)
            canvas.create_image(x + lado / 2, centro_y, image=imagens[chave])
            return
        except tk.TclError:  # arquivo inválido: volta para as iniciais
            pass
    canvas.create_oval(x, centro_y - lado / 2, x + lado, centro_y + lado / 2, fill=ficha.cor,
                       outline=ficha.cor)
    canvas.create_text(x + lado / 2, centro_y, text=ficha.iniciais, fill=ficha.cor_texto,
                       font=tema.fonte("badge"))


def desenhar_check(canvas: tk.Canvas, x: float, centro_y: float, cor: str,
                   cor_marca: str | None = None) -> None:
    lado = px(CHECK)
    canvas.create_oval(x, centro_y - lado / 2, x + lado, centro_y + lado / 2, fill=cor,
                       outline=cor)
    canvas.create_line(x + lado * .27, centro_y + lado * .02, x + lado * .44, centro_y + lado * .19,
                       x + lado * .74, centro_y - lado * .17,
                       fill=cor_marca or tema.SOBRE_DESTAQUE,
                       width=max(2, px(1.6)), capstyle="round", joinstyle="round")


class _BotaoBanco(tk.Canvas):
    def __init__(self, master: tk.Misc, ficha: FichaBanco, ao_clicar: Callable[[str], None],
                 fundo_externo: str) -> None:
        super().__init__(master, bg=fundo_externo, highlightthickness=0, bd=0,
                         height=px(ALTURA), takefocus=1, cursor="hand2")
        self.ficha = ficha
        self._ao_clicar = ao_clicar
        self._imagens: dict[str, tk.PhotoImage] = {}
        self.selecionado = self._sobre = self._foco = False
        self.habilitado = True
        self.configure(width=self._largura())
        for evento, acao in (("<Enter>", lambda _e: self._marcar("_sobre", True)),
                             ("<Leave>", lambda _e: self._marcar("_sobre", False)),
                             ("<FocusIn>", lambda _e: self._marcar("_foco", True)),
                             ("<FocusOut>", lambda _e: self._marcar("_foco", False)),
                             ("<ButtonRelease-1>", lambda _e: self.invocar()),
                             ("<Return>", lambda _e: self.invocar()),
                             ("<space>", lambda _e: self.invocar())):
            self.bind(evento, acao)
        associar_dica(self, lambda: dica_do_banco(ficha))

    def _largura(self) -> int:
        # mede em negrito e reserva o check: o botão não muda de tamanho ao ser selecionado
        return (2 * px(MARGEM) + px(SELO) + px(ESPACO) + px(10) + px(CHECK)
                + tema.fonte("texto_negrito").measure(self.ficha.nome))

    def invocar(self) -> None:
        if self.habilitado:
            self._ao_clicar(self.ficha.codigo)

    def _marcar(self, atributo: str, valor: bool) -> None:
        setattr(self, atributo, valor)
        self.desenhar()

    def desenhar(self) -> None:
        largura, altura = int(self.cget("width")), int(self.cget("height"))
        grossa = px(tema.ESPESSURA_FOCO)
        if self.selecionado:
            fundo = tema.AZUL if self.habilitado else tema.CINZA_CLARO
            borda = tema.AZUL_FORTE if self.habilitado else tema.BORDA
            espessura, cor_texto, fonte = grossa, tema.SOBRE_DESTAQUE, "texto_negrito"
            if self._foco:
                borda = tema.AZUL_ESCURO
        else:
            sobre = self._sobre and self.habilitado
            fundo = tema.AZUL_CLARO if sobre else tema.BRANCO
            borda, espessura = ((tema.AZUL_FORTE, grossa) if self._foco else
                                (tema.AZUL_FORTE if sobre else tema.BORDA_CONTROLE, 1))
            cor_texto, fonte = tema.TEXTO, "texto"
        if not self.habilitado:
            cor_texto = tema.TEXTO_DESABILITADO
        self.configure(cursor="hand2" if self.habilitado else "")
        self.delete("all")
        meia = espessura / 2
        retangulo_arredondado(self, meia + 0.5, meia + 0.5, largura - meia - 0.5,
                              altura - meia - 0.5, px(tema.RAIO_GRANDE), fill=fundo,
                              outline=borda, width=espessura)
        x, cy = px(MARGEM), altura / 2
        desenhar_selo(self, x, cy, self.ficha, self._imagens)
        x += px(SELO) + px(ESPACO)
        self.create_text(x, cy, text=self.ficha.nome, anchor="w", fill=cor_texto,
                         font=tema.fonte(fonte))
        if self.selecionado:
            desenhar_check(self, largura - px(MARGEM) - px(CHECK), cy,
                           tema.SOBRE_DESTAQUE if self.habilitado else tema.TEXTO_DESABILITADO,
                           cor_marca=tema.AZUL if self.habilitado else tema.CINZA_CLARO)


class SeletorBanco(tk.Frame):
    def __init__(self, master: tk.Misc, fichas: Sequence[FichaBanco], selecionado: str,
                 ao_mudar: Callable[[str], None], fundo: str | None = None) -> None:
        fundo = fundo or tema.BRANCO
        super().__init__(master, bg=fundo)
        self._fichas = list(fichas)
        self._ao_mudar = ao_mudar
        self._botoes = {f.codigo: _BotaoBanco(self, f, self._clicar, fundo) for f in fichas}
        self._mais = Botao(self, "Mais bancos", self.abrir_lista, icone="pesquisa",
                           fundo_externo=fundo, altura=ALTURA)
        associar_dica(self._mais, "Ver todos os bancos e pesquisar por nome, código ou COMPE")
        self._popup: _ListaBancos | None = None
        self._visiveis: list[str] = []
        self._habilitado = True
        self._largura_organizada = -1
        self._selecionado = selecionado
        self.bind("<Configure>", lambda e: self._organizar(e.width))
        self.selecionar(selecionado)

    @property
    def selecionado(self) -> str:
        return self._selecionado

    @property
    def visiveis(self) -> list[str]:
        return list(self._visiveis)

    def selecionar(self, codigo: str) -> None:
        """Muda o destaque sem avisar ao_mudar (uso programático)."""
        self._selecionado = codigo
        for botao in self._botoes.values():
            botao.selecionado = botao.ficha.codigo == codigo
            botao.desenhar()
        visiveis, ocultos = bancos_visiveis(list(self._botoes), codigo)
        if visiveis != self._visiveis:
            self._visiveis = visiveis
            self._mais.definir_texto(f"Mais bancos ({len(ocultos)})")
            self._largura_organizada = -1
            self._organizar(self.winfo_width() if self.winfo_ismapped() else 10 ** 6)

    def habilitar(self, ativo: bool) -> None:
        self._habilitado = ativo
        for botao in self._botoes.values():
            botao.habilitado = ativo
            botao.desenhar()
        self._mais.habilitar(ativo)

    def botao(self, codigo: str) -> tk.Canvas:
        return self._botoes[codigo]

    def _itens_da_linha(self) -> list[tk.Widget]:
        itens: list[tk.Widget] = [self._botoes[c] for c in self._visiveis]
        if len(self._visiveis) < len(self._botoes):
            itens.append(self._mais)
        return itens

    def _organizar(self, largura_disponivel: int) -> None:
        """Botões lado a lado; o que não couber vai para a linha seguinte."""
        if largura_disponivel <= 1 or largura_disponivel == self._largura_organizada:
            return
        self._largura_organizada = largura_disponivel
        for widget in [*self._botoes.values(), self._mais]:
            widget.grid_forget()
        linha = coluna = usado = 0
        for widget in self._itens_da_linha():
            largura = int(widget.cget("width"))
            if coluna and usado + px(ESPACO) + largura > largura_disponivel:
                linha, coluna, usado = linha + 1, 0, 0
            widget.grid(row=linha, column=coluna, sticky="w",
                        padx=(0 if coluna == 0 else px(ESPACO), 0),
                        pady=(0 if linha == 0 else px(ESPACO), 0))
            usado += (px(ESPACO) if coluna else 0) + largura
            coluna += 1
        for indice, codigo in enumerate(self._visiveis):
            self._botoes[codigo].bind("<Left>", lambda _e, i=indice: self._mover(i, -1))
            self._botoes[codigo].bind("<Right>", lambda _e, i=indice: self._mover(i, +1))

    def _clicar(self, codigo: str) -> None:
        if codigo == self._selecionado:
            return
        self.selecionar(codigo)
        self._ao_mudar(codigo)

    def _mover(self, indice: int, passo: int) -> str:
        destino = self._botoes[self._visiveis[(indice + passo) % len(self._visiveis)]]
        destino.focus_set()
        destino.invocar()
        return "break"

    # --- "Mais bancos" ------------------------------------------------------ #
    def abrir_lista(self) -> None:
        if not self._habilitado:
            return
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.fechar()
            return
        self._popup = _ListaBancos(self, self._mais, self._fichas, self._selecionado,
                                   self._escolher_da_lista)

    def _escolher_da_lista(self, codigo: str) -> None:
        self._clicar(codigo)
        self._botoes[codigo].focus_set()


class _ListaBancos(tk.Toplevel):
    """Lista suspensa com busca. Enter/duplo clique escolhem; Esc ou clique fora fecham."""

    def __init__(self, master: tk.Misc, ancora: tk.Widget, fichas: list[FichaBanco],
                 selecionado: str, ao_escolher: Callable[[str], None]) -> None:
        super().__init__(master, bg=tema.BORDA_FORTE)
        self.wm_overrideredirect(True)  # sem "transient" (ver painel_filtros)
        self.attributes("-topmost", True)
        self._fichas, self._ao_escolher = fichas, ao_escolher
        self._resultado: list[FichaBanco] = []
        corpo = tk.Frame(self, bg=tema.BRANCO, padx=px(tema.ESPACO_MD), pady=px(tema.ESPACO_MD))
        corpo.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Label(corpo, text="Pesquisar banco (nome, código ou COMPE):", bg=tema.BRANCO,
                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"), anchor="w").pack(fill="x")
        self._termo = tk.StringVar()
        campo = ttk.Entry(corpo, textvariable=self._termo, style="SPTA.TEntry",
                          font=tema.fonte("texto"), width=34)
        campo.pack(fill="x", pady=(px(tema.ESPACO_XS), px(tema.ESPACO_SM)))
        self._lista = tk.Listbox(corpo, height=8, width=46, activestyle="none",
                                 exportselection=False,
                                 bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("texto"),
                                 selectbackground=tema.AZUL, selectforeground=tema.SOBRE_DESTAQUE,
                                 highlightthickness=1, highlightbackground=tema.BORDA_CONTROLE,
                                 highlightcolor=tema.AZUL_FORTE, relief="flat", bd=0)
        self._lista.pack(fill="both", expand=True)
        self._vazio = tk.Label(corpo, text="Nenhum banco encontrado.", bg=tema.BRANCO,
                               fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"))
        self._termo.trace_add("write", lambda *_: self._filtrar())
        self._filtrar(selecionado)

        campo.bind("<Down>", lambda _e: self._mover(+1))
        campo.bind("<Up>", lambda _e: self._mover(-1))
        for widget in (campo, self._lista):
            widget.bind("<Return>", lambda _e: self._escolher())
        self._lista.bind("<Double-Button-1>", lambda _e: self._escolher())
        self.bind("<Escape>", lambda _e: self.fechar())
        self.bind("<Button-1>", self._clique_fora, add="+")

        self.update_idletasks()
        # alinhada à esquerda do botão, sem sair da tela
        x = min(ancora.winfo_rootx(), self.winfo_screenwidth() - self.winfo_reqwidth() - px(8))
        self.geometry(f"+{max(0, x)}+{ancora.winfo_rooty() + ancora.winfo_height() + px(6)}")
        campo.focus_set()
        self.grab_set()  # cliques fora chegam aqui e fecham a lista

    def _filtrar(self, selecionar: str | None = None) -> None:
        self._resultado = filtrar_fichas(self._fichas, self._termo.get())
        self._lista.delete(0, "end")
        for ficha in self._resultado:
            sufixo = "" if ficha.tem_formato else "   (sem formato)"
            self._lista.insert("end", f"{ficha.iniciais}   {ficha.nome}  —  COMPE {ficha.compe}"
                                      f"{sufixo}")
        if self._resultado:
            self._vazio.pack_forget()
            codigos = [f.codigo for f in self._resultado]
            self._lista.selection_set(codigos.index(selecionar) if selecionar in codigos else 0)
        else:
            self._vazio.pack(pady=(px(tema.ESPACO_SM), 0))

    def _mover(self, passo: int) -> str:
        if self._resultado:
            atual = (self._lista.curselection() or (0,))[0]
            novo = max(0, min(len(self._resultado) - 1, atual + passo))
            self._lista.selection_clear(0, "end")
            self._lista.selection_set(novo)
            self._lista.see(novo)
        return "break"

    def _escolher(self) -> None:
        selecao = self._lista.curselection()
        if not selecao:
            return
        codigo = self._resultado[selecao[0]].codigo
        self.fechar()
        self._ao_escolher(codigo)

    def _clique_fora(self, evento: tk.Event) -> None:
        if not (0 <= evento.x_root - self.winfo_rootx() < self.winfo_width()
                and 0 <= evento.y_root - self.winfo_rooty() < self.winfo_height()):
            self.fechar()

    def fechar(self) -> None:
        if self.winfo_exists():
            self.grab_release()
            self.destroy()
