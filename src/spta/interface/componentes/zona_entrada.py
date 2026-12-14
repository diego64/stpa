"""=================================================================================================
 *  SPTA | componentes/zona_entrada — estado vazio da lista como área de entrada de arquivos
 *  Conteúdo → "Arraste arquivos ou pastas aqui ou clique para selecionar", botões Selecionar
 *             pasta / Selecionar arquivo(s) / Favoritos e atalhos para as últimas 5 pastas
 *  Uso      → os textos, o ícone e os botões são parâmetros (Dados bancários usa os padrões;
 *             Renomear PDF passa os seus e uma linha de passos "1. Carregar → ...")
 *  Clique   → no fundo, ícone ou texto: abre a seleção de arquivos
 *  Destaque → durante o arraste: fundo limão suave, borda tracejada oliva e "Solte para
 *             adicionar"; também usada sobre a lista já preenchida (destaque_sobreposto)
 *  Obs: só apresenta; quem decide o que fazer são as funções recebidas.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path

from spta.interface import icones, tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.desenho import retangulo_arredondado
from spta.interface.componentes.dica import associar_dica
from spta.interface.componentes.foco import focavel
from spta.interface.tema import px

TITULO_ARRASTAR = "Arraste arquivos ou pastas aqui ou clique para selecionar"
TITULO_SEM_ARRASTAR = "Clique para selecionar arquivos ou use os botões abaixo"
TITULO_SOLTAR = "Solte para adicionar à seleção"
SUBTITULO = "Aceita pastas e arquivos .RET. Nada é alterado até você clicar em Processar."
MARGEM_BORDA = 10


class ZonaEntrada(tk.Canvas):
    def __init__(self, master: tk.Misc, ao_pasta: Callable[[], None],
                 ao_arquivos: Callable[[], None], ao_favoritos: Callable[[tk.Misc], None] | None,
                 ao_recente: Callable[[str], None], arrastar_disponivel: bool,
                 titulo: str = TITULO_ARRASTAR, subtitulo: str = SUBTITULO,
                 icone: str = "pasta", passos: str = "",
                 botoes: list[tuple[str, Callable[[], None], str]] | None = None) -> None:
        """``botoes``: [(texto, comando, ícone)]; o primeiro é o primário. Sem ele, os botões
        de Dados bancários (pasta, arquivos e Favoritos)."""
        super().__init__(master, bg=tema.BRANCO, highlightthickness=0, bd=0)
        self._ao_arquivos, self._ao_recente = ao_arquivos, ao_recente
        self._titulo_normal = titulo if arrastar_disponivel else TITULO_SEM_ARRASTAR
        self._destaque = False
        self._fundos: list[tk.Misc] = []  # widgets cujo fundo acompanha o destaque

        self._conteudo = tk.Frame(self, bg=tema.BRANCO)
        self._janela = self.create_window(0, 0, window=self._conteudo, anchor="center")
        self._fundos.append(self._conteudo)
        clicaveis: list[tk.Misc] = [self]
        if icones.disponivel():
            self._icone = self._rotulo(icones.glifo(icone), icones.fonte_icone(26),
                                       tema.AZUL_TEXTO)
            self._icone.pack(pady=(0, px(tema.ESPACO_SM)))
            clicaveis.append(self._icone)
        self._titulo = self._rotulo(self._titulo_normal, tema.fonte("secao"), tema.TEXTO)
        self._titulo.pack()
        self._subtitulo = self._rotulo(subtitulo, tema.fonte("texto"), tema.TEXTO_SECUNDARIO)
        self._subtitulo.pack(pady=(px(tema.ESPACO_XS), px(tema.ESPACO_LG)))
        clicaveis += [self._titulo, self._subtitulo]
        self._passos = None
        if passos:
            self._passos = self._rotulo(passos, tema.fonte("pequeno_negrito"),
                                        tema.TEXTO_SECUNDARIO)
            self._passos.pack(before=self._subtitulo, pady=(px(tema.ESPACO_XS), 0))
            clicaveis.append(self._passos)
        for widget in clicaveis:
            widget.bind("<Button-1>", self._ao_clicar_fundo, add="+")
            widget.configure(cursor="hand2")

        definicao_botoes = botoes
        botoes = tk.Frame(self._conteudo, bg=tema.BRANCO)
        botoes.pack()
        self._fundos.append(botoes)
        if definicao_botoes is None:
            definicao_botoes = [("Selecionar pasta", ao_pasta, "pasta"),
                                ("Selecionar arquivo(s)", ao_arquivos, "arquivo")]
        self._botoes = [Botao(botoes, texto, comando, icone=nome_icone,
                              variante="secundario" if indice else "primario",
                              fundo_externo=tema.BRANCO)
                        for indice, (texto, comando, nome_icone) in enumerate(definicao_botoes)]
        if ao_favoritos is not None:
            favoritos = Botao(botoes, "Favoritos", lambda: ao_favoritos(favoritos),
                              icone="favorito", fundo_externo=tema.BRANCO)
            self._botoes.append(favoritos)
        for indice, botao in enumerate(self._botoes):
            botao.pack(side="left", padx=(px(tema.ESPACO_SM) if indice else 0, 0))

        self._recentes = tk.Frame(self._conteudo, bg=tema.BRANCO)
        self._fundos.append(self._recentes)
        self.bind("<Configure>", lambda _e: self._desenhar())

    # --- API -------------------------------------------------------------- #
    def definir_recentes(self, pastas: list[str]) -> None:
        for filho in self._recentes.winfo_children():
            filho.destroy()
        self._fundos = [w for w in self._fundos if w.winfo_exists()]
        if not pastas:
            self._recentes.pack_forget()
            return
        self._recentes.pack(pady=(px(tema.ESPACO_LG), 0))
        rotulo = self._rotulo("Últimos usados:", tema.fonte("pequeno"), tema.TEXTO_SECUNDARIO,
                              self._recentes)
        rotulo.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        for pasta in pastas:
            nome = Path(pasta).name or pasta
            # sublinhado: o link não depende só da cor para ser reconhecido
            link = self._rotulo(nome, tema.fonte("link"), tema.AZUL_TEXTO, self._recentes)
            link.configure(cursor="hand2")
            focavel(link)
            link.pack(side="left", padx=(0, px(tema.ESPACO_MD)))
            link.bind("<Button-1>", lambda _e, p=pasta: self._ao_recente(p))
            link.bind("<Return>", lambda _e, p=pasta: self._ao_recente(p))
            link.bind("<Enter>", lambda _e, w=link: w.configure(fg=tema.AZUL_ESCURO), add="+")
            link.bind("<Leave>", lambda _e, w=link: w.configure(fg=tema.AZUL_TEXTO), add="+")
            associar_dica(link, f"Usar a pasta:\n{pasta}")

    def destacar(self, ativo: bool) -> None:
        if ativo == self._destaque:
            return
        self._destaque = ativo
        fundo = tema.AZUL_CLARO if ativo else tema.BRANCO
        self.configure(bg=fundo)
        for widget in [*self._fundos, *self._rotulos()]:
            if widget.winfo_exists():
                widget.configure(bg=fundo)
        for botao in self._botoes:
            botao.configure(bg=fundo)
        self._titulo.configure(text=TITULO_SOLTAR if ativo else self._titulo_normal,
                               fg=tema.AZUL_ESCURO if ativo else tema.TEXTO)
        self._desenhar()

    @property
    def destacada(self) -> bool:
        return self._destaque

    # --- interno ---------------------------------------------------------- #
    def _rotulo(self, texto: str, fonte, cor: str, pai: tk.Misc | None = None) -> tk.Label:
        return tk.Label(pai or self._conteudo, text=texto, font=fonte, bg=tema.BRANCO, fg=cor,
                        justify="center")

    def _rotulos(self) -> list[tk.Misc]:
        return [w for pai in (self._conteudo, self._recentes) for w in pai.winfo_children()
                if isinstance(w, tk.Label)]

    def _ao_clicar_fundo(self, _evento: tk.Event) -> None:
        self._ao_arquivos()  # cliques nos botões e links vão para eles, não chegam aqui

    def _desenhar(self) -> None:
        largura, altura = self.winfo_width(), self.winfo_height()
        self.delete("borda")
        margem = px(MARGEM_BORDA)
        if largura > 2 * margem and altura > 2 * margem:
            retangulo_arredondado(
                self, margem, margem, largura - margem, altura - margem,
                px(tema.RAIO_GRANDE), tags=("borda",),
                fill=tema.AZUL_CLARO if self._destaque else tema.BRANCO,
                outline=tema.AZUL_FORTE if self._destaque else tema.BORDA_FORTE,
                width=max(1, px(2 if self._destaque else 1.5)), dash=tema.TRACEJADO)
            self.tag_lower("borda")
        self.coords(self._janela, largura / 2, altura / 2)
        self._subtitulo.configure(wraplength=max(px(200), largura - 4 * margem))
        self._titulo.configure(wraplength=max(px(200), largura - 4 * margem))
