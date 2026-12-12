"""=================================================================================================
 *  SPTA | paginas/lancamentos — busca de lançamentos e exportações dos valores dos extratos
 *  Busca     → texto (descrição/documento) ou valor (65,62 acha débito e crédito), período
 *  Saldos    → aviso quando algum saldo não emenda com o dia anterior (continuidade)
 *  Exportar  → relatório de saldos (XLSX), OFX por conta e CSV de lançamentos (período)
 *  Obs: valores gravados ao processar ou por "Importar pasta organizada" (extratos antigos).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from spta import relatorios, valores
from spta.bancos import BANCO_PADRAO
from spta.interface import tema
from spta.interface.cli import interpretar_valor
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina
from spta.interface.paginas._consulta import grade
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px

COLUNAS = [("data", "Data", 90), ("banco", "Banco", 60), ("conta", "Conta", 100),
           ("valor", "Valor", 120), ("descricao", "Descrição", 300),
           ("documento", "Documento", 160), ("arquivo", "Arquivo", 300)]


def _data(texto: str) -> date | None:
    """'' → None; DD/MM/AAAA → date; inválida → ValueError."""
    texto = texto.strip()
    return datetime.strptime(texto, "%d/%m/%Y").date() if texto else None


class PaginaLancamentos(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._executor = ExecutorEmSegundoPlano(self)
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        cabecalho = cabecalho_pagina(
            self, "Lançamentos",
            "Procure lançamentos dos extratos processados pelo texto ou pelo valor e exporte "
            "saldos e lançamentos (XLSX, OFX para o ERP, CSV).")
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(24), px(12)))
        self._botao_importar = Botao(cabecalho.acoes, "Importar pasta organizada…",
                                     self._importar, icone="pasta")
        self._botao_importar.pack(side="right")

        filtros = Cartao(self)
        filtros.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(12)))
        self._montar_filtros(filtros.conteudo)

        resultado = Cartao(self, expandir_altura=True)
        resultado.grid(row=2, column=0, sticky="nsew", padx=px(MARGEM_PAGINA),
                       pady=(0, px(16)))
        corpo = resultado.conteudo
        corpo.rowconfigure(1, weight=1)
        corpo.columnconfigure(0, weight=1)
        self._situacao = tk.Label(corpo, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("texto"), anchor="w", justify="left",
                                  wraplength=px(1000))
        self._situacao.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(8)))
        self._grade = grade(corpo, COLUNAS, altura=14, linha=1)
        self._grade.tag_configure("debito", foreground=tema.VERMELHO)
        self._grade.column("valor", anchor="e")

    def _montar_filtros(self, pai: tk.Frame) -> None:
        self._termo, self._de, self._ate = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for coluna, (rotulo, variavel, largura) in enumerate((
                ("Texto ou valor", self._termo, 34), ("De (DD/MM/AAAA)", self._de, 14),
                ("Até (DD/MM/AAAA)", self._ate, 14))):
            tk.Label(pai, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO,
                     font=tema.fonte("texto_negrito"), anchor="w").grid(
                row=0, column=coluna, sticky="w", padx=(0, px(12)))
            entrada = ttk.Entry(pai, textvariable=variavel, style="SPTA.TEntry",
                                font=tema.fonte("texto"), width=largura)
            entrada.grid(row=1, column=coluna, sticky="w", padx=(0, px(12)), pady=(px(2), 0))
            entrada.bind("<Return>", lambda _e: self.buscar())
        self._botao_buscar = Botao(pai, "Buscar", self.buscar, icone="pesquisa",
                                   variante="primario", fundo_externo=tema.BRANCO, altura=28)
        self._botao_buscar.grid(row=1, column=3, sticky="w")
        exportar = tk.Frame(pai, bg=tema.BRANCO)
        exportar.grid(row=2, column=0, columnspan=4, sticky="w", pady=(px(12), 0))
        tk.Label(exportar, text="Exportar o período:", bg=tema.BRANCO,
                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("texto")).pack(side="left")
        self._botoes_exportar = [
            Botao(exportar, texto, comando, icone="exportar", fundo_externo=tema.BRANCO,
                  altura=28)
            for texto, comando in (("Saldos (XLSX)", lambda: self._exportar("xlsx")),
                                   ("OFX por conta", lambda: self._exportar("ofx")),
                                   ("Lançamentos (CSV)", lambda: self._exportar("csv")))]
        for botao in self._botoes_exportar:
            botao.pack(side="left", padx=(px(8), 0))

    # ===================================================================== ações
    def _periodo(self) -> relatorios.Periodo | None:
        try:
            return relatorios.Periodo(_data(self._de.get()), _data(self._ate.get()))
        except ValueError:
            messagebox.showerror("SPTA", "Data inválida: use DD/MM/AAAA (ou deixe vazio).",
                                 parent=self)
            return None

    def _ocupado(self, ocupado: bool) -> None:
        for botao in (self._botao_buscar, self._botao_importar, *self._botoes_exportar):
            botao.habilitar(not ocupado)

    def _rodar(self, tarefa, ao_concluir) -> None:
        def concluir(resultado) -> None:
            self._ocupado(False)
            ao_concluir(resultado)

        def falhar(erro: BaseException) -> None:
            self._ocupado(False)
            self._situacao.configure(text=f"Falhou: {erro}", fg=tema.VERMELHO)

        if self._executor.executar(tarefa, concluir, falhar):
            self._ocupado(True)

    def atualizar(self) -> None:
        """Ao abrir a página: mostra os lançamentos mais recentes."""
        self.buscar()

    def buscar(self) -> None:
        periodo = self._periodo()
        if periodo is None:
            return
        termo = self._termo.get().strip()
        valor = interpretar_valor(termo) if termo else None

        def tarefa():
            encontrados = valores.consultar_lancamentos(
                texto="" if valor is not None else termo, valor=valor, desde=periodo.desde,
                ate=periodo.ate)
            return encontrados, valores.conferir_continuidade(periodo.desde, periodo.ate)

        self._rodar(tarefa, self._mostrar)

    def _mostrar(self, resultado) -> None:
        encontrados, divergencias = resultado
        self._grade.delete(*self._grade.get_children())
        for r in encontrados:
            self._grade.insert("", "end", tags=("debito",) if r.valor < 0 else (), values=(
                f"{r.data:%d/%m/%Y}", r.banco, r.conta, valores.formatar_valor(r.valor),
                r.descricao, r.documento, r.caminho))
        texto = f"{len(encontrados)} lançamento(s)"
        if len(encontrados) >= valores.LIMITE_PADRAO:
            texto += f" (mostrando os {valores.LIMITE_PADRAO} mais recentes; refine a busca)"
        if divergencias:
            texto += (f" · ATENÇÃO: {len(divergencias)} saldo(s) não emendam com o dia "
                      f"anterior — {divergencias[0]}")
        self._situacao.configure(text=texto,
                                 fg=tema.VERMELHO if divergencias else tema.TEXTO_SECUNDARIO)

    def _exportar(self, tipo: str) -> None:
        periodo = self._periodo()
        if periodo is None:
            return
        if tipo == "ofx":
            destino = filedialog.askdirectory(parent=self, title="Pasta para os arquivos OFX")
        else:
            extensao = ".xlsx" if tipo == "xlsx" else ".csv"
            destino = filedialog.asksaveasfilename(
                parent=self, defaultextension=extensao,
                initialfile=f"SPTA_{'saldos' if tipo == 'xlsx' else 'lancamentos'}{extensao}",
                filetypes=[("Planilha" if tipo == "xlsx" else "CSV", f"*{extensao}")])
        if not destino:
            return
        caminho = Path(destino)

        def tarefa() -> str:
            if tipo == "xlsx":
                linhas = relatorios.exportar_saldos_xlsx(caminho, periodo)
                return f"Relatório de saldos gravado ({linhas} linha(s)): {caminho}"
            if tipo == "ofx":
                arquivos = relatorios.exportar_ofx(caminho, periodo)
                return f"{len(arquivos)} arquivo(s) OFX gravado(s) em {caminho}"
            linhas = relatorios.exportar_lancamentos_csv(caminho, periodo)
            return f"{linhas} lançamento(s) gravado(s): {caminho}"

        self._rodar(tarefa, lambda texto: self._situacao.configure(text=texto,
                                                                  fg=tema.VERDE))

    def _importar(self) -> None:
        pasta = filedialog.askdirectory(
            parent=self, title="Pasta já organizada (ex.: ...\\001\\EXTRATO)")
        if not pasta:
            return
        if not messagebox.askyesno(
                "SPTA", f"Ler os extratos de {pasta} (com subpastas) e gravar os valores?\n\n"
                        "Nenhum arquivo é alterado. Pode ser repetido sem duplicar.",
                parent=self):
            return

        def concluir(resultado: valores.ResultadoImportacao) -> None:
            self._situacao.configure(
                text=f"Importação: {resultado.arquivos_lidos} arquivo(s) lido(s), "
                     f"{resultado.reconhecidos} extrato(s), {resultado.contas_gravadas} "
                     f"conta(s) com valores.", fg=tema.VERDE)
            self.buscar()

        self._rodar(lambda: valores.importar_pasta(Path(pasta), BANCO_PADRAO), concluir)
