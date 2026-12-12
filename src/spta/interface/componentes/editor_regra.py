"""=================================================================================================
 *  SPTA | componentes/editor_regra — janela para criar/alterar uma regra de nomenclatura
 *  Validação ao digitar → mostra o exemplo final ou os motivos; "Salvar" só com regra válida
 *  Retorno → a regra salva (com id) ou None se cancelar
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from spta import nomenclatura
from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.tema import px
from spta.nomenclatura import RegraNomenclatura

CAMPOS = [("nome", "Nome da regra", "ex.: Por agência"),
          ("pasta", "Pasta (dentro da pasta processada)", "use \\ para subpastas"),
          ("arquivo", "Nome do arquivo (uma conta)", "sem extensão; .txt é sempre adicionado"),
          ("consolidado", "Arquivo consolidado (CNAB240, várias contas sem movimento)",
           "sem variáveis de conta")]


def editar_regra(master: tk.Misc, regra: RegraNomenclatura) -> RegraNomenclatura | None:
    janela = tk.Toplevel(master, bg=tema.BRANCO)
    janela.title("Regra de nomenclatura")
    janela.transient(master.winfo_toplevel())
    corpo = tk.Frame(janela, bg=tema.BRANCO, padx=px(24), pady=px(20))
    corpo.pack(fill="both", expand=True)
    corpo.columnconfigure(1, weight=1)
    tk.Label(corpo, text="Nova regra" if regra.id is None else "Alterar regra",
             bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("secao"), anchor="w").grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, px(10)))

    valores = {chave: tk.StringVar(janela, getattr(regra, chave)) for chave, *_ in CAMPOS}
    for linha, (chave, rotulo, dica) in enumerate(CAMPOS, start=1):
        tk.Label(corpo, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno"), anchor="w").grid(row=linha * 2 - 1, column=0,
                                                              columnspan=2, sticky="w",
                                                              pady=(px(6), 0))
        ttk.Entry(corpo, textvariable=valores[chave], style="SPTA.TEntry",
                  font=tema.fonte("texto"), width=60).grid(row=linha * 2, column=0, sticky="ew")
        tk.Label(corpo, text=dica, bg=tema.BRANCO, fg=tema.TEXTO_DESABILITADO,
                 font=tema.fonte("pequeno"), anchor="w").grid(row=linha * 2, column=1,
                                                              sticky="w", padx=(px(10), 0))
    base = len(CAMPOS) * 2 + 1
    variaveis = "   ".join(f"{{{nome}}} {descricao}"
                           for nome, (descricao, _ex) in nomenclatura.VARIAVEIS.items())
    tk.Label(corpo, text=f"Variáveis:  {variaveis}", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
             font=tema.fonte("pequeno"), anchor="w", justify="left", wraplength=px(760)).grid(
        row=base, column=0, columnspan=2, sticky="w", pady=(px(12), 0))
    tk.Label(corpo, text="Sempre mantidos: extensão .txt, sufixos (1)/(2) para nomes repetidos, "
                         ".1/.2 para conta sem movimento e nunca sobrescrever.",
             bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"), anchor="w",
             justify="left", wraplength=px(760)).grid(row=base + 1, column=0, columnspan=2,
                                                      sticky="w", pady=(px(4), 0))
    resultado_texto = tk.Label(corpo, bg=tema.BRANCO, font=tema.fonte("texto"), anchor="w",
                               justify="left", wraplength=px(760))
    resultado_texto.grid(row=base + 2, column=0, columnspan=2, sticky="w", pady=(px(12), 0))

    resposta: dict[str, RegraNomenclatura | None] = {"regra": None}

    def atual() -> RegraNomenclatura:
        return RegraNomenclatura(id=regra.id, **{c: valores[c].get() for c, *_ in CAMPOS})

    def conferir(*_args) -> list[str]:
        candidata = atual()
        erros = nomenclatura.validar_regra(candidata)
        if erros:
            resultado_texto.configure(text="\n".join(f"• {e}" for e in erros), fg=tema.VERMELHO)
        else:
            resultado_texto.configure(
                fg=tema.TEXTO,
                text=f"Exemplo (conta 204551-5, agência 1234, extrato de 01/12/2026):\n"
                     f"    {nomenclatura.exemplo(candidata)}\n"
                     f"Consolidado:  {nomenclatura.exemplo_consolidado(candidata)}")
        botao_salvar.habilitar(not erros)
        return erros

    def salvar() -> None:
        if conferir():
            return
        try:
            resposta["regra"] = nomenclatura.salvar_regra(atual())
        except Exception as erro:  # noqa: BLE001 - mostra o motivo e mantém a janela aberta
            resultado_texto.configure(text=f"• {erro}", fg=tema.VERMELHO)
            return
        janela.destroy()

    rodape = tk.Frame(corpo, bg=tema.BRANCO)
    rodape.grid(row=base + 3, column=0, columnspan=2, sticky="e", pady=(px(16), 0))
    botao_salvar = Botao(rodape, "Salvar", salvar, icone="ativar", variante="primario",
                         fundo_externo=tema.BRANCO)
    botao_salvar.pack(side="right")
    Botao(rodape, "Cancelar", janela.destroy, fundo_externo=tema.BRANCO).pack(
        side="right", padx=(0, px(8)))
    for variavel in valores.values():
        variavel.trace_add("write", conferir)
    conferir()
    janela.bind("<Escape>", lambda _e: janela.destroy())
    janela.update_idletasks()
    janela.geometry(f"{px(820)}x{janela.winfo_reqheight() + px(20)}")
    janela.grab_set()
    janela.focus_set()
    janela.wait_window()
    return resposta["regra"]
