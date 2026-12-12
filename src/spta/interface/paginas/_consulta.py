"""=================================================================================================
 *  SPTA | paginas/_consulta — peças comuns das telas de consulta (Histórico e Eventos)
 *  Período     → Todo o período | Hoje | 7 dias | 30 dias | Personalizado (De/Até dd/mm/aaaa)
 *  Paginação   → "Página X de Y" com Anterior/Próxima (o banco devolve uma página por vez)
 *  Grade       → ttk.Treeview com rolagem vertical e horizontal
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from tkinter import ttk

from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.tema import px

TODO_PERIODO, HOJE, SETE_DIAS, TRINTA_DIAS, PERSONALIZADO = (
    "Todo o período", "Hoje", "Últimos 7 dias", "Últimos 30 dias", "Personalizado")
PERIODOS = (TODO_PERIODO, HOJE, SETE_DIAS, TRINTA_DIAS, PERSONALIZADO)
FORMATO_DATA = "%d/%m/%Y"
FORMATO_DATA_HORA = "%d/%m/%Y %H:%M:%S"
ATRASO_PESQUISA_MS = 300


def ler_data(texto: str) -> date | None:
    """'' → None; 'dd/mm/aaaa' → date; qualquer outra coisa → ValueError."""
    texto = texto.strip()
    if not texto:
        return None
    return datetime.strptime(texto, FORMATO_DATA).date()


def intervalo_do_periodo(periodo: str, de: str = "", ate: str = "",
                         hoje: date | None = None) -> tuple[date | None, date | None]:
    """(início, fim) inclusivos. Datas personalizadas inválidas → ValueError."""
    hoje = hoje or date.today()
    if periodo == HOJE:
        return hoje, hoje
    if periodo == SETE_DIAS:
        return hoje - timedelta(days=6), hoje
    if periodo == TRINTA_DIAS:
        return hoje - timedelta(days=29), hoje
    if periodo == PERSONALIZADO:
        inicio, fim = ler_data(de), ler_data(ate)
        if inicio and fim and inicio > fim:
            raise ValueError("a data inicial é depois da final")
        return inicio, fim
    return None, None


def rotulo(pai: tk.Misc, texto: str, fundo: str | None = None) -> tk.Label:
    return tk.Label(pai, text=texto, bg=fundo or tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                    font=tema.fonte("pequeno"))


def combo(pai: tk.Misc, variavel: tk.StringVar, valores: Sequence[str], largura: int = 16,
          ao_mudar: Callable[[], None] | None = None) -> ttk.Combobox:
    caixa = ttk.Combobox(pai, textvariable=variavel, values=list(valores), state="readonly",
                         width=largura, style="SPTA.TCombobox", font=tema.fonte("texto"))
    if ao_mudar:
        caixa.bind("<<ComboboxSelected>>", lambda _e: (caixa.selection_clear(), ao_mudar()))
    return caixa


class CampoPeriodo(tk.Frame):
    """Período + campos De/Até (habilitados só em "Personalizado")."""

    def __init__(self, master: tk.Misc, ao_mudar: Callable[[], None]) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self.periodo = tk.StringVar(value=TODO_PERIODO)
        self.de, self.ate = tk.StringVar(), tk.StringVar()
        self._ao_mudar = ao_mudar
        rotulo(self, "Período").pack(side="left", padx=(0, px(6)))
        combo(self, self.periodo, PERIODOS, 16, self._mudou_periodo).pack(side="left")
        self._campos = []
        for texto, variavel in (("De", self.de), ("Até", self.ate)):
            rotulo(self, texto).pack(side="left", padx=(px(10), px(6)))
            campo = ttk.Entry(self, textvariable=variavel, width=11, style="SPTA.TEntry",
                              font=tema.fonte("texto"))
            campo.pack(side="left")
            campo.bind("<Return>", lambda _e: ao_mudar())
            campo.bind("<FocusOut>", lambda _e: ao_mudar())
            self._campos.append(campo)
        self._mudou_periodo(avisar=False)

    def _mudou_periodo(self, avisar: bool = True) -> None:
        personalizado = self.periodo.get() == PERSONALIZADO
        for campo in self._campos:
            campo.state(["!disabled"] if personalizado else ["disabled"])
        if not personalizado:
            inicio, fim = intervalo_do_periodo(self.periodo.get())
            self.de.set(inicio.strftime(FORMATO_DATA) if inicio else "")
            self.ate.set(fim.strftime(FORMATO_DATA) if fim else "")
        if avisar:
            self._ao_mudar()

    def intervalo(self) -> tuple[date | None, date | None]:
        return intervalo_do_periodo(self.periodo.get(), self.de.get(), self.ate.get())

    def limpar(self) -> None:
        self.periodo.set(TODO_PERIODO)
        self._mudou_periodo(avisar=False)

    def estado(self) -> tuple[str, str, str]:
        return self.periodo.get(), self.de.get(), self.ate.get()

    def restaurar(self, estado: tuple[str, str, str]) -> None:
        self.periodo.set(estado[0])
        self._mudou_periodo(avisar=False)
        self.de.set(estado[1])
        self.ate.set(estado[2])


class Paginacao(tk.Frame):
    def __init__(self, master: tk.Misc, ao_mudar: Callable[[int], None],
                 fundo: str | None = None) -> None:
        fundo = fundo or tema.BRANCO
        super().__init__(master, bg=fundo)
        self._ao_mudar = ao_mudar
        self.pagina = 0
        self._paginas = 1
        self._texto = tk.Label(self, text="", bg=fundo, fg=tema.TEXTO_SECUNDARIO,
                               font=tema.fonte("pequeno"))
        self._texto.pack(side="left")
        self._proxima = Botao(self, "Próxima", lambda: self._ir(+1), fundo_externo=fundo,
                              altura=28)
        self._proxima.pack(side="right")
        self._anterior = Botao(self, "Anterior", lambda: self._ir(-1), fundo_externo=fundo,
                               altura=28)
        self._anterior.pack(side="right", padx=(0, px(6)))

    def atualizar(self, pagina: int, total: int, tamanho: int, rotulo_itens: str) -> None:
        self.pagina = pagina
        self._paginas = max(1, -(-total // tamanho))
        self._texto.configure(text=f"{total} {rotulo_itens}  ·  página {pagina + 1} de "
                                   f"{self._paginas}")
        self._anterior.habilitar(pagina > 0)
        self._proxima.habilitar(pagina + 1 < self._paginas)

    def _ir(self, passo: int) -> None:
        destino = self.pagina + passo
        if 0 <= destino < self._paginas:
            self._ao_mudar(destino)


def grade(pai: tk.Misc, colunas: Sequence[tuple[str, str, int]], altura: int = 8,
          linha: int = 0) -> ttk.Treeview:
    """Treeview com rolagem; ``colunas`` = [(id, título, largura)]. Ocupa ``linha`` e a
    seguinte (rolagem horizontal) do grid de ``pai``, colunas 0 e 1."""
    arvore = ttk.Treeview(pai, columns=[c[0] for c in colunas], show="headings",
                          style="SPTA.Treeview", height=altura, selectmode="browse")
    for chave, titulo, largura in colunas:
        arvore.heading(chave, text=titulo, anchor="w")
        arvore.column(chave, width=px(largura), minwidth=px(50), stretch=True, anchor="w")
    vertical = ttk.Scrollbar(pai, orient="vertical", command=arvore.yview)
    horizontal = ttk.Scrollbar(pai, orient="horizontal", command=arvore.xview)
    arvore.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    arvore.grid(row=linha, column=0, sticky="nsew")
    vertical.grid(row=linha, column=1, sticky="ns")
    horizontal.grid(row=linha + 1, column=0, sticky="ew")
    arvore.tag_configure("aviso", foreground=tema.LARANJA)
    arvore.tag_configure("erro", foreground=tema.VERMELHO)
    arvore.tag_configure("neutro", foreground=tema.TEXTO_SECUNDARIO)
    return arvore


def adiar(widget: tk.Misc, chave: str, acao: Callable[[], None],
          atraso: int = ATRASO_PESQUISA_MS) -> None:
    """Executa ``acao`` só quando o usuário para de digitar (um agendamento por chave)."""
    pendente = getattr(widget, chave, None)
    if pendente:
        widget.after_cancel(pendente)
    setattr(widget, chave, widget.after(atraso, lambda: (setattr(widget, chave, None),
                                                         acao())))
