"""=================================================================================================
 *  SPTA | componentes/editor_monitor — janela para criar/alterar um monitor de pasta
 *  Campos   → nome, pasta, banco, layouts aceitos, subpastas, intervalo e ação
 *  Automático → exibido como DESABILITADO (não há como ligar nesta versão)
 *  Retorno  → o monitor salvo (sempre criado pausado) ou None se cancelar
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

from spta import monitoramento
from spta.bancos import BANCO_PADRAO, BANCOS, banco_por_codigo
from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.caixa_selecao import CaixaSelecao
from spta.interface.tema import px
from spta.monitoramento import Monitor

DESCRICAO_ACAO = {
    monitoramento.DETECTAR: "Só lista os arquivos .RET novos; o conteúdo não é aberto.",
    monitoramento.ANALISAR: "Lista e faz a prévia (conta, layout, validação, duplicidade). "
                            "Nada é alterado.",
    monitoramento.PREPARAR: "Faz a prévia e marca os arquivos aptos como \"Pronto para "
                            "processar\". Você abre em Arquivos bancários e confirma.",
}


def editar_monitor(master: tk.Misc, monitor: Monitor | None = None) -> Monitor | None:
    monitor = monitor or Monitor("", "", BANCO_PADRAO.codigo)
    janela = tk.Toplevel(master, bg=tema.BRANCO)
    janela.title("Monitor de pasta")
    janela.transient(master.winfo_toplevel())
    corpo = tk.Frame(janela, bg=tema.BRANCO, padx=px(24), pady=px(20))
    corpo.pack(fill="both", expand=True)
    corpo.columnconfigure(1, weight=1)
    tk.Label(corpo, text="Novo monitor" if monitor.id is None else "Alterar monitor",
             bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("secao"), anchor="w").grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, px(10)))

    def rotulo(texto: str, linha: int) -> None:
        tk.Label(corpo, text=texto, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno"), anchor="w").grid(row=linha, column=0, sticky="w",
                                                              pady=px(6), padx=(0, px(14)))

    nome = tk.StringVar(janela, monitor.nome)
    pasta = tk.StringVar(janela, monitor.pasta)
    nomes_banco = {b.nome: b.codigo for b in BANCOS}
    banco = tk.StringVar(janela, banco_por_codigo(monitor.banco).nome)
    intervalo = tk.StringVar(janela, monitoramento.INTERVALOS.get(
        monitor.intervalo, monitoramento.INTERVALOS[monitoramento.INTERVALO_PADRAO]))
    acao = tk.StringVar(janela, monitoramento.ROTULOS_ACAO[monitor.acao])
    subpastas = tk.BooleanVar(janela, monitor.incluir_subpastas)
    marcados: dict[str, tk.BooleanVar] = {}

    def entrada(variavel: tk.StringVar, linha: int) -> ttk.Entry:
        campo = ttk.Entry(corpo, textvariable=variavel, style="SPTA.TEntry",
                          font=tema.fonte("texto"), width=56)
        campo.grid(row=linha, column=1, sticky="ew", pady=px(4))
        return campo

    def caixa(variavel: tk.StringVar, valores, linha: int) -> ttk.Combobox:
        combo = ttk.Combobox(corpo, textvariable=variavel, values=list(valores),
                             state="readonly", style="SPTA.TCombobox", font=tema.fonte("texto"),
                             width=30)
        combo.grid(row=linha, column=1, sticky="w", pady=px(4))
        return combo

    rotulo("Nome", 1)
    entrada(nome, 1)
    rotulo("Pasta monitorada", 2)
    entrada(pasta, 2)

    def procurar() -> None:
        escolhida = filedialog.askdirectory(parent=janela, title="Pasta a monitorar",
                                            initialdir=pasta.get() or None)
        if escolhida:
            pasta.set(escolhida)

    Botao(corpo, "Procurar...", procurar, icone="pasta", fundo_externo=tema.BRANCO,
          altura=28).grid(row=2, column=2, padx=(px(8), 0))
    CaixaSelecao(corpo, "Incluir subpastas", subpastas).grid(row=3, column=1, sticky="w")
    rotulo("Banco", 4)
    combo_banco = caixa(banco, nomes_banco, 4)
    rotulo("Layouts aceitos", 5)
    quadro_layouts = tk.Frame(corpo, bg=tema.BRANCO)
    quadro_layouts.grid(row=5, column=1, columnspan=2, sticky="w")
    rotulo("Intervalo", 6)
    caixa(intervalo, monitoramento.INTERVALOS.values(), 6)
    rotulo("Ação", 7)
    combo_acao = caixa(acao, monitoramento.ROTULOS_ACAO.values(), 7)
    descricao = tk.Label(corpo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                         font=tema.fonte("pequeno"), anchor="w", justify="left",
                         wraplength=px(560))
    descricao.grid(row=8, column=1, columnspan=2, sticky="w")
    rotulo("Automático", 9)
    tk.Label(corpo, text=monitoramento.MOTIVO_SEM_AUTOMATICO,
             bg=tema.BRANCO, fg=tema.TEXTO_DESABILITADO, font=tema.fonte("pequeno"), anchor="w",
             justify="left", wraplength=px(560)).grid(row=9, column=1, columnspan=2, sticky="w")
    resultado = tk.Label(corpo, bg=tema.BRANCO, fg=tema.VERMELHO, font=tema.fonte("texto"),
                         anchor="w", justify="left", wraplength=px(640))
    resultado.grid(row=10, column=0, columnspan=3, sticky="w", pady=(px(12), 0))

    def montar_layouts(selecionados) -> None:
        for filho in quadro_layouts.winfo_children():
            filho.destroy()
        marcados.clear()
        layouts = banco_por_codigo(nomes_banco[banco.get()]).layouts
        for layout in layouts:
            marcados[layout] = tk.BooleanVar(janela, layout in selecionados)
            CaixaSelecao(quadro_layouts, layout, marcados[layout], comando=conferir).pack(
                side="left", padx=(0, px(14)))
        tk.Label(quadro_layouts, text="nenhum marcado = todos" if layouts
                 else "formato do banco ainda não cadastrado", bg=tema.BRANCO,
                 fg=tema.TEXTO_DESABILITADO, font=tema.fonte("pequeno")).pack(side="left")

    resposta: dict[str, Monitor | None] = {"monitor": None}

    def atual() -> Monitor:
        codigo_acao = next(c for c, r in monitoramento.ROTULOS_ACAO.items() if r == acao.get())
        segundos = next(s for s, r in monitoramento.INTERVALOS.items() if r == intervalo.get())
        return Monitor(nome=nome.get(), pasta=pasta.get().strip(),
                       banco=nomes_banco[banco.get()],
                       layouts=tuple(x for x, v in marcados.items() if v.get()),
                       incluir_subpastas=subpastas.get(), intervalo=segundos, acao=codigo_acao,
                       ativo=monitor.ativo, id=monitor.id)

    def conferir(*_args) -> list[str]:
        candidato = atual()
        descricao.configure(text=DESCRICAO_ACAO[candidato.acao])
        erros = monitoramento.validar_monitor(candidato)
        resultado.configure(text="\n".join(f"• {e}" for e in erros))
        botao_salvar.habilitar(not erros)
        return erros

    def salvar() -> None:
        if conferir():
            return
        try:
            resposta["monitor"] = monitoramento.salvar_monitor(atual())
        except Exception as erro:  # noqa: BLE001 - mostra o motivo e mantém a janela aberta
            resultado.configure(text=f"• {erro}")
            return
        janela.destroy()

    rodape = tk.Frame(corpo, bg=tema.BRANCO)
    rodape.grid(row=11, column=0, columnspan=3, sticky="e", pady=(px(16), 0))
    botao_salvar = Botao(rodape, "Salvar", salvar, icone="ativar", variante="primario",
                         fundo_externo=tema.BRANCO)
    botao_salvar.pack(side="right")
    Botao(rodape, "Cancelar", janela.destroy, fundo_externo=tema.BRANCO).pack(
        side="right", padx=(0, px(8)))
    tk.Label(rodape, text="O monitor é salvo PAUSADO; ative-o na lista." if monitor.id is None
             else "", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
             font=tema.fonte("pequeno")).pack(side="left", padx=(0, px(24)))

    montar_layouts(monitor.layouts)
    combo_banco.bind("<<ComboboxSelected>>", lambda _e: (montar_layouts(()), conferir()))
    combo_acao.bind("<<ComboboxSelected>>", lambda _e: conferir())
    for variavel in (nome, pasta, intervalo, acao, subpastas):
        variavel.trace_add("write", conferir)
    conferir()
    janela.bind("<Escape>", lambda _e: janela.destroy())
    janela.update_idletasks()
    janela.geometry(f"{px(820)}x{janela.winfo_reqheight() + px(20)}")
    janela.grab_set()
    janela.focus_set()
    janela.wait_window()
    return resposta["monitor"]
