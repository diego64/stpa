"""=================================================================================================
 *  SPTA | paginas/contas — cadastro de contas (apelido, empresa e CNPJ)
 *  Lista     → contas cadastradas e, em cinza, contas já vistas nos extratos ainda sem cadastro
 *  Editar    → clique numa linha preenche o formulário; Salvar inclui ou altera (banco + conta)
 *  Padrão    → "Definir como padrão" guarda apelido, empresa e CNPJ do formulário no banco
 *              local (nunca no código); Novo e contas sem cadastro já vêm com o padrão;
 *              "Aplicar a todas" grava o padrão em todas as contas
 *  Uso       → variáveis {EMPRESA}, {APELIDO} e {CNPJ} nas regras de nomenclatura
 *              (Configurações); conta sem o dado que a regra usa fica bloqueada no plano
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from spta import cadastro
from spta.bancos import BANCO_PADRAO, BANCOS
from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina
from spta.interface.paginas._consulta import combo, grade
from spta.interface.tema import px

COLUNAS = [("banco", "Banco", 70), ("agencia", "Agência", 80), ("conta", "Conta", 110),
           ("apelido", "Apelido", 180), ("empresa", "Empresa", 260), ("cnpj", "CNPJ", 160)]
SEM_CADASTRO = "sem_cadastro"
CAMPOS = (("agencia", "Agência", 10), ("conta", "Conta (com DV)", 14),
          ("apelido", "Apelido", 22), ("empresa", "Empresa", 34), ("cnpj", "CNPJ", 20))


class PaginaContas(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        cabecalho_pagina(
            self, "Contas",
            "Apelido, empresa e CNPJ de cada conta. Use {EMPRESA}, {APELIDO} e {CNPJ} nas regras "
            "de nomenclatura (Configurações) para separar os extratos por empresa.").grid(
            row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(px(24), px(12)))

        formulario = Cartao(self)
        formulario.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(12)))
        self._montar_formulario(formulario.conteudo)
        self._limpar()  # formulário já vem com os dados da empresa

        lista = Cartao(self, expandir_altura=True)
        lista.grid(row=2, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(16)))
        corpo = lista.conteudo
        corpo.rowconfigure(1, weight=1)
        corpo.columnconfigure(0, weight=1)
        self._situacao = tk.Label(corpo, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("texto"), anchor="w")
        self._situacao.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(8)))
        self._grade = grade(corpo, COLUNAS, altura=14, linha=1)
        self._grade.tag_configure(SEM_CADASTRO, foreground=tema.TEXTO_SECUNDARIO)
        self._grade.bind("<<TreeviewSelect>>", lambda _e: self._carregar_selecao())

    def _montar_formulario(self, pai: tk.Frame) -> None:
        self._banco = tk.StringVar(value=BANCO_PADRAO.codigo)
        self._campos = {chave: tk.StringVar() for chave, _r, _l in CAMPOS}
        tk.Label(pai, text="Banco", bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("texto_negrito")).grid(row=0, column=0, sticky="w")
        combo(pai, self._banco, [b.codigo for b in BANCOS], largura=8).grid(
            row=1, column=0, sticky="w", padx=(0, px(12)), pady=(px(2), 0))
        for coluna, (chave, rotulo, largura) in enumerate(CAMPOS, start=1):
            tk.Label(pai, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO,
                     font=tema.fonte("texto_negrito")).grid(row=0, column=coluna, sticky="w")
            ttk.Entry(pai, textvariable=self._campos[chave], style="SPTA.TEntry",
                      font=tema.fonte("texto"), width=largura).grid(
                row=1, column=coluna, sticky="w", padx=(0, px(12)), pady=(px(2), 0))
        botoes = tk.Frame(pai, bg=tema.BRANCO)
        botoes.grid(row=2, column=0, columnspan=len(CAMPOS) + 1, sticky="w", pady=(px(12), 0))
        Botao(botoes, "Salvar", self._salvar, icone="marcado", variante="primario",
              fundo_externo=tema.BRANCO, altura=28).pack(side="left")
        Botao(botoes, "Novo", self._limpar, icone="adicionar", fundo_externo=tema.BRANCO,
              altura=28).pack(side="left", padx=(px(8), 0))
        Botao(botoes, "Excluir", self._excluir, icone="excluir", variante="perigo",
              fundo_externo=tema.BRANCO, altura=28).pack(side="left", padx=(px(8), 0))
        Botao(botoes, "Definir como padrão", self._definir_padrao, icone="marcado",
              fundo_externo=tema.BRANCO, altura=28).pack(side="left", padx=(px(8), 0))
        Botao(botoes, "Aplicar a todas", self._aplicar_a_todas, icone="marcado",
              fundo_externo=tema.BRANCO, altura=28).pack(side="left", padx=(px(8), 0))
        self._mensagem = tk.Label(botoes, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("texto"), anchor="w")
        self._mensagem.pack(side="left", padx=(px(16), 0))

    # ===================================================================== dados
    def atualizar(self) -> None:
        self._grade.delete(*self._grade.get_children())
        cadastradas = cadastro.listar()
        for conta in cadastradas:
            self._grade.insert("", "end", values=(conta.banco, conta.agencia, conta.conta,
                                                  conta.apelido, conta.empresa,
                                                  conta.cnpj_formatado))
        conhecidas = cadastro.contas_conhecidas()
        for banco, agencia, numero in conhecidas:
            self._grade.insert("", "end", tags=(SEM_CADASTRO,),
                               values=(banco, agencia, numero, "", "(sem cadastro)", ""))
        self._situacao.configure(
            text=f"{len(cadastradas)} conta(s) cadastrada(s)"
                 + (f" · {len(conhecidas)} já vista(s) nos extratos sem cadastro (em cinza): "
                    f"clique para cadastrar" if conhecidas else ""))

    def _carregar_selecao(self) -> None:
        selecao = self._grade.selection()
        if not selecao:
            return
        banco, agencia, numero, apelido, empresa, cnpj = self._grade.item(selecao[0], "values")
        sem_cadastro = SEM_CADASTRO in self._grade.item(selecao[0], "tags")
        self._banco.set(banco)
        if sem_cadastro:  # já vem com o padrão definido neste computador (se houver)
            padrao = cadastro.obter_padrao()
            apelido, empresa = padrao.apelido, padrao.empresa
            cnpj = cadastro.formatar_cnpj(padrao.cnpj)
        for chave, valor in (("agencia", agencia), ("conta", numero), ("apelido", apelido),
                             ("empresa", empresa), ("cnpj", cnpj)):
            self._campos[chave].set(valor)
        self._mensagem.configure(text="")

    def _conta_do_formulario(self) -> cadastro.ContaCadastrada:
        valores = {chave: variavel.get() for chave, variavel in self._campos.items()}
        return cadastro.ContaCadastrada(self._banco.get(), **valores)

    def _salvar(self) -> None:
        try:
            salva = cadastro.salvar(self._conta_do_formulario())
        except ValueError as erro:
            self._mensagem.configure(text=str(erro), fg=tema.VERMELHO)
            return
        self._mensagem.configure(text=f"Salvo: {salva}", fg=tema.VERDE)
        self.atualizar()

    def _limpar(self) -> None:
        for variavel in self._campos.values():
            variavel.set("")
        padrao = cadastro.obter_padrao()
        self._campos["apelido"].set(padrao.apelido)
        self._campos["empresa"].set(padrao.empresa)
        self._campos["cnpj"].set(cadastro.formatar_cnpj(padrao.cnpj))
        self._mensagem.configure(text="")

    def _definir_padrao(self) -> None:
        valores = {chave: self._campos[chave].get() for chave in ("apelido", "empresa", "cnpj")}
        try:
            cadastro.definir_padrao(**valores)
        except ValueError as erro:
            self._mensagem.configure(text=str(erro), fg=tema.VERMELHO)
            return
        self._mensagem.configure(text="Padrão salvo neste computador.", fg=tema.VERDE)

    def _aplicar_a_todas(self) -> None:
        padrao = cadastro.obter_padrao()
        if padrao.vazio:
            self._mensagem.configure(text="Preencha apelido, empresa e CNPJ e clique em "
                                          "\"Definir como padrão\".", fg=tema.VERMELHO)
            return
        if not messagebox.askyesno(
                "SPTA", f"Gravar em todas as contas (cadastradas e sem cadastro):\n\n"
                        f"Apelido: {padrao.apelido}\n"
                        f"Empresa: {padrao.empresa}\n"
                        f"CNPJ: {cadastro.formatar_cnpj(padrao.cnpj)}\n\n"
                        "Os extratos não são alterados.", parent=self):
            return
        try:
            total = cadastro.aplicar_padrao_a_todas()
        except ValueError as erro:
            self._mensagem.configure(text=str(erro), fg=tema.VERMELHO)
            return
        self._mensagem.configure(text=f"{total} conta(s) atualizada(s).", fg=tema.VERDE)
        self.atualizar()

    def _excluir(self) -> None:
        conta = cadastro.normalizar(self._conta_do_formulario())
        if not conta.conta:
            return
        if not messagebox.askyesno("SPTA", f"Excluir o cadastro da conta {conta.conta} "
                                           f"({conta.banco})?\n\nOs extratos não são alterados.",
                                   parent=self):
            return
        if cadastro.excluir(conta.banco, conta.conta):
            self._mensagem.configure(text=f"Cadastro de {conta.conta} excluído.",
                                     fg=tema.TEXTO_SECUNDARIO)
            self._limpar()
            self.atualizar()
        else:
            self._mensagem.configure(text="Esta conta não está cadastrada.", fg=tema.VERMELHO)
