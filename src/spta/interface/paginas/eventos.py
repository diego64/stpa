"""=================================================================================================
 *  SPTA | paginas/eventos — visão "Eventos do sistema" da tela Logs
 *  Mostra os logs detalhados gravados por spta.eventos (início da aplicação, análises,
 *  processamentos, arquivos processados/copiados/ignorados/duplicados, erros e avisos).
 *  Filtros → pesquisa, nível (INFO/WARNING/ERROR) e período; 100 eventos por página.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from spta import eventos
from spta.interface import tema
from spta.interface.componentes.campo_pesquisa import CampoPesquisa
from spta.interface.componentes.cartao import Cartao
from spta.interface.componentes.detalhes import abrir_campos
from spta.interface.paginas._consulta import (
    FORMATO_DATA_HORA,
    CampoPeriodo,
    Paginacao,
    adiar,
    combo,
    grade,
    rotulo,
)
from spta.interface.tema import px

TODOS_NIVEIS = "Todos os níveis"
ROTULOS_EVENTO = {
    eventos.APLICACAO_INICIO: "Início da aplicação",
    eventos.ANALISE_INICIO: "Início da análise", eventos.ANALISE_FIM: "Fim da análise",
    eventos.PROCESSAMENTO_INICIO: "Início do processamento",
    eventos.PROCESSAMENTO_FIM: "Fim do processamento",
    eventos.ARQUIVO_PROCESSADO: "Arquivo processado", eventos.ARQUIVO_COPIADO: "Arquivo copiado",
    eventos.ARQUIVO_IGNORADO: "Arquivo ignorado", eventos.ARQUIVO_DUPLICADO: "Arquivo duplicado",
    eventos.ARQUIVO_BLOQUEADO: "Arquivo bloqueado", eventos.ERRO: "Erro",
    eventos.AVISO: "Aviso", eventos.PROCESSAMENTO_DESFEITO: "Processamento desfeito",
    eventos.CONFIGURACAO_ALTERADA: "Configuração alterada",
    eventos.EXPORTACAO: "Exportação",
    eventos.MONITOR_DETECCAO: "Monitoramento: detecção",
    eventos.MONITOR_ERRO: "Monitoramento: erro",
    eventos.EXTRATO_FALTANDO: "Extrato faltando",
    eventos.NOTIFICACAO: "Notificação",
    eventos.SALDO_DIVERGENTE: "Conferência de saldos",
    eventos.VALORES_IMPORTADOS: "Valores importados",
    eventos.ARQUIVAMENTO: "Arquivamento",
}
COLUNAS = [("momento", "Data/hora", 140), ("nivel", "Nível", 80), ("evento", "Evento", 170),
           ("arquivo", "Arquivo", 260), ("acao", "Ação", 100), ("resultado", "Resultado", 120),
           ("mensagem", "Mensagem", 420), ("execucao", "Processamento", 200)]
TAGS_NIVEL = {eventos.WARNING: ("aviso",), eventos.ERROR: ("erro",)}


class VisaoEventos(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._pesquisa, self._nivel = tk.StringVar(), tk.StringVar(value=TODOS_NIVEIS)
        self._eventos: list[eventos.Evento] = []
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        barra = tk.Frame(self, bg=tema.FUNDO)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, px(10)))
        self._campo_pesquisa = CampoPesquisa(
            barra, self._pesquisa, "Pesquisar evento, arquivo ou mensagem...", largura=300)
        self._campo_pesquisa.pack(side="left")
        rotulo(barra, "Nível").pack(side="left", padx=(px(16), px(6)))
        combo(barra, self._nivel, [TODOS_NIVEIS, *eventos.NIVEIS], 14,
              self._filtrar).pack(side="left")
        self._periodo = CampoPeriodo(barra, self._filtrar)
        self._periodo.pack(side="left", padx=(px(16), 0))
        self._aviso = tk.Label(barra, text="", bg=tema.FUNDO, fg=tema.VERMELHO,
                               font=tema.fonte("pequeno"))
        self._aviso.pack(side="left", padx=(px(12), 0))

        cartao = Cartao(self, expandir_altura=True)
        cartao.grid(row=1, column=0, sticky="nsew")
        corpo = cartao.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(0, weight=1)
        self._grade = grade(corpo, COLUNAS, altura=12, linha=0)
        self._grade.bind("<Double-1>", lambda _e: self._abrir_evento())
        self._paginacao = Paginacao(corpo, self._carregar)
        self._paginacao.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(px(8), 0))
        self._pesquisa.trace_add("write", lambda *_: adiar(self, "_pesquisa_pendente",
                                                           self._filtrar))

    def focar_pesquisa(self) -> None:
        self._campo_pesquisa.focar()

    def _filtro(self) -> eventos.FiltroEventos | None:
        try:
            inicio, fim = self._periodo.intervalo()
        except ValueError as erro:
            self._aviso.configure(text=f"Período inválido (use dd/mm/aaaa): {erro}")
            return None
        self._aviso.configure(text="")
        nivel = "" if self._nivel.get() == TODOS_NIVEIS else self._nivel.get()
        return eventos.FiltroEventos(texto=self._pesquisa.get(), nivel=nivel, inicio=inicio,
                                     fim=fim)

    def atualizar(self) -> None:
        self._carregar(self._paginacao.pagina)

    def _filtrar(self) -> None:
        self._carregar(0)

    def _carregar(self, pagina: int) -> None:
        filtro = self._filtro()
        if filtro is None:
            return
        try:
            self._eventos, total = eventos.buscar(filtro, pagina)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível ler os eventos:\n\n{erro}")
            return
        self._paginacao.atualizar(pagina, total, eventos.TAMANHO_PAGINA, "evento(s)")
        self._grade.delete(*self._grade.get_children())
        for indice, evento in enumerate(self._eventos):
            self._grade.insert("", "end", iid=str(indice), tags=TAGS_NIVEL.get(evento.nivel, ()),
                               values=(evento.momento.strftime(FORMATO_DATA_HORA), evento.nivel,
                                       ROTULOS_EVENTO.get(evento.evento, evento.evento),
                                       evento.arquivo, evento.acao, evento.resultado,
                                       evento.mensagem, evento.execucao_id))

    def _abrir_evento(self) -> None:
        selecao = self._grade.selection()
        if not selecao:
            return
        evento = self._eventos[int(selecao[0])]
        abrir_campos(self, "Detalhes do evento", [
            ("Data/hora", evento.momento.strftime(FORMATO_DATA_HORA)),
            ("Nível", evento.nivel),
            ("Evento", f"{ROTULOS_EVENTO.get(evento.evento, evento.evento)} ({evento.evento})"),
            ("Processamento", evento.execucao_id),
            ("Arquivo", evento.arquivo),
            ("Ação", evento.acao),
            ("Resultado", evento.resultado),
            ("Mensagem técnica", evento.mensagem),
            ("Usuário", evento.usuario),
        ])

    def capturar_estado(self) -> dict:
        return {"pesquisa": self._pesquisa.get(), "nivel": self._nivel.get(),
                "periodo": self._periodo.estado()}

    def restaurar_estado(self, estado: dict) -> None:
        self._pesquisa.set(estado["pesquisa"])
        self._nivel.set(estado["nivel"])
        self._periodo.restaurar(estado["periodo"])
