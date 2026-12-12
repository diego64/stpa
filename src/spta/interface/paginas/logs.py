"""=================================================================================================
 *  SPTA | paginas/logs — Eventos do sistema (banco local) e logs CSV (SPTA_log_*.csv)
 *  Abas  → "Eventos do sistema" (padrão) | "Arquivos CSV" (um log por processamento)
 *  Abrir no Excel | Abrir pasta → pelo programa padrão do Windows
 *  ============================================================================================ """
from __future__ import annotations

import csv
import os
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import (
    MARGEM_PAGINA,
    cabecalho_pagina,
    estado_vazio,
    titulo_secao,
)
from spta.interface.paginas.eventos import VisaoEventos
from spta.interface.tema import px
from spta.relatorio import PREFIXO_LOG, SEPARADOR_CSV

ABA_EVENTOS, ABA_CSV = "eventos", "csv"
LARGURA_COLUNAS_LOG = {"arquivo_original": 340, "arquivo_novo": 340, "layout": 80,
                       "status": 110, "avisos": 420}


def ler_log(caminho: Path) -> tuple[list[str], list[list[str]]]:
    with open(caminho, newline="", encoding="utf-8-sig") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=SEPARADOR_CSV))
    return (linhas[0], linhas[1:]) if linhas else ([], [])


def logs_nas_pastas(pastas: set[Path]) -> list[Path]:
    encontrados = {log for pasta in pastas if pasta.is_dir()
                   for log in pasta.glob(f"{PREFIXO_LOG}*.csv")}
    return sorted(encontrados, key=lambda p: p.stat().st_mtime, reverse=True)


def abrir_no_sistema(caminho: Path) -> None:
    if sys.platform == "win32":
        os.startfile(caminho)  # noqa: S606 - abre com o programa padrão do Windows


