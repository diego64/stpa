"""=================================================================================================
 *  SPTA | componentes/detalhes — janela com todos os dados de uma linha da tabela
 *  Obs: textos completos e copiáveis (somente leitura).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta.interface import tema
from spta.interface.apresentacao import SEPARADOR_AVISOS, LinhaTabela
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.desenho import desenhar_badge, largura_badge
from spta.interface.tema import px


def _campo(pai: tk.Misc, rotulo: str, valor: str, linha: int, altura: int = 1) -> None:
    tk.Label(pai, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
             font=tema.fonte("pequeno"), anchor="nw").grid(row=linha, column=0, sticky="nw",
                                                           pady=px(6), padx=(0, px(16)))
    texto = tk.Text(pai, height=altura, wrap="word", relief="flat", bd=0, bg=tema.BRANCO,
                    fg=tema.TEXTO, font=tema.fonte("texto"), highlightthickness=0)
    texto.insert("1.0", valor or "—")
    texto.configure(state="disabled")  # somente leitura, mas permite selecionar e copiar
    texto.grid(row=linha, column=1, sticky="ew", pady=px(6))


def abrir_detalhes(master: tk.Misc, linha: LinhaTabela) -> tk.Toplevel:
    janela = tk.Toplevel(master, bg=tema.BRANCO)
    janela.title("Detalhes do arquivo")
    janela.transient(master.winfo_toplevel())
    janela.minsize(px(560), px(300))
    corpo = tk.Frame(janela, bg=tema.BRANCO, padx=px(24), pady=px(20))
    corpo.pack(fill="both", expand=True)
    corpo.columnconfigure(1, weight=1)

    tk.Label(corpo, text="Detalhes do arquivo", bg=tema.BRANCO, fg=tema.TEXTO,
             font=tema.fonte("secao"), anchor="w").grid(row=0, column=0, columnspan=2,
                                                       sticky="w", pady=(0, px(10)))
    selo = tk.Canvas(corpo, width=largura_badge(linha.status) + 2, height=px(24),
                     bg=tema.BRANCO, highlightthickness=0)
    desenhar_badge(selo, 1, px(12), linha.status, linha.badge)
    tk.Label(corpo, text="Status", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
             font=tema.fonte("pequeno")).grid(row=1, column=0, sticky="w")
    selo.grid(row=1, column=1, sticky="w", pady=px(6))

    avisos = linha.avisos.split(SEPARADOR_AVISOS) if linha.avisos else []
    _campo(corpo, "Arquivo original", linha.arquivo_original, 2)
    _campo(corpo, "Caminho completo", str(linha.item.origem), 3, altura=2)
    _campo(corpo, "Novo caminho (relativo)", linha.novo_caminho, 4)
    _campo(corpo, "Layout", linha.layout, 5)
    _campo(corpo, "Status completo", linha.status_completo, 6)
    _campo(corpo, "Avisos", "\n".join(avisos), 7, altura=max(1, len(avisos)))
    motivos = linha.motivos_validacao.splitlines()
    extras = [("Conta", linha.conta, 1),
              ("Validação", "\n".join(filter(None, [linha.validacao, *motivos])),
               max(1, len(motivos) + 1)),
              ("Duplicidade", linha.item.duplicidade, 1),
              ("SHA-256", linha.item.hash_sha256 or "", 1)]
    for deslocamento, (rotulo, valor, altura) in enumerate(extras):
        _campo(corpo, rotulo, valor, 8 + deslocamento, altura=altura)

    rodape = tk.Frame(corpo, bg=tema.BRANCO)
    rodape.grid(row=8 + len(extras), column=0, columnspan=2, sticky="e", pady=(px(14), 0))
    Botao(rodape, "Fechar", janela.destroy, fundo_externo=tema.BRANCO).pack(side="right")
    janela.bind("<Escape>", lambda _e: janela.destroy())
    janela.update_idletasks()  # mede todos os campos antes de dimensionar
    janela.geometry(f"{px(640)}x{min(janela.winfo_reqheight() + px(20), px(820))}")
    janela.focus_set()
    return janela


def abrir_campos(master: tk.Misc, titulo: str, campos: list[tuple[str, str]]) -> tk.Toplevel:
    """Janela somente leitura com pares (rótulo, valor) — textos copiáveis."""
    janela = tk.Toplevel(master, bg=tema.BRANCO)
    janela.title(titulo)
    janela.transient(master.winfo_toplevel())
    janela.minsize(px(560), px(240))
    corpo = tk.Frame(janela, bg=tema.BRANCO, padx=px(24), pady=px(20))
    corpo.pack(fill="both", expand=True)
    corpo.columnconfigure(1, weight=1)
    tk.Label(corpo, text=titulo, bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("secao"),
             anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(10)))
    for linha, (rotulo, valor) in enumerate(campos, start=1):
        linhas_texto = max(1, min(6, valor.count("\n") + 1 + len(valor) // 90))
        _campo(corpo, rotulo, valor, linha, altura=linhas_texto)
    rodape = tk.Frame(corpo, bg=tema.BRANCO)
    rodape.grid(row=len(campos) + 1, column=0, columnspan=2, sticky="e", pady=(px(14), 0))
    Botao(rodape, "Fechar", janela.destroy, fundo_externo=tema.BRANCO).pack(side="right")
    janela.bind("<Escape>", lambda _e: janela.destroy())
    janela.update_idletasks()
    janela.geometry(f"{px(720)}x{min(janela.winfo_reqheight() + px(20), px(760))}")
    janela.focus_set()
    return janela
