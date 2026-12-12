"""=================================================================================================
 *  SPTA | paginas/historico — consulta do histórico persistente de processamentos
 *  Filtros   → pesquisa (arquivo, caminho, conta, empresa, contrato, NF, usuário, ID, hash),
 *              período, processo (dados bancários / renomear PDF), banco, layout e status
 *  Execuções → uma linha por clique em Processar, paginadas (50 por vez), mais recente primeiro
 *  Detalhes  → dados da execução selecionada e os arquivos envolvidos (duplo clique: tudo)
 *  Desfazer  → spta.desfazer: confere tudo antes; se não for seguro, mostra o motivo; senão
 *              pede confirmação com a lista dos arquivos e executa em segundo plano
 *  Obs: os dados vêm de spta.historico (banco local SQLite).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

from spta import desfazer, exportacao, historico
from spta.bancos import BANCOS
from spta.interface import tema
from spta.interface.componentes import confirmacao
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.campo_pesquisa import CampoPesquisa
from spta.interface.componentes.cartao import Cartao
from spta.interface.componentes.detalhes import abrir_campos
from spta.interface.componentes.dica import associar_dica
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.paginas._consulta import (
    FORMATO_DATA_HORA,
    CampoPeriodo,
    Paginacao,
    adiar,
    combo,
    grade,
    rotulo,
)
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px

TODOS_BANCOS, TODOS_LAYOUTS, TODOS_STATUS = "Todos os bancos", "Todos os layouts", "Todos"
TODOS_PROCESSOS = "Todos os processos"
PROCESSOS = {rotulo: codigo for codigo, rotulo in historico.ROTULOS_PROCESSO.items()}
NOMES_BANCO = {banco.codigo: banco.nome for banco in BANCOS}
COLUNAS_EXECUCOES = [("data", "Data/hora", 140), ("processo", "Processo", 120),
                     ("tipo", "Tipo", 110),
                     ("usuario", "Usuário", 120),
                     ("banco", "Banco", 130), ("arquivos", "Itens", 60),
                     ("processados", "Processados", 90), ("copiados", "Copiados", 80),
                     ("ignorados", "Ignorados", 80), ("erros", "Erros", 60),
                     ("duplicados", "Duplicados", 85), ("bloqueados", "Bloqueados", 85),
                     ("situacao", "Situação", 230),
                     ("id", "ID", 210)]
COLUNAS_ARQUIVOS = [("original", "Arquivo original", 220), ("final", "Nome final", 130),
                    ("destino", "Caminho final", 300), ("layout", "Layout", 80),
                    ("conta", "Conta", 90), ("status", "Status", 150),
                    ("avisos", "Avisos / erro", 360), ("origem", "Caminho original", 300),
                    ("hash", "SHA-256", 200)]
SEM_EXECUCAO = "Selecione uma execução para ver os arquivos envolvidos."


def _tag_situacao(execucao: historico.Execucao) -> tuple[str, ...]:
    if execucao.situacao in (historico.FALHOU, historico.EM_ANDAMENTO) or execucao.erros:
        return ("erro",)
    if execucao.tipo == historico.DESFAZER or execucao.desfeitos:
        return ("neutro",)
    return ("aviso",) if execucao.duplicados or execucao.com_aviso else ()


def _tag_arquivo(registro: historico.RegistroArquivo) -> tuple[str, ...]:
    if registro.status == "ERRO":
        return ("erro",)
    if registro.status in ("IGNORADO", historico.DESFEITO) or registro.desfeito_em:
        return ("neutro",)
    if registro.status == "BLOQUEADO":
        return ("erro",)
    return ("aviso",) if registro.duplicado else ()


def escolher_destino_exportacao(master: tk.Misc) -> str:
    """Diálogo de salvar (o próprio Windows pede confirmação antes de substituir)."""
    return filedialog.asksaveasfilename(
        parent=master, title="Exportar histórico", defaultextension=".xlsx",
        initialfile=f"SPTA_historico_{datetime.now():%Y%m%d_%H%M%S}.xlsx",
        filetypes=[("Pasta de trabalho do Excel", "*.xlsx"), ("CSV (separado por ;)", "*.csv")])


class PaginaHistorico(tk.Frame):
    def __init__(self, master: tk.Misc, executor: ExecutorEmSegundoPlano) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._executor = executor
        self._pesquisa = tk.StringVar()
        self._banco, self._layout = tk.StringVar(value=TODOS_BANCOS), tk.StringVar(
            value=TODOS_LAYOUTS)
        self._status = tk.StringVar(value=TODOS_STATUS)
        self._processo = tk.StringVar(value=TODOS_PROCESSOS)
        self._execucoes: list[historico.Execucao] = []
        self._arquivos: list[historico.RegistroArquivo] = []
        self._selecionada: str | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=2)
        self.rowconfigure(3, weight=3)

        cabecalho = cabecalho_pagina(self, "Histórico",
                                     "Todos os processamentos realizados, com os arquivos "
                                     "envolvidos. Fica salvo mesmo após fechar o SPTA.")
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(16), px(10)))
        Botao(cabecalho.acoes, "Atualizar", self.atualizar, icone="reanalisar").pack(
            side="right")
        self._botao_exportar = Botao(cabecalho.acoes, "Exportar...", self.exportar,
                                     icone="exportar")
        self._botao_exportar.pack(side="right", padx=(0, px(8)))
        self._botao_arquivar = Botao(cabecalho.acoes, "Arquivar meses...", self.arquivar,
                                     icone="documentos")
        self._botao_arquivar.pack(side="right", padx=(0, px(8)))
        associar_dica(self._botao_arquivar,
                      lambda: "Guarda as pastas MM.AAAA antigas num zip conferido (SHA-256). "
                              "Pode ser desfeito aqui no Histórico.")
        associar_dica(self._botao_exportar,
                      lambda: "Exporta as execuções que atendem aos filtros (todas as páginas) "
                              "e seus arquivos, em XLSX ou CSV.")
        self._criar_filtros()
        self._criar_execucoes()
        self._criar_detalhes()
        self._pesquisa.trace_add("write", lambda *_: adiar(self, "_pesquisa_pendente",
                                                           self._filtrar))

    # --- montagem --------------------------------------------------------- #
    def focar_pesquisa(self) -> None:
        self._campo_pesquisa.focar()

    def _criar_filtros(self) -> None:
        barra = tk.Frame(self, bg=tema.FUNDO)
        barra.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(10)))
        linha1 = tk.Frame(barra, bg=tema.FUNDO)
        linha1.pack(fill="x")
        self._campo_pesquisa = CampoPesquisa(
            linha1, self._pesquisa, "Pesquisar arquivo, conta, empresa, contrato, NF, ID...",
            largura=330)
        self._campo_pesquisa.pack(side="left")
        self._periodo = CampoPeriodo(linha1, self._filtrar)
        self._periodo.pack(side="left", padx=(px(16), 0))
        linha2 = tk.Frame(barra, bg=tema.FUNDO)
        linha2.pack(fill="x", pady=(px(8), 0))
        rotulo(linha2, "Processo").pack(side="left", padx=(0, px(6)))
        combo(linha2, self._processo, [TODOS_PROCESSOS, *PROCESSOS], 18, self._filtrar).pack(
            side="left")
        rotulo(linha2, "Banco").pack(side="left", padx=(px(14), px(6)))
        self._combo_banco = combo(linha2, self._banco, [TODOS_BANCOS], 20, self._filtrar)
        self._combo_banco.pack(side="left")
        rotulo(linha2, "Layout").pack(side="left", padx=(px(14), px(6)))
        self._combo_layout = combo(linha2, self._layout, [TODOS_LAYOUTS], 14, self._filtrar)
        self._combo_layout.pack(side="left")
        rotulo(linha2, "Status do arquivo").pack(side="left", padx=(px(14), px(6)))
        combo(linha2, self._status, [TODOS_STATUS, *historico.ROTULOS_STATUS.values()], 14,
              self._filtrar).pack(side="left")
        Botao(linha2, "Limpar filtros", self.limpar_filtros, icone="fechar", variante="texto",
              altura=28).pack(side="left", padx=(px(14), 0))
        self._aviso_filtro = tk.Label(linha2, text="", bg=tema.FUNDO, fg=tema.VERMELHO,
                                      font=tema.fonte("pequeno"))
        self._aviso_filtro.pack(side="left", padx=(px(12), 0))

    def _criar_execucoes(self) -> None:
        cartao = Cartao(self, expandir_altura=True)
        cartao.grid(row=2, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(10)))
        corpo = cartao.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(1, weight=1)
        titulo_secao(corpo, "Execuções", "historico").grid(row=0, column=0, sticky="w",
                                                           pady=(0, px(8)))
        self._grade_execucoes = grade(corpo, COLUNAS_EXECUCOES, altura=5, linha=1)
        self._grade_execucoes.bind("<<TreeviewSelect>>", lambda _e: self._ao_selecionar())
        self._grade_execucoes.bind("<Double-1>", lambda _e: self._abrir_execucao())
        self._paginacao = Paginacao(corpo, self._ir_para_pagina)
        self._paginacao.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(px(8), 0))

    def _criar_detalhes(self) -> None:
        cartao = Cartao(self, expandir_altura=True)
        cartao.grid(row=3, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(16)))
        corpo = cartao.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(2, weight=1)
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._botao_detalhes = Botao(topo, "Detalhes da execução", self._abrir_execucao,
                                     icone="info", fundo_externo=tema.BRANCO, altura=28)
        self._botao_detalhes.pack(side="right")
        self._botao_desfazer = Botao(topo, "Desfazer processamento", self.desfazer,
                                     icone="desfazer", variante="perigo",
                                     fundo_externo=tema.BRANCO, altura=28)
        self._botao_desfazer.pack(side="right", padx=(0, px(8)))
        titulo_secao(topo, "Arquivos envolvidos", "documentos").pack(side="left")
        self._resumo = tk.Label(corpo, text=SEM_EXECUCAO, bg=tema.BRANCO,
                                fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"),
                                anchor="w", justify="left")
        self._resumo.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(px(6), px(8)))
        self._grade_arquivos = grade(corpo, COLUNAS_ARQUIVOS, altura=6, linha=2)
        self._grade_arquivos.bind("<Double-1>", lambda _e: self._abrir_arquivo())
        self._botao_detalhes.habilitar(False)
        self._botao_desfazer.habilitar(False)

    # --- dados ------------------------------------------------------------ #
    def _filtro(self) -> historico.FiltroHistorico | None:
        try:
            inicio, fim = self._periodo.intervalo()
        except ValueError as erro:
            self._aviso_filtro.configure(text=f"Período inválido (use dd/mm/aaaa): {erro}")
            return None
        self._aviso_filtro.configure(text="")
        codigo_banco = next((c for c, n in NOMES_BANCO.items() if n == self._banco.get()),
                            self._banco.get() if self._banco.get() != TODOS_BANCOS else "")
        status = next((c for c, r in historico.ROTULOS_STATUS.items()
                       if r == self._status.get()), "")
        return historico.FiltroHistorico(
            texto=self._pesquisa.get(), inicio=inicio, fim=fim, banco=codigo_banco,
            layout="" if self._layout.get() == TODOS_LAYOUTS else self._layout.get(),
            status=status, processo=PROCESSOS.get(self._processo.get(), ""))

    def atualizar(self) -> None:
        """Recarrega opções de filtro e a página atual (chamado ao abrir a tela)."""
        try:
            bancos, layouts = historico.opcoes_de_filtro()
        except Exception as erro:  # noqa: BLE001 - mostra o problema sem derrubar a tela
            self._resumo.configure(text=f"Histórico indisponível: {erro}")
            return
        self._combo_banco.configure(values=[TODOS_BANCOS, *(NOMES_BANCO.get(c, c)
                                                             for c in bancos)])
        self._combo_layout.configure(values=[TODOS_LAYOUTS, *layouts])
        self._carregar(self._paginacao.pagina)

    def _filtrar(self) -> None:
        self._carregar(0)

    def _ir_para_pagina(self, pagina: int) -> None:
        self._carregar(pagina)

    def _carregar(self, pagina: int) -> None:
        filtro = self._filtro()
        if filtro is None:
            return
        try:
            self._execucoes, total = historico.buscar_execucoes(filtro, pagina)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível ler o histórico:\n\n{erro}")
            return
        self._paginacao.atualizar(pagina, total, historico.TAMANHO_PAGINA, "execução(ões)")
        arvore = self._grade_execucoes
        arvore.delete(*arvore.get_children())
        for execucao in self._execucoes:
            arvore.insert("", "end", iid=execucao.id, tags=_tag_situacao(execucao), values=(
                execucao.iniciada_em.strftime(FORMATO_DATA_HORA), execucao.rotulo_processo,
                execucao.rotulo_tipo,
                execucao.usuario, execucao.banco_nome, execucao.total, execucao.processados,
                execucao.copiados, execucao.ignorados, execucao.erros, execucao.duplicados,
                execucao.bloqueados, execucao.rotulo_situacao, execucao.id))
        if self._selecionada in arvore.get_children():
            arvore.selection_set(self._selecionada)
            arvore.see(self._selecionada)
            self._mostrar_execucao(self._selecionada)  # recarrega (ex.: depois de desfazer)
        else:
            self._mostrar_execucao(None)

    def _ao_selecionar(self) -> None:
        selecao = self._grade_execucoes.selection()
        self._mostrar_execucao(selecao[0] if selecao else None)

    def _execucao(self, execucao_id: str | None) -> historico.Execucao | None:
        return next((e for e in self._execucoes if e.id == execucao_id), None)

    def _mostrar_execucao(self, execucao_id: str | None) -> None:
        self._selecionada = execucao_id
        execucao = self._execucao(execucao_id)
        arvore = self._grade_arquivos
        arvore.delete(*arvore.get_children())
        self._botao_detalhes.habilitar(execucao is not None)
        self._botao_desfazer.habilitar(self._pode_desfazer(execucao))
        if execucao is None:
            self._arquivos = []
            self._resumo.configure(text=SEM_EXECUCAO)
            return
        self._arquivos = historico.arquivos_da_execucao(execucao.id)
        pastas = "; ".join(execucao.raizes)
        self._resumo.configure(
            text=f"{execucao.id}  ·  {execucao.usuario} em {execucao.estacao}  ·  "
                 f"{execucao.rotulo_situacao}  ·  pasta(s): {pastas}")
        for indice, registro in enumerate(self._arquivos):
            arvore.insert("", "end", iid=str(indice), tags=_tag_arquivo(registro), values=(
                registro.nome_original, registro.nome_final or "—",
                registro.caminho_final or "—", registro.layout, registro.conta,
                registro.rotulo_status + (" · desfeito" if registro.desfeito_em else ""),
                " | ".join(filter(None, [registro.erro,
                                                                 *registro.avisos])),
                registro.caminho_original, registro.hash_sha256))

    # --- exportar ----------------------------------------------------------- #
    def exportar(self) -> None:
        filtro = self._filtro()
        if filtro is None or self._executor.ocupado:
            return
        destino = escolher_destino_exportacao(self)
        if not destino:
            return
        self._botao_exportar.habilitar(False)
        self.winfo_toplevel().configure(cursor="watch")
        self._executor.executar(lambda: exportacao.exportar_historico(Path(destino), filtro),
                                lambda total: self._concluir_exportacao(destino, total),
                                self._falhar_exportacao)

    def _concluir_exportacao(self, destino: str, total: tuple[int, int]) -> None:
        self.winfo_toplevel().configure(cursor="")
        self._botao_exportar.habilitar(True)
        messagebox.showinfo("SPTA", f"Exportação concluída: {total[0]} execução(ões) e "
                                    f"{total[1]} arquivo(s).\n\n{destino}")

    def _falhar_exportacao(self, erro: BaseException) -> None:
        self.winfo_toplevel().configure(cursor="")
        self._botao_exportar.habilitar(True)
        messagebox.showerror("SPTA", f"Não foi possível exportar:\n\n{erro}\n\n"
                                     f"Nenhum arquivo parcial foi deixado no destino.")

    # --- desfazer ----------------------------------------------------------- #
    def _pode_desfazer(self, execucao: historico.Execucao | None) -> bool:
        return (execucao is not None and execucao.tipo == historico.PROCESSAMENTO
                and execucao.processados + execucao.copiados > execucao.desfeitos
                and not self._executor.ocupado)

    def desfazer(self) -> None:
        execucao = self._execucao(self._selecionada)
        if not self._pode_desfazer(execucao):
            return
        try:
            plano = desfazer.planejar(execucao.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível conferir o processamento:\n\n{erro}")
            return
        if not plano.permitido:
            motivos = "\n".join(f"• {motivo}" for motivo in plano.bloqueios)
            messagebox.showerror("SPTA", f"Não foi possível desfazer porque:\n\n{motivos}\n\n"
                                         f"Nenhum arquivo foi alterado.")
            return
        if not confirmacao.confirmar_desfazer(self, execucao.id, plano.linhas_confirmacao()):
            return
        self._botao_desfazer.habilitar(False)
        self.winfo_toplevel().configure(cursor="watch")
        self._executor.executar(lambda: desfazer.executar(execucao.id),
                                self._concluir_desfazer, self._falhar_desfazer)

    def _concluir_desfazer(self, resultado: desfazer.ResultadoDesfazer) -> None:
        self.winfo_toplevel().configure(cursor="")
        if resultado.erros:
            detalhes = "\n".join(f"• {erro}" for erro in resultado.erros)
            messagebox.showerror("SPTA", f"{resultado.desfeitos} arquivo(s) devolvido(s), mas "
                                         f"houve erro em {len(resultado.erros)}:\n\n{detalhes}"
                                         f"\n\nTudo foi registrado no histórico "
                                         f"({resultado.execucao_id}).")
        else:
            messagebox.showinfo("SPTA", f"Processamento desfeito: {resultado.desfeitos} "
                                        f"arquivo(s) de volta ao caminho original.\n\n"
                                        f"Registrado no histórico ({resultado.execucao_id}).")
        self.atualizar()

    def _falhar_desfazer(self, erro: BaseException) -> None:
        self.winfo_toplevel().configure(cursor="")
        prefixo = ("Não foi possível desfazer porque: " if isinstance(erro, ValueError)
                   else "Erro ao desfazer: ")
        messagebox.showerror("SPTA", f"{prefixo}{erro}\n\nConsulte o histórico e os eventos.")
        self.atualizar()

    # --- arquivamento -------------------------------------------------------- #
    def arquivar(self) -> None:
        from spta import arquivamento

        if self._executor.ocupado:
            return
        pasta = filedialog.askdirectory(parent=self, title="Pasta com os meses (MM.AAAA)")
        if not pasta:
            return
        raiz = Path(pasta)
        manter = arquivamento.MESES_MANTIDOS
        meses = arquivamento.meses_arquivaveis(raiz, manter)
        if not meses:
            messagebox.showinfo("SPTA", f"Nada a arquivar em {raiz}.\n\nSó entram as pastas "
                                        f"MM.AAAA anteriores aos últimos {manter} meses.",
                                parent=self)
            return
        lista = "\n".join(f"• {p.name}  →  {p.name}.zip" for p in meses)
        if not messagebox.askyesno(
                "SPTA", f"Arquivar {len(meses)} mês(es) de {raiz}?\n\n{lista}\n\nCada zip é "
                        f"conferido (SHA-256) antes de apagar os originais. Pode ser desfeito "
                        f"aqui no Histórico.", parent=self):
            return
        self._botao_arquivar.habilitar(False)
        self.winfo_toplevel().configure(cursor="watch")
        self._executor.executar(
            lambda: (len(meses), arquivamento.arquivar_antigos(raiz, manter)),
            self._concluir_arquivamento, self._falhar_arquivamento)

    def _concluir_arquivamento(self, resultado) -> None:
        esperados, resultados = resultado
        self.winfo_toplevel().configure(cursor="")
        self._botao_arquivar.habilitar(True)
        linhas = "\n".join(f"• {r.zip.name}: {r.arquivos} arquivo(s), {r.economia:.0%} menor"
                           + (f" ({len(r.mantidos)} mantido(s) na pasta)" if r.mantidos else "")
                           for r in resultados)
        falhas = esperados - len(resultados)
        texto = f"Arquivamento concluído:\n\n{linhas}" if resultados else "Nada arquivado."
        if falhas:
            texto += f"\n\n{falhas} mês(es) não arquivado(s): veja Logs → Eventos."
        (messagebox.showwarning if falhas else messagebox.showinfo)("SPTA", texto, parent=self)
        self.atualizar()

    def _falhar_arquivamento(self, erro: BaseException) -> None:
        self.winfo_toplevel().configure(cursor="")
        self._botao_arquivar.habilitar(True)
        messagebox.showerror("SPTA", f"Erro ao arquivar: {erro}\n\nOs originais não foram "
                                     f"apagados sem conferência.", parent=self)
        self.atualizar()

    # --- janelas de detalhe ------------------------------------------------- #
    def _abrir_execucao(self) -> None:
        execucao = self._execucao(self._selecionada)
        if execucao is None:
            return
        concluida = (execucao.concluida_em.strftime(FORMATO_DATA_HORA)
                     if execucao.concluida_em else "—")
        abrir_campos(self, "Detalhes da execução", [
            ("ID", execucao.id),
            ("Início", execucao.iniciada_em.strftime(FORMATO_DATA_HORA)),
            ("Conclusão", concluida),
            ("Situação", execucao.rotulo_situacao),
            ("Usuário", f"{execucao.usuario} (estação {execucao.estacao})"),
            ("Processo", execucao.rotulo_processo),
            ("Banco", execucao.banco_nome),
            ("Pastas", "\n".join(execucao.raizes)),
            ("Resultado", f"{execucao.total} item(ns): {execucao.processados} processado(s), "
                          f"{execucao.copiados} copiado(s), {execucao.ignorados} ignorado(s), "
                          f"{execucao.erros} erro(s), {execucao.duplicados} duplicado(s), "
                          f"{execucao.com_aviso} com aviso"),
            ("Tipo", execucao.rotulo_tipo
             + (f" de {execucao.execucao_origem}" if execucao.execucao_origem else "")),
            ("Nomenclatura", execucao.regra_nomenclatura
             or ("Padrão SPTA (anterior às regras configuráveis)"
                 if execucao.tipo == historico.PROCESSAMENTO else "")),
            ("Logs CSV", "\n".join(execucao.logs_csv)),
            ("Versão do SPTA", execucao.versao_app),
        ])

    def _abrir_arquivo(self) -> None:
        selecao = self._grade_arquivos.selection()
        if not selecao:
            return
        registro = self._arquivos[int(selecao[0])]
        abrir_campos(self, "Detalhes do arquivo", [
            ("Status", registro.rotulo_status),
            ("Ação", registro.acao),
            ("Arquivo original", registro.nome_original),
            ("Caminho original", registro.caminho_original),
            ("Nome final", registro.nome_final),
            ("Caminho final", registro.caminho_final),
            ("Layout", registro.layout),
            ("Empresa", registro.empresa),
            ("Contrato / medição / NF", " / ".join(filter(None, [
                registro.contrato, registro.medicao, registro.nota_fiscal]))),
            ("Agência / conta", " / ".join(filter(None, [registro.agencia, registro.conta]))),
            ("Erro", registro.erro),
            ("Avisos", "\n".join(registro.avisos)),
            ("SHA-256", registro.hash_sha256),
            ("Tamanho", f"{registro.tamanho} bytes" if registro.tamanho is not None else ""),
            ("Desfeito em", f"{registro.desfeito_em} (ver execução de desfazer)"
             if registro.desfeito_em else ""),
            ("Execução", registro.execucao_id),
        ])

    # --- filtros / estado ------------------------------------------------------ #
    def limpar_filtros(self) -> None:
        self._pesquisa.set("")
        self._banco.set(TODOS_BANCOS)
        self._layout.set(TODOS_LAYOUTS)
        self._status.set(TODOS_STATUS)
        self._processo.set(TODOS_PROCESSOS)
        self._periodo.limpar()
        self._filtrar()

    def capturar_estado(self) -> dict:
        return {"pesquisa": self._pesquisa.get(), "banco": self._banco.get(),
                "layout": self._layout.get(), "status": self._status.get(),
                "processo": self._processo.get(), "periodo": self._periodo.estado(),
                "pagina": self._paginacao.pagina,
                "selecionada": self._selecionada}

    def restaurar_estado(self, estado: dict) -> None:
        self._pesquisa.set(estado["pesquisa"])
        self._banco.set(estado["banco"])
        self._layout.set(estado["layout"])
        self._status.set(estado["status"])
        self._processo.set(estado["processo"])
        self._periodo.restaurar(estado["periodo"])
        self._selecionada = estado["selecionada"]
        self._paginacao.pagina = estado["pagina"]
