"""=================================================================================================
 *  SPTA | componentes/confirmacao — confirmação do "desfazer" com a lista dos arquivos
 *  Colunas → Arquivo atual | Caminho atual | Arquivo original | Caminho original
 *  Retorno → True só se o usuário clicar em "Desfazer" (Esc / fechar / Cancelar = False)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from tkinter import ttk

from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.tema import px

COLUNAS = [("atual", "Arquivo atual", 140), ("caminho_atual", "Caminho atual", 280),
           ("original", "Arquivo original", 220), ("caminho_original", "Caminho original", 280)]


def confirmar_desfazer(master: tk.Misc, execucao_id: str,
                       linhas: Sequence[tuple[str, str, str, str]]) -> bool:
    janela = tk.Toplevel(master, bg=tema.BRANCO)
    janela.title("Desfazer processamento")
    janela.transient(master.winfo_toplevel())
    resposta = {"ok": False}
    corpo = tk.Frame(janela, bg=tema.BRANCO, padx=px(24), pady=px(20))
    corpo.pack(fill="both", expand=True)
    corpo.columnconfigure(0, weight=1)
    corpo.rowconfigure(2, weight=1)
    tk.Label(corpo, text="Desfazer processamento", bg=tema.BRANCO, fg=tema.TEXTO,
             font=tema.fonte("secao"), anchor="w").grid(row=0, column=0, columnspan=2,
                                                       sticky="w")
    tk.Label(corpo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("texto"),
             anchor="w", justify="left", wraplength=px(880),
             text=f"Execução {execucao_id}: {len(linhas)} arquivo(s) voltarão ao caminho "
                  f"original. Nenhum arquivo será sobrescrito; se algo mudar até a "
                  f"confirmação, a operação é cancelada. O histórico original é mantido.").grid(
        row=1, column=0, columnspan=2, sticky="ew", pady=(px(6), px(12)))
    arvore = ttk.Treeview(corpo, columns=[c[0] for c in COLUNAS], show="headings",
                          style="SPTA.Treeview", height=min(12, max(3, len(linhas))))
    for chave, titulo, largura in COLUNAS:
        arvore.heading(chave, text=titulo, anchor="w")
        arvore.column(chave, width=px(largura), minwidth=px(80), stretch=True, anchor="w")
    for linha in linhas:
        arvore.insert("", "end", values=linha)
    rolagem = ttk.Scrollbar(corpo, orient="vertical", command=arvore.yview)
    arvore.configure(yscrollcommand=rolagem.set)
    arvore.grid(row=2, column=0, sticky="nsew")
    rolagem.grid(row=2, column=1, sticky="ns")

    def responder(ok: bool) -> None:
        resposta["ok"] = ok
        janela.destroy()

    rodape = tk.Frame(corpo, bg=tema.BRANCO)
    rodape.grid(row=3, column=0, columnspan=2, sticky="e", pady=(px(16), 0))
    Botao(rodape, "Desfazer", lambda: responder(True), icone="desfazer", variante="primario",
          fundo_externo=tema.BRANCO).pack(side="right")
    Botao(rodape, "Cancelar", lambda: responder(False), fundo_externo=tema.BRANCO).pack(
        side="right", padx=(0, px(8)))
    janela.bind("<Escape>", lambda _e: responder(False))
    janela.protocol("WM_DELETE_WINDOW", lambda: responder(False))
    janela.update_idletasks()  # mede a tabela já com as linhas antes de dimensionar
    janela.geometry(f"{px(960)}x{janela.winfo_reqheight() + px(20)}")
    janela.grab_set()
    janela.focus_set()
    janela.wait_window()
    return resposta["ok"]
