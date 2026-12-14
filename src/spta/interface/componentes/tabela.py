"""=================================================================================================
 *  SPTA | componentes/tabela — tabela de arquivos desenhada em Canvas
 *  Recursos  → cabeçalho fixo, rolagem vertical/horizontal, checkbox de seleção, selos com
 *              ícone + texto (Status e Validação), reticências com dica e duplo clique
 *  Virtual   → só as linhas visíveis (e uma margem) são desenhadas: milhares de itens rolam
 *              sem travar (tabela_modelo.faixa_visivel)
 *  Colunas   → arrastar a borda do cabeçalho redimensiona (duplo clique na borda volta ao
 *              padrão); arrastar o título reordena; clique ordena (▲/▼); botão direito no
 *              cabeçalho → restaurar colunas. Mudanças são avisadas em ao_mudar_colunas
 *  Linha atual → clique, setas, PageUp/PageDown, Home/End; fundo limão suave e faixa verde-limão à
 *              esquerda. Espaço marca/desmarca, Enter abre os detalhes, Shift+F10 ou botão
 *              direito abrem o menu de contexto, Ctrl+A marca todas as visíveis
 *  Foco      → a moldura fica azul quando a tabela tem o foco do teclado
 *  Seleção   → checkbox, Ctrl+clique (marca/desmarca) e Shift+clique (intervalo)
 *  Genérica  → DefinicaoTabela (tabela_modelo) diz colunas, células, ordenação e o que é
 *              editável. Sem ela, vale a de Dados bancários (DefinicaoArquivos)
 *  Edição    → só nas colunas editáveis da definição: duplo clique, F2, Enter ou começar a
 *              digitar abrem o editor na célula atual (←/→ trocam a coluna). No editor:
 *              Enter confirma e desce na mesma coluna, Tab/Shift+Tab vão para a próxima/
 *              anterior célula editável, Esc cancela. Colar passa pela limpeza da definição
 *  Colunas ocultáveis → botão direito no cabeçalho (ex.: "Novo nome")
 *  Obs: só exibe dados; quem altera os itens é a página (ao_editar_celula).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from spta.dominio import ItemPlano
from spta.interface import icones, tema
from spta.interface.apresentacao import SEPARADOR_AVISOS, LinhaTabela, TipoBadge
from spta.interface.componentes.colar import colar_limpo
from spta.interface.componentes.desenho import (
    DESMARCADO,
    MARCADO,
    PARCIAL,
    abreviar,
    desenhar_badge,
    desenhar_checkbox,
)
from spta.interface.componentes.dica import Dica
from spta.interface.componentes.fundo_arredondado import FundoArredondado, recuo
from spta.interface.tabela_modelo import (
    COLUNA_SELECAO,
    COLUNAS,
    ICONE_BADGE,
    LARGURA_MINIMA_COLUNA,
    Celula,
    Coluna,
    ConfigColunas,
    DefinicaoTabela,
    calcular_larguras,
    chave_ordenacao,
    faixa_visivel,
    posicao_de_soltar,
)
from spta.interface.tema import px

__all__ = ["COLUNAS", "DefinicaoArquivos", "TabelaArquivos", "texto_avisos"]

ALTURA_LINHA, ALTURA_CABECALHO, MARGEM_CELULA = 32, 32, 10
ZONA_BORDA, LIMIAR_ARRASTE, LARGURA_FAIXA_ATUAL = 5, 6, 3
ESPESSURA_CELULA_ATUAL, RECUO_OBRIGATORIA = 2, 3
TEXTO_OBRIGATORIO = "Preencher"
DICA_OBRIGATORIO = "Campo obrigatório"
_CONTROL, _SHIFT = 0x0004, 0x0001


def texto_avisos(linha: LinhaTabela) -> str:
    """Coluna Avisos: primeiro o motivo do status (erro, bloqueio, ignorado), depois os avisos.
    Assim o selo de Status fica sozinho e o texto não é cortado ao lado dele."""
    return SEPARADOR_AVISOS.join(filter(None, [linha.detalhe_status, linha.avisos]))


def _escala() -> float:
    return px(1000) / 1000


class DefinicaoArquivos(DefinicaoTabela):
    """Tabela de Dados bancários (LinhaTabela de apresentacao)."""
    colunas = COLUNAS

    def celula(self, linha: LinhaTabela, chave: str) -> Celula:
        if chave == "status":  # só o selo; o motivo vai para a coluna Avisos
            return Celula(linha.status, badge=linha.badge,
                          dica=linha.status_completo if linha.detalhe_status else "")
        if chave == "avisos":
            texto = texto_avisos(linha)
            erro = linha.badge is TipoBadge.ERRO and bool(linha.detalhe_status)
            destaque = erro or linha.tem_alerta
            return Celula(texto, icone=("erro" if erro else "aviso") if destaque else "",
                          cor_icone=tema.VERMELHO if erro else tema.LARANJA,
                          cor=tema.TEXTO if destaque else tema.TEXTO_SECUNDARIO,
                          dica="\n".join(texto.split(SEPARADOR_AVISOS)) if texto else "")
        if chave == "validacao":
            if linha.validacao:
                return Celula(linha.validacao, badge=linha.badge_validacao,
                              dica=linha.motivos_validacao)
            return Celula(vazia=True, dica=linha.motivos_validacao)
        texto = getattr(linha, chave)
        if chave in ("novo_nome", "destino", "conta", "layout") and not texto.strip(" -"):
            return Celula(vazia=True)
        return Celula(texto, dica_se_cortado=chave in ("arquivo_original", "novo_nome",
                                                         "destino", "conta"))

    def ordenar(self, linha: LinhaTabela, chave: str) -> tuple:
        return chave_ordenacao(linha, chave)

    def mesmo_item(self, antigo: ItemPlano, novo: ItemPlano) -> bool:
        """Mesmo arquivo e conta numa lista nova (ex.: depois de processar ou reanalisar)."""
        return novo.origem == antigo.origem and novo.conta == antigo.conta


class TabelaArquivos(tk.Frame):
    def __init__(self, master: tk.Misc, ao_mudar_selecao: Callable[[], None],
                 ao_abrir_detalhes: Callable[[LinhaTabela], None],
                 ao_mudar_atual: Callable[[LinhaTabela | None], None] | None = None,
                 ao_menu_contexto: Callable[[LinhaTabela, int, int], None] | None = None,
                 config_colunas: ConfigColunas | None = None,
                 ao_mudar_colunas: Callable[[ConfigColunas], None] | None = None,
                 definicao: DefinicaoTabela | None = None,
                 ao_editar_celula: Callable[[object, str, str], None] | None = None,
                 ao_avisar: Callable[[str], None] | None = None,
                 ao_mudar_ordem: Callable[[tuple[str, bool] | None], None] | None = None
                 ) -> None:
        super().__init__(master, bg=tema.BRANCO, padx=recuo(), pady=recuo())
        self._moldura = FundoArredondado(self, tema.BRANCO, tema.BORDA)
        self._ao_mudar_selecao, self._ao_abrir_detalhes = ao_mudar_selecao, ao_abrir_detalhes
        self._ao_mudar_atual, self._ao_menu_contexto = ao_mudar_atual, ao_menu_contexto
        self._ao_mudar_colunas = ao_mudar_colunas
        self._definicao = definicao or DefinicaoArquivos()
        self._ao_editar_celula, self._ao_avisar = ao_editar_celula, ao_avisar
        self._ao_mudar_ordem = ao_mudar_ordem
        self._config = config_colunas or ConfigColunas.padrao(self._definicao.colunas)
        self._coluna_atual: str | None = next(iter(sorted(
            self._definicao.editaveis, key=[c.chave for c in self._definicao.colunas].index)),
            None) if self._definicao.editaveis else None
        self._editor: dict | None = None
        self._ancora: object | None = None  # item do último clique (Shift+clique)
        self._com_foco = False
        self._linhas_recebidas: list[LinhaTabela] = []
        self._linhas: list[LinhaTabela] = []
        self.selecionados: set[int] = set()  # LinhaTabela.indice
        self._ordem: tuple[str, bool] | None = None  # (coluna, crescente)
        self._atual: object | None = None  # item da linha atual (ItemPlano, ItemPdf...)
        self._larguras: list[int] = [px(c.largura) for c in self.colunas]
        self._fundos: dict[int, int] = {}  # posição da linha -> id do retângulo de fundo
        self._faixa = range(0)  # linhas desenhadas agora
        self._hover: int | None = None
        self._celula_dica: tuple[int, int] | None = None
        self._mensagem_vazia = self._detalhe_vazio = ""
        self._arraste: dict | None = None
        self._redesenho_pendente: str | None = None
        self._dica = Dica(self)
        self.consome_rolagem = True  # a roda do mouse rola a tabela, não a página
        self._montar()

    # --- montagem --------------------------------------------------------- #
    def _montar(self) -> None:
        self._cabecalho = tk.Canvas(self, height=px(ALTURA_CABECALHO), bg=tema.CABECALHO_TABELA,
                                    highlightthickness=0, bd=0)
        self._corpo = tk.Canvas(self, bg=tema.BRANCO, highlightthickness=0, bd=0, takefocus=1,
                                yscrollincrement=px(ALTURA_LINHA), xscrollincrement=px(24))
        self._rolagem_v = ttk.Scrollbar(self, orient="vertical", command=self._corpo.yview)
        self._rolagem_h = ttk.Scrollbar(self, orient="horizontal", command=self._rolar_horizontal)
        self._corpo.configure(yscrollcommand=self._ao_rolar_vertical,
                              xscrollcommand=self._atualizar_rolagem_horizontal)

        self._cabecalho.grid(row=0, column=0, sticky="ew")
        self._corpo.grid(row=1, column=0, sticky="nsew")
        self._rolagem_v.grid(row=0, column=1, rowspan=2, sticky="ns")
        self._rolagem_h.grid(row=2, column=0, sticky="ew")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)

        corpo = self._corpo
        corpo.bind("<Configure>", lambda _e: self._redesenhar())
        corpo.bind("<Motion>", self._ao_mover)
        corpo.bind("<Leave>", lambda _e: self._sair())
        corpo.bind("<Button-1>", self._ao_clicar_corpo)
        corpo.bind("<Double-Button-1>", self._ao_duplo_clique)
        corpo.bind("<Button-3>", self._ao_botao_direito)
        corpo.bind("<FocusIn>", lambda _e: self._mostrar_foco(True))
        corpo.bind("<FocusOut>", lambda _e: self._mostrar_foco(False))
        if self._definicao.editaveis:
            corpo.bind("<Left>", lambda _e: self._mover_coluna(-1))
            corpo.bind("<Right>", lambda _e: self._mover_coluna(1))
            corpo.bind("<F2>", lambda _e: self._editar_atual())
            corpo.bind("<Key>", self._ao_digitar)
        for tecla, passo in (("<Up>", -1), ("<Down>", 1), ("<Prior>", -10), ("<Next>", 10)):
            corpo.bind(tecla, lambda _e, p=passo: self._mover_atual(p))
        corpo.bind("<Home>", lambda _e: self._ir_para(0))
        corpo.bind("<End>", lambda _e: self._ir_para(len(self._linhas) - 1))
        corpo.bind("<space>", lambda _e: self._alternar_atual())
        corpo.bind("<Return>", lambda _e: self._abrir_atual())
        corpo.bind("<Shift-F10>", lambda _e: self._menu_teclado())
        corpo.bind("<App>", lambda _e: self._menu_teclado())
        corpo.bind("<Control-a>", lambda _e: self._marcar_visiveis())

        cab = self._cabecalho
        cab.bind("<Motion>", self._ao_mover_cabecalho)
        cab.bind("<Leave>", lambda _e: cab.configure(cursor="") if not self._arraste else None)
        cab.bind("<ButtonPress-1>", self._ao_pressionar_cabecalho)
        cab.bind("<B1-Motion>", self._ao_arrastar_cabecalho)
        cab.bind("<ButtonRelease-1>", self._ao_soltar_cabecalho)
        cab.bind("<Double-Button-1>", self._ao_duplo_clique_cabecalho)
        cab.bind("<Button-3>", self._menu_cabecalho)
        self.bind_all("<MouseWheel>", self._ao_rolar_mouse, add="+")
        self.bind_all("<Shift-MouseWheel>", self._ao_rolar_mouse_horizontal, add="+")

    # --- API -------------------------------------------------------------- #
    @property
    def colunas(self) -> list[Coluna]:
        return self._config.colunas

    @property
    def config_colunas(self) -> ConfigColunas:
        return self._config

    @property
    def ordem(self) -> tuple[str, bool] | None:
        """(coluna, crescente) da ordenação atual; atribuir reordena."""
        return self._ordem

    @ordem.setter
    def ordem(self, valor: tuple[str, bool] | None) -> None:
        self._ordem = valor
        self._aplicar_ordem()
        self._redesenhar_mantendo_rolagem()

    @property
    def linhas_visiveis(self) -> list[LinhaTabela]:
        """Na ordem exibida (já ordenadas)."""
        return list(self._linhas)

    @property
    def atual(self) -> LinhaTabela | None:
        return next((linha for linha in self._linhas if linha.item is self._atual), None)

    def exibir(self, linhas: list[LinhaTabela], mensagem_vazia: str = "",
               detalhe_vazio: str = "") -> None:
        if self._editor is not None:
            self._confirmar_edicao(devolver_foco=False)
        self._linhas_recebidas = list(linhas)
        self._mensagem_vazia, self._detalhe_vazio = mensagem_vazia, detalhe_vazio
        self._aplicar_ordem()
        if self._atual is not None and self.atual is None:
            self._definir_atual(self._equivalente(self._atual))
        elif self._ao_mudar_atual and self._atual is not None:
            self._ao_mudar_atual(self.atual)  # mesmo item, dados novos (ex.: processado)
        self._redesenhar()

    def _equivalente(self, item: object) -> object | None:
        return next((linha.item for linha in self._linhas
                     if self._definicao.mesmo_item(item, linha.item)), None)

    @property
    def coluna_atual(self) -> str | None:
        """Coluna editável com o cursor (Ctrl+D, editar)."""
        return self._coluna_atual

    @property
    def editando(self) -> bool:
        return self._editor is not None

    def ligar(self, sequencia: str, funcao: Callable[[], object]) -> None:
        """Tecla que só vale com a tabela em foco (ex.: Delete para remover)."""
        self._corpo.bind(sequencia, lambda _e: (funcao(), "break")[1])

    def marcar(self, indices: set[int]) -> None:
        self.selecionados = set(indices)
        self._redesenhar_mantendo_rolagem()
        self._ao_mudar_selecao()

    def definir_atual(self, item: object | None) -> None:
        self._definir_atual(item)
        self._redesenhar_corpo_visivel()

    def limpar_selecao(self) -> None:
        self.selecionados.clear()
        self._redesenhar()
        self._ao_mudar_selecao()

    def restaurar_colunas(self) -> None:
        self._config = ConfigColunas.padrao(self._definicao.colunas)
        self._redesenhar_mantendo_rolagem()
        self._avisar_colunas()

    def focar(self) -> None:
        self._corpo.focus_set()
        if self._atual is None and self._linhas:
            self._ir_para(0)

    # --- geometria -------------------------------------------------------- #
    def _calcular_larguras(self) -> None:
        self._larguras = calcular_larguras(self.colunas, self._config.larguras,
                                           self._corpo.winfo_width(), px)

    def _inicio_coluna(self, indice: int) -> int:
        return sum(self._larguras[:indice])

    def _coluna_em(self, x_canvas: float) -> int | None:
        acumulado = 0
        for indice, largura in enumerate(self._larguras):
            acumulado += largura
            if x_canvas < acumulado:
                return indice
        return None

    def _borda_em(self, x_canvas: float) -> int | None:
        """Índice da coluna cuja borda direita está sob o mouse (redimensionável)."""
        acumulado = 0
        for indice, largura in enumerate(self._larguras):
            acumulado += largura
            if (abs(x_canvas - acumulado) <= px(ZONA_BORDA)
                    and self.colunas[indice].chave != COLUNA_SELECAO):
                return indice
        return None

    def _linha_em(self, y_canvas: float) -> int | None:
        posicao = int(y_canvas // px(ALTURA_LINHA))
        return posicao if 0 <= posicao < len(self._linhas) else None

    # --- desenho ---------------------------------------------------------- #
    def _redesenhar(self) -> None:
        self._calcular_larguras()
        self._desenhar_cabecalho()
        self._desenhar_corpo()

    def _estado_selecao_geral(self) -> str:
        visiveis = {linha.indice for linha in self._linhas}
        marcados = visiveis & self.selecionados
        if not marcados:
            return DESMARCADO
        return MARCADO if marcados == visiveis else PARCIAL

    def _desenhar_cabecalho(self) -> None:
        canvas, altura = self._cabecalho, px(ALTURA_CABECALHO)
        largura_total = max(sum(self._larguras), self._corpo.winfo_width())
        canvas.delete("all")
        canvas.create_rectangle(0, 0, largura_total, altura, fill=tema.CABECALHO_TABELA, width=0)
        canvas.create_line(0, altura - 1, largura_total, altura - 1, fill=tema.BORDA)
        for indice, coluna in enumerate(self.colunas):
            x, largura = self._inicio_coluna(indice), self._larguras[indice]
            if indice < len(self.colunas) - 1:  # separador discreto: mostra onde redimensionar
                canvas.create_line(x + largura - 1, px(9), x + largura - 1, altura - px(9),
                                   fill=tema.BORDA)
            if coluna.chave == COLUNA_SELECAO:
                desenhar_checkbox(canvas, x + (largura - px(16)) / 2, (altura - px(16)) / 2,
                                  self._estado_selecao_geral(), habilitado=bool(self._linhas))
                continue
            ordenada = self._ordem is not None and self._ordem[0] == coluna.chave
            espaco_seta = tema.fonte("pequeno").measure(" ▲") if ordenada else 0
            titulo = abreviar(coluna.titulo, "tabela_cabecalho",
                              largura - 2 * px(MARGEM_CELULA) - espaco_seta)
            item = canvas.create_text(x + px(MARGEM_CELULA), altura / 2, text=titulo,
                                      anchor="w", font=tema.fonte("tabela_cabecalho"),
                                      fill=tema.TEXTO if ordenada else tema.TEXTO_SECUNDARIO)
            if ordenada:
                seta = "▲" if self._ordem[1] else "▼"
                canvas.create_text(canvas.bbox(item)[2] + px(5), altura / 2, text=seta,
                                   anchor="w", fill=tema.AZUL_TEXTO, font=tema.fonte("pequeno"))
        self._desenhar_arraste_coluna()
        canvas.configure(scrollregion=(0, 0, largura_total, altura))

    def _desenhar_arraste_coluna(self) -> None:
        arraste = self._arraste
        if not arraste or arraste["tipo"] != "coluna" or not arraste["movendo"]:
            return
        canvas, altura = self._cabecalho, px(ALTURA_CABECALHO)
        destino = max(1, posicao_de_soltar(self._larguras, arraste["x"]))
        x = self._inicio_coluna(destino)
        canvas.create_line(x, 0, x, altura, fill=tema.AZUL_FORTE, width=max(2, px(2)))
        titulo = self.colunas[arraste["indice"]].titulo
        canvas.create_text(arraste["x"] + px(8), altura / 2, text=titulo, anchor="w",
                           fill=tema.AZUL_TEXTO, font=tema.fonte("tabela_cabecalho"))

    def _cor_fundo(self, posicao: int) -> str:
        if 0 <= posicao < len(self._linhas) and self._linhas[posicao].item is self._atual:
            return tema.LINHA_SELECIONADA
        if posicao == self._hover:
            return tema.LINHA_HOVER
        return tema.BRANCO

    def _desenhar_corpo(self) -> None:
        canvas = self._corpo
        canvas.delete("all")
        self._fundos.clear()
        largura_total = max(sum(self._larguras), canvas.winfo_width())
        if not self._linhas:
            self._faixa = range(0)
            self._desenhar_vazio()
            return
        altura_linha = px(ALTURA_LINHA)
        canvas.configure(scrollregion=(0, 0, largura_total, len(self._linhas) * altura_linha))
        self._faixa = faixa_visivel(canvas.canvasy(0), canvas.winfo_height(), altura_linha,
                                    len(self._linhas))
        for posicao in self._faixa:
            self._desenhar_linha(posicao, largura_total, altura_linha)

    def _desenhar_linha(self, posicao: int, largura_total: int, altura_linha: int) -> None:
        canvas, linha = self._corpo, self._linhas[posicao]
        topo = posicao * altura_linha
        self._fundos[posicao] = canvas.create_rectangle(
            0, topo, largura_total, topo + altura_linha, width=0, fill=self._cor_fundo(posicao))
        canvas.create_line(0, topo + altura_linha - 1, largura_total, topo + altura_linha - 1,
                           fill=tema.LINHA_DIVISORIA)
        if linha.item is self._atual:  # além da cor: faixa à esquerda
            canvas.create_rectangle(0, topo, px(LARGURA_FAIXA_ATUAL), topo + altura_linha,
                                    width=0, fill=tema.AZUL)
        for indice, coluna in enumerate(self.colunas):
            self._desenhar_celula(coluna, linha, self._inicio_coluna(indice),
                                  self._larguras[indice], topo + altura_linha / 2)
            if (linha.item is self._atual and coluna.chave == self._coluna_atual
                    and self._com_foco and self._editor is None):
                meio = px(ESPESSURA_CELULA_ATUAL) / 2
                x = self._inicio_coluna(indice)
                canvas.create_rectangle(x + meio + 1, topo + meio + 1,
                                        x + self._larguras[indice] - meio - 1,
                                        topo + altura_linha - meio - 1, outline=tema.AZUL_FORTE,
                                        width=px(ESPESSURA_CELULA_ATUAL))

    def _redesenhar_corpo_visivel(self) -> None:
        """Redesenha só o corpo, mantendo a rolagem (troca de linha atual, marcação)."""
        topo, esquerda = self._corpo.yview()[0], self._corpo.xview()[0]
        self._desenhar_corpo()
        self._corpo.yview_moveto(topo)
        self._corpo.xview_moveto(esquerda)

    def _desenhar_vazio(self) -> None:
        canvas = self._corpo
        canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), canvas.winfo_height()))
        canvas.yview_moveto(0)
        centro_x, centro_y = canvas.winfo_width() / 2, canvas.winfo_height() / 2
        if icones.disponivel():
            canvas.create_text(centro_x, centro_y - px(30), text=icones.glifo("documentos"),
                               fill=tema.BORDA_FORTE, font=icones.fonte_icone(18))
        canvas.create_text(centro_x, centro_y, text=self._mensagem_vazia,
                           fill=tema.TEXTO, font=tema.fonte("texto_negrito"))
        if self._detalhe_vazio:
            canvas.create_text(centro_x, centro_y + px(20), text=self._detalhe_vazio,
                               fill=tema.TEXTO_SECUNDARIO, font=tema.fonte("texto"))

    def _desenhar_celula(self, coluna: Coluna, linha: LinhaTabela, x: int, largura: int,
                         centro_y: float) -> None:
        canvas, margem = self._corpo, px(MARGEM_CELULA)
        util = largura - 2 * margem
        if coluna.chave == COLUNA_SELECAO:
            estado = MARCADO if linha.indice in self.selecionados else DESMARCADO
            desenhar_checkbox(canvas, x + (largura - px(16)) / 2, centro_y - px(8), estado)
            return
        celula = self._definicao.celula(linha, coluna.chave)
        inicio, fim = x + margem, x + largura - margem
        if celula.obrigatoria:  # vazio obrigatório: fundo de aviso + ícone + texto
            meia = px(ALTURA_LINHA) / 2 - px(RECUO_OBRIGATORIA)
            canvas.create_rectangle(x + px(RECUO_OBRIGATORIA), centro_y - meia,
                                    x + largura - px(RECUO_OBRIGATORIA), centro_y + meia,
                                    fill=tema.LARANJA_CLARO, outline="", tags=("obrigatoria",))
            if icones.disponivel():
                canvas.create_text(inicio, centro_y, text=icones.glifo("aviso"), anchor="w",
                                   fill=tema.LARANJA_ESCURO, font=icones.fonte_icone(9))
                inicio += px(18)
            if tema.fonte("tabela").measure(TEXTO_OBRIGATORIO) <= fim - inicio:  # senão só ícone
                self._texto(inicio, centro_y, TEXTO_OBRIGATORIO, fim - inicio,
                            tema.LARANJA_ESCURO)
            return
        if celula.badge is not None:
            desenhar_badge(canvas, inicio, centro_y, celula.texto, celula.badge,
                           icone=celula.icone or ICONE_BADGE[celula.badge])
            return
        if celula.vazia:
            self._texto(inicio, centro_y, "—", util, tema.TEXTO_PLACEHOLDER)
            return
        if celula.icone and icones.disponivel():
            canvas.create_text(inicio, centro_y, text=icones.glifo(celula.icone), anchor="w",
                               fill=celula.cor_icone or tema.TEXTO_SECUNDARIO,
                               font=icones.fonte_icone(9))
            inicio += px(18)
        if celula.invalida and icones.disponivel():
            fim -= px(16)
            canvas.create_text(fim + px(4), centro_y, text=icones.glifo("erro"), anchor="w",
                               fill=tema.VERMELHO, font=icones.fonte_icone(9))
        self._texto(inicio, centro_y, celula.texto, fim - inicio, celula.cor or tema.TEXTO)

    def _texto(self, x: float, centro_y: float, texto: str, largura: float, cor: str) -> None:
        self._corpo.create_text(x, centro_y, anchor="w", fill=cor, font=tema.fonte("tabela"),
                                text=abreviar(texto, "tabela", int(largura)))

    # --- rolagem ------------------------------------------------------------ #
    def _ao_rolar_vertical(self, inicio: str, fim: str) -> None:
        self._rolagem_v.set(inicio, fim)
        if not self._linhas:
            return
        necessario = faixa_visivel(self._corpo.canvasy(0), self._corpo.winfo_height(),
                                   px(ALTURA_LINHA), len(self._linhas), margem=0)
        if necessario.start < self._faixa.start or necessario.stop > self._faixa.stop:
            self._agendar_redesenho_corpo()

    def _agendar_redesenho_corpo(self) -> None:
        if self._redesenho_pendente is None:
            self._redesenho_pendente = self.after_idle(self._redesenhar_agendado)

    def _redesenhar_agendado(self) -> None:
        self._redesenho_pendente = None
        self._desenhar_corpo()

    def _rolar_horizontal(self, *argumentos) -> None:
        self._corpo.xview(*argumentos)
        self._cabecalho.xview(*argumentos)

    def _atualizar_rolagem_horizontal(self, inicio: str, fim: str) -> None:
        """Mostra a barra horizontal só quando as colunas não cabem."""
        self._rolagem_h.set(inicio, fim)
        self._cabecalho.xview_moveto(inicio)
        if float(inicio) <= 0 and float(fim) >= 1:
            self._rolagem_h.grid_remove()
        else:
            self._rolagem_h.grid()

    def _sob_o_mouse(self, evento: tk.Event) -> bool:
        widget = self.winfo_containing(evento.x_root, evento.y_root)
        return widget in (self._corpo, self._cabecalho)

    def _ao_rolar_mouse(self, evento: tk.Event) -> None:
        if self._sob_o_mouse(evento):
            if self._editor is not None:
                self._confirmar_edicao()
            self._dica.esconder()
            self._corpo.yview_scroll(int(-evento.delta / 120) * 3, "units")

    def _ao_rolar_mouse_horizontal(self, evento: tk.Event) -> None:
        if self._sob_o_mouse(evento):
            self._rolar_horizontal("scroll", int(-evento.delta / 120) * 3, "units")

    # --- linha atual e teclado ------------------------------------------------ #
    def _definir_atual(self, item: ItemPlano | None) -> None:
        if item is self._atual:
            return
        self._atual = item
        if self._ao_mudar_atual:
            self._ao_mudar_atual(self.atual)

    def _posicao_atual(self) -> int | None:
        return next((posicao for posicao, linha in enumerate(self._linhas)
                     if linha.item is self._atual), None)

    def _ir_para(self, posicao: int) -> str:
        if not self._linhas:
            return "break"
        posicao = max(0, min(len(self._linhas) - 1, posicao))
        self._definir_atual(self._linhas[posicao].item)
        self._garantir_visivel(posicao)
        self._redesenhar_corpo_visivel()
        return "break"

    def _mover_atual(self, passo: int) -> str:
        atual = self._posicao_atual()
        return self._ir_para(0 if atual is None else atual + passo)

    def _garantir_visivel(self, posicao: int) -> None:
        altura_linha, total = px(ALTURA_LINHA), len(self._linhas) * px(ALTURA_LINHA)
        topo, altura = self._corpo.canvasy(0), self._corpo.winfo_height()
        y = posicao * altura_linha
        if y < topo:
            self._corpo.yview_moveto(y / total)
        elif y + altura_linha > topo + altura:
            self._corpo.yview_moveto(max(0, y + altura_linha - altura) / total)

    def _alternar_atual(self) -> str:
        if (linha := self.atual) is not None:
            self.selecionados ^= {linha.indice}
            self._redesenhar_mantendo_rolagem()
            self._ao_mudar_selecao()
        return "break"

    def _abrir_atual(self) -> str:
        if self._definicao.editaveis and self._coluna_atual:
            return self._editar_atual()
        if (linha := self.atual) is not None:
            self._ao_abrir_detalhes(linha)
        return "break"

    def _menu_teclado(self) -> str:
        posicao = self._posicao_atual()
        if posicao is None or not self._ao_menu_contexto:
            return "break"
        self._garantir_visivel(posicao)
        y = posicao * px(ALTURA_LINHA) - self._corpo.canvasy(0) + px(ALTURA_LINHA)
        self._ao_menu_contexto(self._linhas[posicao], self._corpo.winfo_rootx() + px(40),
                               self._corpo.winfo_rooty() + int(y))
        return "break"

    def _marcar_visiveis(self) -> str:
        self.selecionados |= {linha.indice for linha in self._linhas}
        self._redesenhar_mantendo_rolagem()
        self._ao_mudar_selecao()
        return "break"

    def _mostrar_foco(self, ativo: bool) -> None:
        self._moldura.definir_borda(tema.AZUL_FORTE if ativo else tema.BORDA)
        if self._com_foco != ativo:
            self._com_foco = ativo
            if self._definicao.editaveis and self.winfo_exists():
                self._redesenhar_corpo_visivel()  # mostra/esconde a célula atual

    # --- mouse no corpo ------------------------------------------------------- #
    def _ao_mover(self, evento: tk.Event) -> None:
        x, y = self._corpo.canvasx(evento.x), self._corpo.canvasy(evento.y)
        posicao, coluna = self._linha_em(y), self._coluna_em(x)
        self._atualizar_hover(posicao)
        celula = (posicao, coluna) if posicao is not None and coluna is not None else None
        if celula != self._celula_dica:
            self._celula_dica = celula
            texto = self._texto_dica(*celula) if celula else ""
            self._dica.agendar(evento.x_root, evento.y_root, texto)
        self._corpo.configure(cursor="hand2" if celula and self.colunas[celula[1]].chave
                              == COLUNA_SELECAO else "")

    def _texto_dica(self, posicao: int, indice_coluna: int) -> str:
        linha, coluna = self._linhas[posicao], self.colunas[indice_coluna]
        if coluna.chave == COLUNA_SELECAO:
            return ""
        celula = self._definicao.celula(linha, coluna.chave)
        if celula.obrigatoria:
            return celula.dica or DICA_OBRIGATORIO
        if celula.dica:
            return celula.dica
        if celula.dica_se_cortado:
            util = self._larguras[indice_coluna] - 2 * px(MARGEM_CELULA)
            return celula.texto if abreviar(celula.texto, "tabela", util) != celula.texto else ""
        return ""

    def _atualizar_hover(self, posicao: int | None) -> None:
        if posicao == self._hover:
            return
        anterior, self._hover = self._hover, posicao
        for alvo in (anterior, posicao):
            if alvo is not None and alvo in self._fundos:
                self._corpo.itemconfigure(self._fundos[alvo], fill=self._cor_fundo(alvo))

    def _sair(self) -> None:
        self._atualizar_hover(None)
        self._celula_dica = None
        self._dica.esconder()

    def _ao_clicar_corpo(self, evento: tk.Event) -> None:
        self._dica.esconder()
        if self._editor is not None:
            self._confirmar_edicao(devolver_foco=False)
        self._corpo.focus_set()
        posicao = self._linha_em(self._corpo.canvasy(evento.y))
        coluna = self._coluna_em(self._corpo.canvasx(evento.x))
        if posicao is None or coluna is None:
            return
        linha = self._linhas[posicao]
        chave = self.colunas[coluna].chave
        if chave in self._definicao.editaveis:
            self._coluna_atual = chave
        if evento.state & _SHIFT and self._ancora is not None:
            inicio = next((n for n, lin in enumerate(self._linhas) if lin.item is self._ancora),
                          posicao)
            faixa = range(min(inicio, posicao), max(inicio, posicao) + 1)
            self.selecionados = {self._linhas[n].indice for n in faixa} | (
                self.selecionados if evento.state & _CONTROL else set())
            self._definir_atual(linha.item)
            self._redesenhar_mantendo_rolagem()
            self._ao_mudar_selecao()
            return
        self._ancora = linha.item
        self._definir_atual(linha.item)
        if chave == COLUNA_SELECAO or evento.state & _CONTROL:
            self.selecionados ^= {linha.indice}
            self._redesenhar_mantendo_rolagem()
            self._ao_mudar_selecao()
        else:
            self._redesenhar_corpo_visivel()

    def _ao_duplo_clique(self, evento: tk.Event) -> None:
        posicao = self._linha_em(self._corpo.canvasy(evento.y))
        coluna = self._coluna_em(self._corpo.canvasx(evento.x))
        if (posicao is not None and coluna is not None
                and self.colunas[coluna].chave != COLUNA_SELECAO):
            self._dica.esconder()
            chave = self.colunas[coluna].chave
            if chave in self._definicao.editaveis:
                self._abrir_editor(posicao, chave)
                return
            self._ao_abrir_detalhes(self._linhas[posicao])

    def _ao_botao_direito(self, evento: tk.Event) -> None:
        self._dica.esconder()
        posicao = self._linha_em(self._corpo.canvasy(evento.y))
        if posicao is None:
            return
        self._corpo.focus_set()
        self._definir_atual(self._linhas[posicao].item)
        self._redesenhar_corpo_visivel()
        if self._ao_menu_contexto:
            self._ao_menu_contexto(self._linhas[posicao], evento.x_root, evento.y_root)

    # --- cabeçalho: ordenar, redimensionar, reordenar -------------------------- #
    def _ao_mover_cabecalho(self, evento: tk.Event) -> None:
        if self._arraste:
            return
        x = self._cabecalho.canvasx(evento.x)
        if self._borda_em(x) is not None:
            cursor = "sb_h_double_arrow"
        else:
            cursor = "hand2" if self._coluna_em(x) is not None and self._linhas else ""
        self._cabecalho.configure(cursor=cursor)

    def _ao_pressionar_cabecalho(self, evento: tk.Event) -> None:
        if self._editor is not None:
            self._confirmar_edicao(devolver_foco=False)
        x = self._cabecalho.canvasx(evento.x)
        if (borda := self._borda_em(x)) is not None:
            self._arraste = {"tipo": "largura", "indice": borda, "x0": x,
                             "largura0": self._larguras[borda]}
        elif (indice := self._coluna_em(x)) is not None:
            self._arraste = {"tipo": "coluna", "indice": indice, "x0": x, "x": x,
                             "movendo": False}

    def _ao_arrastar_cabecalho(self, evento: tk.Event) -> None:
        arraste = self._arraste
        if not arraste:
            return
        x = self._cabecalho.canvasx(evento.x)
        if arraste["tipo"] == "largura":
            nova = max(px(LARGURA_MINIMA_COLUNA), arraste["largura0"] + int(x - arraste["x0"]))
            chave = self.colunas[arraste["indice"]].chave
            self._config.larguras[chave] = round(nova / _escala())
            self._calcular_larguras()
            self._desenhar_cabecalho()
            self._agendar_redesenho_corpo()
        elif self.colunas[arraste["indice"]].chave != COLUNA_SELECAO:
            arraste["x"] = x
            if abs(x - arraste["x0"]) > px(LIMIAR_ARRASTE):
                arraste["movendo"] = True
                self._cabecalho.configure(cursor="fleur")
            if arraste["movendo"]:
                self._desenhar_cabecalho()

    def _ao_soltar_cabecalho(self, evento: tk.Event) -> None:
        arraste, self._arraste = self._arraste, None
        if not arraste:
            return
        if arraste["tipo"] == "largura":
            self._avisar_colunas()
            return
        if arraste["movendo"]:
            atual = arraste["indice"]
            destino = posicao_de_soltar(self._larguras, self._cabecalho.canvasx(evento.x))
            if destino > atual:
                destino -= 1  # a coluna sai da posição antiga antes de entrar na nova
            if self._config.mover(self.colunas[atual].chave, destino):
                self._avisar_colunas()
            self._cabecalho.configure(cursor="")
            self._redesenhar_mantendo_rolagem()
            return
        self._clicar_titulo(arraste["indice"])

    def _clicar_titulo(self, indice: int) -> None:
        if not self._linhas:
            return
        chave = self.colunas[indice].chave
        if chave == COLUNA_SELECAO:
            visiveis = {linha.indice for linha in self._linhas}
            if self._estado_selecao_geral() == MARCADO:
                self.selecionados -= visiveis
            else:
                self.selecionados |= visiveis
            self._ao_mudar_selecao()
        else:
            crescente = not (self._ordem and self._ordem == (chave, True))
            self._ordem = (chave, crescente)
            self._aplicar_ordem()
            if self._ao_mudar_ordem:
                self._ao_mudar_ordem(self._ordem)
        self._redesenhar_mantendo_rolagem()

    def _ao_duplo_clique_cabecalho(self, evento: tk.Event) -> None:
        borda = self._borda_em(self._cabecalho.canvasx(evento.x))
        if borda is not None:  # volta a largura daquela coluna ao padrão
            self._config.larguras.pop(self.colunas[borda].chave, None)
            self._redesenhar_mantendo_rolagem()
            self._avisar_colunas()

    def _menu_cabecalho(self, evento: tk.Event) -> None:
        menu = tk.Menu(self, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                       activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                       font=tema.fonte("texto"))
        menu.add_command(label="Restaurar colunas (largura e ordem padrão)",
                         command=self.restaurar_colunas)
        menu.add_command(label="Limpar ordenação", command=self._limpar_ordem,
                         state="normal" if self._ordem else "disabled")
        ocultaveis = [c for c in self._config.definicao if c.ocultavel]
        if ocultaveis:
            menu.add_separator()
            for coluna in ocultaveis:
                visivel = tk.BooleanVar(menu, value=coluna.chave not in self._config.ocultas)
                menu.add_checkbutton(label=f"Mostrar coluna {coluna.titulo}", variable=visivel,
                                     command=lambda c=coluna.chave: self._alternar_coluna(c))
        menu.tk_popup(evento.x_root, evento.y_root)

    def _alternar_coluna(self, chave: str) -> None:
        if self._config.alternar(chave):
            self._redesenhar_mantendo_rolagem()
            self._avisar_colunas()

    def _limpar_ordem(self) -> None:
        self._ordem = None
        self._aplicar_ordem()
        if self._ao_mudar_ordem:
            self._ao_mudar_ordem(None)
        self._redesenhar_mantendo_rolagem()

    def _avisar_colunas(self) -> None:
        if self._ao_mudar_colunas:
            self._ao_mudar_colunas(self._config)

    def _aplicar_ordem(self) -> None:
        self._linhas = list(self._linhas_recebidas)
        if self._ordem:
            chave, crescente = self._ordem
            self._linhas.sort(key=lambda linha: self._definicao.ordenar(linha, chave),
                              reverse=not crescente)

    def _redesenhar_mantendo_rolagem(self) -> None:
        topo, esquerda = self._corpo.yview()[0], self._corpo.xview()[0]
        self._redesenhar()
        self._corpo.yview_moveto(topo)
        self._rolar_horizontal("moveto", esquerda)

    # --- edição na célula ------------------------------------------------------ #
    def _editaveis_visiveis(self) -> list[str]:
        return [c.chave for c in self.colunas if c.chave in self._definicao.editaveis]

    def _mover_coluna(self, passo: int) -> str:
        editaveis = self._editaveis_visiveis()
        if not editaveis:
            return "break"
        atual = editaveis.index(self._coluna_atual) if self._coluna_atual in editaveis else 0
        self._coluna_atual = editaveis[max(0, min(len(editaveis) - 1, atual + passo))]
        self._garantir_coluna_visivel(self._coluna_atual)
        self._redesenhar_corpo_visivel()
        return "break"

    def _editar_atual(self, texto_inicial: str | None = None) -> str:
        posicao, editaveis = self._posicao_atual(), self._editaveis_visiveis()
        if posicao is None or not editaveis:
            return "break"
        if self._coluna_atual not in editaveis:
            self._coluna_atual = editaveis[0]
        self._abrir_editor(posicao, self._coluna_atual, texto_inicial)
        return "break"

    def _ao_digitar(self, evento: tk.Event) -> str | None:
        """Começar a digitar com a tabela em foco edita a célula atual (como numa planilha)."""
        if evento.state & (_CONTROL | 0x20000) or not evento.char:
            return None
        if not evento.char.isprintable() or evento.char == " ":
            return None
        return self._editar_atual(evento.char)

    def _garantir_coluna_visivel(self, chave: str) -> None:
        chaves = [c.chave for c in self.colunas]
        if chave not in chaves:
            return
        indice = chaves.index(chave)
        inicio, fim = self._inicio_coluna(indice), self._inicio_coluna(indice + 1)
        total = max(sum(self._larguras), self._corpo.winfo_width())
        vista, largura = self._corpo.canvasx(0), self._corpo.winfo_width()
        if inicio < vista:
            self._rolar_horizontal("moveto", inicio / total)
        elif fim > vista + largura:
            self._rolar_horizontal("moveto", max(0, fim - largura) / total)

    def _abrir_editor(self, posicao: int, chave: str, texto_inicial: str | None = None) -> None:
        if self._editor is not None:
            self._confirmar_edicao(devolver_foco=False)
        if not 0 <= posicao < len(self._linhas):
            return
        linha, definicao = self._linhas[posicao], self._definicao
        self._definir_atual(linha.item)
        self._coluna_atual = chave
        if not definicao.pode_editar(linha):
            self._redesenhar_corpo_visivel()
            if self._ao_avisar:
                self._ao_avisar("Este PDF já foi renomeado: os campos não podem mais ser "
                                "alterados.")
            return
        self._garantir_visivel(posicao)
        self._garantir_coluna_visivel(chave)
        self._redesenhar_corpo_visivel()
        chaves = [c.chave for c in self.colunas]
        if chave not in chaves:
            return
        indice = chaves.index(chave)
        x = self._inicio_coluna(indice) - self._corpo.canvasx(0)
        y = posicao * px(ALTURA_LINHA) - self._corpo.canvasy(0)
        variavel = tk.StringVar(self, value=definicao.valor_editavel(linha, chave))
        validar = (self.register(lambda texto: definicao.aceita(chave, texto)), "%P")
        entrada = ttk.Entry(self._corpo, textvariable=variavel, style="Celula.SPTA.TEntry",
                            font=tema.fonte("tabela"), validate="key", validatecommand=validar)
        entrada.place(x=x, y=y, width=self._larguras[indice], height=px(ALTURA_LINHA))
        self._editor = {"entrada": entrada, "variavel": variavel, "linha": linha,
                        "item": linha.item, "chave": chave, "original": variavel.get(),
                        "posicao": posicao}

        def transformar(*_argumentos) -> None:
            atual = variavel.get()
            if (novo := definicao.transformar(chave, atual)) != atual:
                variavel.set(novo)

        variavel.trace_add("write", transformar)
        for tecla in ("<Return>", "<KP_Enter>"):
            entrada.bind(tecla, lambda _e: self._confirmar_e_mover(linhas=1))
        entrada.bind("<Tab>", lambda _e: self._confirmar_e_mover(colunas=1))
        entrada.bind("<Shift-Tab>", lambda _e: self._confirmar_e_mover(colunas=-1))
        entrada.bind("<Down>", lambda _e: self._confirmar_e_mover(linhas=1, abrir=False))
        entrada.bind("<Up>", lambda _e: self._confirmar_e_mover(linhas=-1, abrir=False))
        entrada.bind("<Escape>", lambda _e: self._cancelar_edicao())
        entrada.bind("<FocusOut>", lambda _e: self.after_idle(
            lambda: self._confirmar_se_saiu(entrada)))
        colar_limpo(entrada, lambda texto: definicao.limpar(chave, texto), self._ao_avisar)
        entrada.focus_set()
        if texto_inicial is not None:
            if definicao.aceita(chave, texto_inicial):
                variavel.set(definicao.transformar(chave, texto_inicial))
            elif self._ao_avisar:
                limpo, motivo = definicao.limpar(chave, texto_inicial)
                variavel.set(definicao.transformar(chave, limpo))
                if motivo:
                    self._ao_avisar(f"{self._titulo(chave)}: {motivo}.")
            entrada.icursor("end")
        else:
            entrada.select_range(0, "end")
            entrada.icursor("end")

    def _titulo(self, chave: str) -> str:
        coluna = self._config.por_chave.get(chave)
        return coluna.titulo if coluna else chave

    def _confirmar_se_saiu(self, entrada: tk.Misc) -> None:
        if self._editor is None or self._editor["entrada"] is not entrada:
            return
        try:
            foco = self.focus_get()
        except (KeyError, tk.TclError):
            foco = None
        if foco is None:  # a janela perdeu o foco (Alt+Tab): continua editando, como no Excel
            return
        if foco is not entrada:
            self._confirmar_edicao(devolver_foco=False)

    def _confirmar_edicao(self, devolver_foco: bool = True) -> dict | None:
        """Fecha o editor e entrega o valor à página (se mudou)."""
        editor, self._editor = self._editor, None
        if editor is None:
            return None
        valor = editor["variavel"].get()
        entrada = editor["entrada"]
        if entrada.winfo_exists():
            entrada.destroy()
        if devolver_foco:
            self._corpo.focus_set()
        if valor != editor["original"] and self._ao_editar_celula:
            self._ao_editar_celula(editor["linha"], editor["chave"], valor)
        if self.winfo_exists():
            self._redesenhar_corpo_visivel()
        return editor

    def _cancelar_edicao(self) -> str:
        editor, self._editor = self._editor, None
        if editor is not None and editor["entrada"].winfo_exists():
            editor["entrada"].destroy()
        self._corpo.focus_set()
        self._redesenhar_corpo_visivel()
        return "break"

    def _confirmar_e_mover(self, linhas: int = 0, colunas: int = 0, abrir: bool = True) -> str:
        editor = self._confirmar_edicao()
        if editor is None or not self._linhas:
            return "break"
        posicao = next((n for n, linha in enumerate(self._linhas)
                        if linha.item is editor["item"]), None)
        if posicao is None:  # a linha saiu do filtro: a de baixo subiu para o lugar dela
            posicao = editor["posicao"] - (1 if linhas > 0 else 0)
        chave = editor["chave"]
        editaveis = self._editaveis_visiveis()
        if colunas and chave in editaveis:
            indice = editaveis.index(chave) + colunas
            if indice >= len(editaveis):
                indice, linhas = 0, 1
            elif indice < 0:
                indice, linhas = len(editaveis) - 1, -1
            chave = editaveis[indice]
        destino = posicao + linhas
        self._coluna_atual = chave
        if 0 <= destino < len(self._linhas):
            if abrir:
                self._abrir_editor(destino, chave)
            else:
                self._ir_para(destino)
        else:
            self._redesenhar_corpo_visivel()
        return "break"