class PaginaLogs(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._pastas: set[Path] = set()
        self._logs: list[Path] = []
        self._log_atual: Path | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        cabecalho = cabecalho_pagina(self, "Logs",
                                     "Eventos do sistema (análises, processamentos, erros e "
                                     "avisos) e os registros CSV gravados em cada pasta.")
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(16), px(10)))
        Botao(cabecalho.acoes, "Abrir log CSV...", self._escolher_log, icone="abrir").pack(
            side="right")
        Botao(cabecalho.acoes, "Atualizar", self.atualizar, icone="reanalisar").pack(
            side="right", padx=(0, px(10)))

        abas = tk.Frame(self, bg=tema.FUNDO)
        abas.grid(row=1, column=0, sticky="w", padx=px(MARGEM_PAGINA), pady=(0, px(10)))
        self._botoes_aba = {
            ABA_EVENTOS: Botao(abas, "Eventos do sistema", lambda: self.mostrar_aba(ABA_EVENTOS),
                               icone="logs", altura=28),
            ABA_CSV: Botao(abas, "Arquivos CSV", lambda: self.mostrar_aba(ABA_CSV),
                           icone="documentos", altura=28),
        }
        for botao in self._botoes_aba.values():
            botao.pack(side="left", padx=(0, px(6)))

        self._eventos = VisaoEventos(self)
        corpo = tk.Frame(self, bg=tema.FUNDO)
        corpo.columnconfigure(1, weight=1)
        corpo.rowconfigure(0, weight=1)
        self._visoes = {ABA_EVENTOS: self._eventos, ABA_CSV: corpo}
        for visao in self._visoes.values():
            visao.grid(row=2, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(16)))
        self._criar_lista(corpo)
        self._criar_visualizacao(corpo)
        self.aba = ABA_EVENTOS
        self.mostrar_aba(ABA_EVENTOS)
        self.atualizar()

    def focar_pesquisa(self) -> None:
        """Ctrl+F: abre a aba de eventos (a que tem pesquisa) e foca o campo."""
        self.mostrar_aba(ABA_EVENTOS)
        self._eventos.focar_pesquisa()

    def mostrar_aba(self, aba: str) -> None:
        self.aba = aba
        self._visoes[aba].tkraise()
        for chave, botao in self._botoes_aba.items():
            botao.definir_variante("primario" if chave == aba else "secundario")

    # --- montagem --------------------------------------------------------- #
    def _criar_lista(self, pai: tk.Misc) -> None:
        cartao = Cartao(pai, expandir_altura=True)
        cartao.grid(row=0, column=0, sticky="nsew", padx=(0, px(14)))
        cartao.configure(width=px(330))
        corpo = cartao.conteudo
        corpo.rowconfigure(1, weight=1)
        corpo.columnconfigure(0, weight=1)
        titulo_secao(corpo, "Logs encontrados", "logs").grid(row=0, column=0, sticky="w",
                                                             pady=(0, px(10)))
        self._lista = ttk.Treeview(corpo, columns=("data",), show="tree headings",
                                   style="SPTA.Treeview", selectmode="browse")
        self._lista.heading("#0", text="Arquivo", anchor="w")
        self._lista.heading("data", text="Gravado em", anchor="w")
        self._lista.column("#0", width=px(190))
        self._lista.column("data", width=px(110), stretch=False)
        self._lista.grid(row=1, column=0, sticky="nsew")
        self._lista.bind("<<TreeviewSelect>>", lambda _e: self._ao_escolher_na_lista())

    def _criar_visualizacao(self, pai: tk.Misc) -> None:
        cartao = Cartao(pai, expandir_altura=True)
        cartao.grid(row=0, column=1, sticky="nsew")
        corpo = cartao.conteudo
        corpo.rowconfigure(1, weight=1)
        corpo.columnconfigure(0, weight=1)
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(10)))
        # botões empacotados antes do título para nunca serem espremidos por ele
        self._botao_pasta = Botao(topo, "Abrir pasta", self._abrir_pasta, icone="pasta",
                                  fundo_externo=tema.BRANCO)
        self._botao_pasta.pack(side="right")
        self._botao_abrir = Botao(topo, "Abrir no Excel", self._abrir_log, icone="abrir",
                                  fundo_externo=tema.BRANCO)
        self._botao_abrir.pack(side="right", padx=(0, px(8)))
        textos = tk.Frame(topo, bg=tema.BRANCO)
        textos.pack(side="left", fill="x", expand=True)
        self._titulo_log = tk.Label(textos, text="Nenhum log selecionado", bg=tema.BRANCO,
                                    fg=tema.TEXTO, font=tema.fonte("secao"), anchor="w")
        self._titulo_log.pack(fill="x")
        self._info_log = tk.Label(textos, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("pequeno"), anchor="w")
        self._info_log.pack(fill="x")

        self._vazio = estado_vazio(corpo, "logs", "Nenhum log para mostrar",
                                   "Os logs são gravados na pasta processada a cada "
                                   "execução. Analise ou processe uma pasta (ou use "
                                   "\"Abrir log...\") para consultá-los aqui.")
        self._grade = ttk.Treeview(corpo, show="headings", style="SPTA.Treeview")
        rolagem_v = ttk.Scrollbar(corpo, orient="vertical", command=self._grade.yview)
        rolagem_h = ttk.Scrollbar(corpo, orient="horizontal", command=self._grade.xview)
        self._grade.configure(yscrollcommand=rolagem_v.set, xscrollcommand=rolagem_h.set)
        self._widgets_grade = [(self._grade, dict(row=1, column=0, sticky="nsew")),
                               (rolagem_v, dict(row=1, column=1, sticky="ns")),
                               (rolagem_h, dict(row=2, column=0, sticky="ew"))]
        self._mostrar_grade(False)

    # --- API (chamada pela janela principal) ------------------------------ #
    def capturar_estado(self) -> dict:
        return {"pastas": set(self._pastas), "log_atual": self._log_atual, "aba": self.aba,
                "eventos": self._eventos.capturar_estado()}

    def restaurar_estado(self, estado: dict) -> None:
        self._eventos.restaurar_estado(estado["eventos"])
        self.mostrar_aba(estado["aba"])
        self._pastas.update(estado["pastas"])
        self.atualizar()
        log = estado["log_atual"]
        if log is not None and log.exists():
            self._mostrar_log(log)

    def registrar_pastas(self, pastas: list[Path]) -> None:
        self._pastas.update(pastas)

    def registrar_logs(self, logs: list[Path]) -> None:
        self._pastas.update(log.parent for log in logs)
        self.atualizar()
        if logs:
            self._mostrar_log(logs[0])

    def atualizar(self) -> None:
        self._eventos.atualizar()
        self._logs = logs_nas_pastas(self._pastas)
        self._lista.delete(*self._lista.get_children())
        for indice, log in enumerate(self._logs):
            data = datetime.fromtimestamp(log.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
            self._lista.insert("", "end", iid=str(indice), text=log.name, values=(data,))
        if self._log_atual is None and self._logs:
            self._mostrar_log(self._logs[0])
        self._atualizar_botoes()

    # --- ações ------------------------------------------------------------ #
    def _ao_escolher_na_lista(self) -> None:
        selecao = self._lista.selection()
        if selecao:
            self._mostrar_log(self._logs[int(selecao[0])])

    def _escolher_log(self) -> None:
        caminho = filedialog.askopenfilename(title="Abrir log do SPTA",
                                             filetypes=[("Log do SPTA", f"{PREFIXO_LOG}*.csv"),
                                                        ("CSV", "*.csv")])
        if caminho:
            self.mostrar_aba(ABA_CSV)
            self.registrar_logs([Path(caminho)])

    def _mostrar_log(self, caminho: Path) -> None:
        try:
            cabecalho, registros = ler_log(caminho)
        except (OSError, csv.Error, UnicodeDecodeError) as erro:
            messagebox.showerror("SPTA", f"Não foi possível ler o log:\n\n{erro}")
            return
        self._log_atual = caminho
        self._titulo_log.configure(text=caminho.name)
        self._info_log.configure(text=f"{len(registros)} registro(s)  ·  {caminho.parent}")
        self._grade.delete(*self._grade.get_children())
        self._grade.configure(columns=cabecalho)
        for coluna in cabecalho:
            self._grade.heading(coluna, text=coluna, anchor="w")
            self._grade.column(coluna, width=px(LARGURA_COLUNAS_LOG.get(coluna, 200)),
                               minwidth=px(60), stretch=True, anchor="w")
        for registro in registros:
            self._grade.insert("", "end", values=registro)
        self._mostrar_grade(True)
        if caminho in self._logs:
            iid = str(self._logs.index(caminho))
            if self._lista.selection() != (iid,):
                self._lista.selection_set(iid)
        self._atualizar_botoes()

    def _mostrar_grade(self, visivel: bool) -> None:
        for widget, posicao in self._widgets_grade:
            if visivel:
                widget.grid(**posicao)
            else:
                widget.grid_remove()
        if visivel:
            self._vazio.grid_remove()
        else:
            self._vazio.grid(row=1, column=0, columnspan=2)

    def _atualizar_botoes(self) -> None:
        tem_log = self._log_atual is not None and sys.platform == "win32"
        self._botao_abrir.habilitar(tem_log)
        self._botao_pasta.habilitar(tem_log)

    def _abrir_log(self) -> None:
        if self._log_atual:
            abrir_no_sistema(self._log_atual)

    def _abrir_pasta(self) -> None:
        if self._log_atual:
            abrir_no_sistema(self._log_atual.parent)
