"""=================================================================================================
 *  SPTA | componentes/carregamento — tela de carregamento (ícone, nome, mensagem e progresso)
 *  Abertura      → aparece assim que o Tk inicia, enquanto a janela principal é montada
 *  Troca de tema → cobre a janela enquanto ela é remontada com as novas cores
 *  Progresso     → etapa(texto, fração) avança a barra; a montagem é síncrona, então a tela
 *                  só é redesenhada (update_idletasks), sem processar cliques no meio
 *  Obs: janela sem borda e sempre à frente; fechar() pode ser chamado mais de uma vez.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from pathlib import Path

from spta.interface import tema
from spta.interface.tema import px

LARGURA, ALTURA = 380, 230
LARGURA_BARRA, ALTURA_BARRA = 300, 4
TAMANHO_ICONE = 64  # o PNG do ícone tem 256 px: reduzido 4x
MENSAGEM_PADRAO = "Carregando…"
NOME_SISTEMA = "Sistema de Padronização e Transformação de Arquivos"


class TelaCarregamento:
    def __init__(self, master: tk.Misc, icone: Path | None = None,
                 mensagem: str = MENSAGEM_PADRAO, sobre: tk.Misc | None = None) -> None:
        self.janela = tk.Toplevel(master, bg=tema.AZUL_MARINHO_ATIVO)
        self.janela.wm_overrideredirect(True)
        self.janela.attributes("-topmost", True)
        corpo = tk.Frame(self.janela, bg=tema.AZUL_MARINHO)
        corpo.pack(fill="both", expand=True, padx=1, pady=1)  # 1 px de borda

        self._imagem = _carregar_icone(icone)  # referência evita o GC da imagem
        if self._imagem is not None:
            tk.Label(corpo, image=self._imagem, bg=tema.AZUL_MARINHO).pack(pady=(px(22), 0))
        tk.Label(corpo, text="SPTA", font=tema.fonte("marca"), bg=tema.AZUL_MARINHO,
                 fg=tema.SOBRE_COR).pack(pady=(px(8 if self._imagem else 34), 0))
        tk.Label(corpo, text=NOME_SISTEMA, font=tema.fonte("pequeno"), bg=tema.AZUL_MARINHO,
                 fg=tema.TEXTO_MENU_FRACO).pack()
        self._mensagem = tk.Label(corpo, text=mensagem, font=tema.fonte("pequeno"),
                                  bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU)
        self._mensagem.pack(pady=(px(14), px(6)))
        self._barra = tk.Canvas(corpo, width=px(LARGURA_BARRA), height=px(ALTURA_BARRA),
                                bg=tema.AZUL_MARINHO_ATIVO, highlightthickness=0, bd=0)
        self._barra.pack()
        self._preenchimento = self._barra.create_rectangle(0, 0, 0, px(ALTURA_BARRA),
                                                           fill=tema.AZUL, width=0)
        self._posicionar(sobre)
        self.janela.update()  # aparece já, antes do trabalho pesado começar

    def _posicionar(self, sobre: tk.Misc | None) -> None:
        largura, altura = px(LARGURA), px(ALTURA)
        if sobre is not None and sobre.winfo_viewable():
            x = sobre.winfo_rootx() + (sobre.winfo_width() - largura) // 2
            y = sobre.winfo_rooty() + (sobre.winfo_height() - altura) // 2
        else:
            x = (self.janela.winfo_screenwidth() - largura) // 2
            y = (self.janela.winfo_screenheight() - altura) // 2
        self.janela.geometry(f"{largura}x{altura}+{max(0, x)}+{max(0, y)}")

    def etapa(self, texto: str, fracao: float) -> None:
        """Mostra ``texto`` e avança a barra até ``fracao`` (0 a 1)."""
        if not self.janela.winfo_exists():
            return
        self._mensagem.configure(text=texto)
        largura = round(px(LARGURA_BARRA) * min(1.0, max(0.0, fracao)))
        self._barra.coords(self._preenchimento, 0, 0, largura, px(ALTURA_BARRA))
        self.janela.update_idletasks()

    def fechar(self) -> None:
        if self.janela.winfo_exists():
            self.janela.destroy()


def _carregar_icone(icone: Path | None) -> tk.PhotoImage | None:
    if icone is None or not icone.is_file():
        return None
    try:
        imagem = tk.PhotoImage(file=str(icone))
    except tk.TclError:
        return None
    fator = max(1, imagem.width() // px(TAMANHO_ICONE))
    return imagem.subsample(fator) if fator > 1 else imagem
