"""=================================================================================================
 *  SPTA | componentes/janela_confirmar_pdf — confirmação antes de renomear PDFs em lote
 *  Conteúdo → total, tabela "Nome atual → Novo nome" (todos os prontos, com rolagem) e avisos
 *             (conteúdo já renomeado antes, nomes perto do limite do Windows, PDFs que ficam
 *             de fora por estarem incompletos ou bloqueados)
 *  Opção    → "Não mostrar novamente para lotes de até N PDFs" só aparece em lotes pequenos
 *  Teclado  → Enter ou Ctrl+Enter renomeia, Esc cancela; o foco começa em Renomear
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from spta.interface import icones, tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.caixa_selecao import CaixaSelecao
from spta.interface.tema import px
from spta.renomeacao import ItemPdf

LOTE_PEQUENO = 5


class JanelaConfirmarPdf(tk.Toplevel):
    def __init__(self, master: tk.Misc, prontos: list[ItemPdf], avisos: list[str],
                 permitir_nao_mostrar: bool) -> None:
        super().__init__(master, bg=tema.BRANCO)
        self.confirmado = False
        self.nao_mostrar = tk.BooleanVar(self, value=False)
        quantidade = len(prontos)
        self.title(f"Renomear {quantidade} PDF(s)")
        self.transient(master.winfo_toplevel())
        self.minsize(px(560), px(280))
        corpo = tk.Frame(self, bg=tema.BRANCO, padx=px(tema.ESPACO_XL), pady=px(20))
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(2, weight=1)

        tk.Label(corpo, text=f"Renomear {quantidade} PDF(s)?", bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("secao"), anchor="w").grid(row=0, column=0, sticky="ew")
        tk.Label(corpo, text="Confira os novos nomes. O conteúdo dos PDFs não é alterado, nada "
                             "é sobrescrito e tudo fica no Histórico (pode ser desfeito).",
                 bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("texto"),
                 anchor="w", justify="left", wraplength=px(620)).grid(
            row=1, column=0, sticky="ew", pady=(px(tema.ESPACO_XS), px(tema.ESPACO_MD)))

        grade = tk.Frame(corpo, bg=tema.BRANCO)
        grade.grid(row=2, column=0, sticky="nsew")
        grade.columnconfigure(0, weight=1)
        grade.rowconfigure(0, weight=1)
        arvore = ttk.Treeview(grade, columns=("atual", "novo"), show="headings",
                              style="SPTA.Treeview", height=min(10, max(3, quantidade)))
        arvore.heading("atual", text="Nome atual", anchor="w")
        arvore.heading("novo", text="→  Novo nome", anchor="w")
        arvore.column("atual", width=px(260), anchor="w")
        arvore.column("novo", width=px(380), anchor="w")
        for indice, item in enumerate(prontos):
            arvore.insert("", "end", iid=str(indice),
                          values=(item.origem.name, item.destino.name if item.destino else ""))
        rolagem = ttk.Scrollbar(grade, orient="vertical", command=arvore.yview)
        arvore.configure(yscrollcommand=rolagem.set)
        arvore.grid(row=0, column=0, sticky="nsew")
        rolagem.grid(row=0, column=1, sticky="ns")

        linha = 3
        for aviso in avisos:
            bloco = tk.Frame(corpo, bg=tema.BRANCO)
            bloco.grid(row=linha, column=0, sticky="ew", pady=(px(tema.ESPACO_SM), 0))
            if icones.disponivel():
                tk.Label(bloco, text=icones.glifo("aviso"), font=icones.fonte_icone(10),
                         bg=tema.BRANCO, fg=tema.LARANJA).pack(side="left", anchor="n",
                                                                padx=(0, px(8)))
            tk.Label(bloco, text=aviso, bg=tema.BRANCO, fg=tema.TEXTO,
                     font=tema.fonte("pequeno"), anchor="w", justify="left",
                     wraplength=px(600)).pack(side="left", fill="x")
            linha += 1

        rodape = tk.Frame(corpo, bg=tema.BRANCO)
        rodape.grid(row=linha, column=0, sticky="ew", pady=(px(tema.ESPACO_LG), 0))
        if permitir_nao_mostrar:
            CaixaSelecao(rodape, f"Não mostrar novamente para lotes de até {LOTE_PEQUENO} PDFs",
                         self.nao_mostrar).pack(side="left")
        self._renomear = Botao(rodape, f"Renomear {quantidade}", self._confirmar,
                               icone="renomear", variante="primario", fundo_externo=tema.BRANCO)
        self._renomear.pack(side="right")
        Botao(rodape, "Cancelar", self.destroy, fundo_externo=tema.BRANCO).pack(
            side="right", padx=(0, px(tema.ESPACO_SM)))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Control-Return>", lambda _e: self._confirmar())
        self._renomear.bind("<Return>", lambda _e: self._confirmar())
        self.update_idletasks()
        dono = master.winfo_toplevel()
        largura = max(px(680), self.winfo_reqwidth())
        altura = min(self.winfo_reqheight(), px(620))
        x = dono.winfo_rootx() + (dono.winfo_width() - largura) // 2
        y = dono.winfo_rooty() + (dono.winfo_height() - altura) // 3
        self.geometry(f"{largura}x{altura}+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self._renomear.focus_set()

    def _confirmar(self) -> None:
        self.confirmado = True
        self.destroy()


def confirmar(master: tk.Misc, prontos: list[ItemPdf], avisos: list[str],
              permitir_nao_mostrar: bool) -> tuple[bool, bool]:
    """(confirmado, não mostrar mais). Bloqueia até a janela fechar."""
    janela = JanelaConfirmarPdf(master, prontos, avisos, permitir_nao_mostrar)
    nao_mostrar = janela.nao_mostrar
    master.wait_window(janela)
    return janela.confirmado, bool(nao_mostrar.get())
