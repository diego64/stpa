"""=================================================================================================
 *  SPTA | componentes/painel_detalhes — painel lateral (recolhível) com a linha atual da tabela
 *  Conteúdo → selos de Status e Validação, arquivo, caminhos, layout, conta, avisos, motivos
 *             da validação, duplicidade e SHA-256 (texto selecionável e copiável)
 *  Ações    → Abrir local (Explorer com o arquivo selecionado), Copiar caminho e o link
 *             "Ver todos os detalhes" (janela completa, o mesmo que Enter na lista)
 *  Vazio    → instrução para escolher uma linha
 *  Obs: só exibe; quem decide a linha é a tabela (ao_mudar_atual).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from spta.interface import icones, tema
from spta.interface.apresentacao import SEPARADOR_AVISOS, LinhaTabela
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.desenho import desenhar_badge, largura_badge
from spta.interface.componentes.foco import focavel
from spta.interface.componentes.fundo_arredondado import FundoArredondado, recuo
from spta.interface.tabela_modelo import ICONE_BADGE
from spta.interface.tema import px

LARGURA_PAINEL = 300
TEXTO_VAZIO = ("Selecione uma linha da lista para ver os detalhes aqui.\n\n"
               "Dica: use as setas para navegar, Enter para abrir a janela de detalhes e o "
               "botão direito (ou Shift+F10) para mais ações.")


def campos_do_painel(linha: LinhaTabela) -> list[tuple[str, str]]:
    """Pares (rótulo, valor) exibidos no painel, na ordem; valores vazios viram '—'."""
    avisos = "\n".join(linha.avisos.split(SEPARADOR_AVISOS)) if linha.avisos else ""
    novo = linha.novo_caminho or ""
    return [
        ("Arquivo original", linha.arquivo_original),
        ("Pasta de origem", str(linha.item.origem.parent)),
        ("Novo caminho (relativo)", novo),
        ("Layout", linha.layout.strip(" -")),
        ("Conta", linha.conta),
        ("Motivo do status", linha.detalhe_status),
        ("Validação", linha.motivos_validacao),
        ("Avisos", avisos),
        ("Duplicidade", linha.item.duplicidade),
        ("SHA-256", linha.item.hash_sha256 or ""),
    ]


class PainelDetalhes(tk.Frame):
    def __init__(self, master: tk.Misc, ao_fechar: Callable[[], None],
                 ao_abrir_local: Callable[[LinhaTabela], None],
                 ao_copiar_caminho: Callable[[LinhaTabela], None],
                 ao_mais_detalhes: Callable[[LinhaTabela], None]) -> None:
        super().__init__(master, bg=tema.BRANCO, width=px(LARGURA_PAINEL), padx=recuo(),
                         pady=recuo())
        FundoArredondado(self, tema.BRANCO, tema.BORDA)
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._linha: LinhaTabela | None = None
        self._acoes = (ao_abrir_local, ao_copiar_caminho, ao_mais_detalhes)

        topo = tk.Frame(self, bg=tema.BRANCO)
        topo.grid(row=0, column=0, sticky="ew", padx=px(tema.ESPACO_LG),
                  pady=(px(tema.ESPACO_MD), px(tema.ESPACO_XS)))
        tk.Label(topo, text="Detalhes", bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("texto_negrito")).pack(side="left")
        fechar = tk.Label(topo, text=icones.glifo("fechar") or "✕", bg=tema.BRANCO,
                          fg=tema.TEXTO_SECUNDARIO, cursor="hand2", takefocus=1,
                          font=icones.fonte_icone(9) if icones.disponivel() else None)
        fechar.pack(side="right")
        focavel(fechar)
        fechar.bind("<Button-1>", lambda _e: ao_fechar())
        fechar.bind("<Return>", lambda _e: ao_fechar())

        self._selos = tk.Canvas(self, bg=tema.BRANCO, highlightthickness=0, bd=0,
                                height=px(26))
        self._selos.grid(row=1, column=0, sticky="ew", padx=px(tema.ESPACO_LG))

        corpo = tk.Frame(self, bg=tema.BRANCO)
        corpo.grid(row=2, column=0, sticky="nsew", padx=(px(tema.ESPACO_LG), 0))
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(0, weight=1)
        self._texto = tk.Text(corpo, wrap="word", relief="flat", bd=0, bg=tema.BRANCO,
                              fg=tema.TEXTO, font=tema.fonte("pequeno"), highlightthickness=0,
                              padx=0, pady=px(tema.ESPACO_XS), cursor="arrow",
                              selectbackground=tema.AZUL, selectforeground=tema.SOBRE_DESTAQUE,
                              inactiveselectbackground=tema.LINHA_SELECIONADA)
        rolagem = ttk.Scrollbar(corpo, orient="vertical", command=self._texto.yview)
        self._texto.configure(yscrollcommand=rolagem.set)
        self._texto.grid(row=0, column=0, sticky="nsew")
        rolagem.grid(row=0, column=1, sticky="ns")
        self._texto.tag_configure("rotulo", foreground=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("pequeno_negrito"), spacing1=px(8))
        self._texto.tag_configure("valor", foreground=tema.TEXTO, font=tema.fonte("pequeno"),
                                  spacing1=px(2), lmargin1=0, lmargin2=0)
        self._texto.tag_configure("vazio", foreground=tema.TEXTO_PLACEHOLDER)
        self._texto.tag_configure("instrucao", foreground=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("pequeno"), spacing1=px(8))

        self._link = tk.Label(self, text="Ver todos os detalhes (Enter)", bg=tema.BRANCO,
                              fg=tema.AZUL_TEXTO, font=tema.fonte("link"), cursor="hand2",
                              anchor="w", takefocus=1)
        self._link.grid(row=3, column=0, sticky="ew", padx=px(tema.ESPACO_LG),
                        pady=(px(tema.ESPACO_SM), 0))
        self._link.bind("<Button-1>", lambda _e: self._agir(2))
        focavel(self._link, lambda: self._agir(2))
        rodape = tk.Frame(self, bg=tema.BRANCO)
        rodape.grid(row=4, column=0, sticky="ew", padx=px(tema.ESPACO_LG),
                    pady=px(tema.ESPACO_MD))
        self._botoes = [
            Botao(rodape, "Abrir local", lambda: self._agir(0), icone="pasta",
                  fundo_externo=tema.BRANCO, altura=28),
            Botao(rodape, "Copiar caminho", lambda: self._agir(1), icone="copiar",
                  fundo_externo=tema.BRANCO, altura=28),
        ]
        for indice, botao in enumerate(self._botoes):
            botao.pack(side="left", padx=(0 if indice == 0 else px(6), 0))
        self.exibir(None)

    @property
    def linha(self) -> LinhaTabela | None:
        return self._linha

    def exibir(self, linha: LinhaTabela | None) -> None:
        self._linha = linha
        self._desenhar_selos()
        texto = self._texto
        texto.configure(state="normal")
        texto.delete("1.0", "end")
        if linha is None:
            texto.insert("end", TEXTO_VAZIO, "instrucao")
        else:
            for rotulo, valor in campos_do_painel(linha):
                texto.insert("end", rotulo + "\n", "rotulo")
                texto.insert("end", (valor or "—") + "\n", ("valor",) if valor else
                             ("valor", "vazio"))
        texto.configure(state="disabled")  # somente leitura, mas permite selecionar e copiar
        for botao in self._botoes:
            botao.habilitar(linha is not None)
        if linha is None:
            self._link.grid_remove()
        else:
            self._link.grid()

    def _desenhar_selos(self) -> None:
        canvas, linha = self._selos, self._linha
        canvas.delete("all")
        if linha is None:
            return
        centro, x = px(13), 1
        x += desenhar_badge(canvas, x, centro, linha.status, linha.badge,
                            icone=ICONE_BADGE[linha.badge]) + px(6)
        if linha.validacao:
            desenhar_badge(canvas, x, centro, linha.validacao, linha.badge_validacao,
                           icone=ICONE_BADGE[linha.badge_validacao])
        canvas.configure(width=x + largura_badge(linha.validacao or "") + 2)

    def _agir(self, indice: int) -> None:
        if self._linha is not None:
            self._acoes[indice](self._linha)
