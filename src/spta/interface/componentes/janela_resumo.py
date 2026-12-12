"""=================================================================================================
 *  SPTA | componentes/janela_resumo — resumo ao fim do processamento
 *  Conteúdo → título (concluído / com avisos / com erros / cancelado), frase-resumo com a
 *             duração, cartões com as contagens, itens que pedem atenção (erro, bloqueio,
 *             não executado), logs CSV (clique abre a pasta) e o ID no Histórico
 *  Ações    → Exportar CSV… (todos os itens, abre no Excel), Abrir pasta do log, Fechar (Esc)
 *             e ações extras de quem chama (ex.: Renomear PDF: Abrir pasta, Ver apenas erros)
 *  Resumo   → qualquer objeto com titulo, tipo, frase(), contagens(), problemas,
 *             linhas_problema(), logs, execucao_id, cancelado, texto_cancelado,
 *             falhas_de_registro, gravar_csv(caminho) e nome_csv() (ResumoFinal, ResumoPdf)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from spta.interface import icones, sistema, tema
from spta.interface.componentes.aviso_flutuante import mostrar_aviso
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.foco import focavel
from spta.interface.resumo_final import ResumoFinal
from spta.interface.tema import px

ICONE_DO_TIPO = {"sucesso": ("sucesso", "VERDE"), "aviso": ("aviso", "LARANJA"),
                 "erro": ("erro", "VERMELHO")}
COR_DA_PALETA = {"verde": "VERDE", "vermelho": "VERMELHO", "laranja": "LARANJA",
                 "cinza": "TEXTO_SECUNDARIO"}
MAXIMO_PROBLEMAS = 200


class JanelaResumo(tk.Toplevel):
    def __init__(self, master: tk.Misc, resumo: ResumoFinal,
                 acoes: list[tuple[str, Callable[[], None], str]] | None = None) -> None:
        super().__init__(master, bg=tema.BRANCO)
        self._resumo = resumo
        self._acoes = acoes or []
        self.title(resumo.titulo)
        self.transient(master.winfo_toplevel())
        self.resizable(True, True)
        self.minsize(px(560), px(300))
        corpo = tk.Frame(self, bg=tema.BRANCO, padx=px(tema.ESPACO_XL), pady=px(20))
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(0, weight=1)
        self._montar_titulo(corpo)
        self._montar_cartoes(corpo)
        linha = 3
        if resumo.problemas:
            self._montar_problemas(corpo, linha)
            corpo.rowconfigure(linha, weight=1)
            linha += 1
        self._montar_logs(corpo, linha)
        self._montar_rodape(corpo, linha + 1)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        largura = max(px(620), self.winfo_reqwidth())
        altura = min(self.winfo_reqheight(), px(640))
        dono = master.winfo_toplevel()
        x = dono.winfo_rootx() + (dono.winfo_width() - largura) // 2
        y = dono.winfo_rooty() + (dono.winfo_height() - altura) // 3
        self.geometry(f"{largura}x{altura}+{max(0, x)}+{max(0, y)}")
        self._fechar.focus_set()

    # --- partes ------------------------------------------------------------- #
    def _montar_titulo(self, corpo: tk.Frame) -> None:
        resumo = self._resumo
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.grid(row=0, column=0, sticky="ew")
        nome_icone, cor = ICONE_DO_TIPO[resumo.tipo]
        if icones.disponivel():
            tk.Label(topo, text=icones.glifo(nome_icone), font=icones.fonte_icone(18),
                     bg=tema.BRANCO, fg=getattr(tema, cor)).pack(side="left",
                                                                 padx=(0, px(12)))
        textos = tk.Frame(topo, bg=tema.BRANCO)
        textos.pack(side="left", fill="x", expand=True)
        tk.Label(textos, text=resumo.titulo, bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("secao"), anchor="w").pack(fill="x")
        tk.Label(textos, text=resumo.frase(), bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("texto"), anchor="w").pack(fill="x")
        if resumo.cancelado:
            tk.Label(corpo, text=resumo.texto_cancelado,
                     bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("pequeno"), anchor="w",
                     justify="left", wraplength=px(560)).grid(row=1, column=0, sticky="ew",
                                                             pady=(px(tema.ESPACO_SM), 0))

    def _montar_cartoes(self, corpo: tk.Frame) -> None:
        faixa = tk.Frame(corpo, bg=tema.BRANCO)
        faixa.grid(row=2, column=0, sticky="ew", pady=(px(tema.ESPACO_LG), 0))
        for coluna, (rotulo, valor, paleta) in enumerate(self._resumo.contagens()):
            cartao = tk.Frame(faixa, bg=tema.CINZA_CLARO, padx=px(tema.ESPACO_MD),
                              pady=px(tema.ESPACO_SM))
            cartao.grid(row=0, column=coluna, sticky="nsew", padx=(0, px(tema.ESPACO_SM)))
            faixa.columnconfigure(coluna, weight=1)
            cor = getattr(tema, COR_DA_PALETA[paleta]) if valor else tema.TEXTO
            tk.Label(cartao, text=str(valor), bg=tema.CINZA_CLARO, fg=cor,
                     font=tema.fonte("indicador_texto"), anchor="w").pack(fill="x")
            tk.Label(cartao, text=rotulo, bg=tema.CINZA_CLARO, fg=tema.TEXTO_SECUNDARIO,
                     font=tema.fonte("pequeno"), anchor="w").pack(fill="x")

    def _montar_problemas(self, corpo: tk.Frame, linha: int) -> None:
        problemas = self._resumo.problemas
        bloco = tk.Frame(corpo, bg=tema.BRANCO)
        bloco.grid(row=linha, column=0, sticky="nsew", pady=(px(tema.ESPACO_LG), 0))
        bloco.columnconfigure(0, weight=1)
        bloco.rowconfigure(1, weight=1)
        tk.Label(bloco, text=f"Itens que pedem atenção ({len(problemas)})", bg=tema.BRANCO,
                 fg=tema.TEXTO, font=tema.fonte("texto_negrito"), anchor="w").grid(
            row=0, column=0, sticky="ew", pady=(0, px(tema.ESPACO_XS)))
        texto = tk.Text(bloco, height=min(8, len(problemas)), wrap="none", relief="flat",
                        bg=tema.CINZA_CLARO, fg=tema.TEXTO, font=tema.fonte("pequeno"),
                        highlightthickness=0, padx=px(8), pady=px(6), cursor="arrow")
        rolagem = ttk.Scrollbar(bloco, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=rolagem.set)
        texto.grid(row=1, column=0, sticky="nsew")
        rolagem.grid(row=1, column=1, sticky="ns")
        texto.tag_configure("status", font=tema.fonte("pequeno_negrito"))
        for status, descricao in self._resumo.linhas_problema()[:MAXIMO_PROBLEMAS]:
            texto.insert("end", f"{status}  ", "status")
            texto.insert("end", descricao + "\n")
        if len(problemas) > MAXIMO_PROBLEMAS:
            texto.insert("end", f"… e mais {len(problemas) - MAXIMO_PROBLEMAS} (veja o CSV).")
        texto.configure(state="disabled")

    def _montar_logs(self, corpo: tk.Frame, linha: int) -> None:
        resumo = self._resumo
        bloco = tk.Frame(corpo, bg=tema.BRANCO)
        bloco.grid(row=linha, column=0, sticky="ew", pady=(px(tema.ESPACO_LG), 0))
        if resumo.logs:
            tk.Label(bloco, text="Log CSV salvo em:", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                     font=tema.fonte("pequeno"), anchor="w").pack(fill="x")
            for log in resumo.logs[:5]:
                link = tk.Label(bloco, text=str(log), bg=tema.BRANCO, fg=tema.AZUL_TEXTO,
                                font=tema.fonte("link"), anchor="w", cursor="hand2")
                link.pack(fill="x")
                link.bind("<Button-1>", lambda _e, caminho=log: sistema.abrir_local(caminho))
                focavel(link, lambda caminho=log: sistema.abrir_local(caminho))
        if resumo.execucao_id:
            tk.Label(bloco, text=f"ID no Histórico: {resumo.execucao_id}", bg=tema.BRANCO,
                     fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"),
                     anchor="w").pack(fill="x", pady=(px(tema.ESPACO_XS), 0))
        for falha in resumo.falhas_de_registro:
            tk.Label(bloco, text=f"Atenção: {falha}", bg=tema.BRANCO, fg=tema.VERMELHO,
                     font=tema.fonte("pequeno"), anchor="w").pack(fill="x")

    def _montar_rodape(self, corpo: tk.Frame, linha: int) -> None:
        rodape = tk.Frame(corpo, bg=tema.BRANCO)
        rodape.grid(row=linha, column=0, sticky="ew", pady=(px(20), 0))
        self._fechar = Botao(rodape, "Fechar", self.destroy, variante="primario",
                             fundo_externo=tema.BRANCO)
        self._fechar.pack(side="right")
        Botao(rodape, "Exportar CSV…", self.exportar_csv, icone="exportar",
              fundo_externo=tema.BRANCO).pack(side="left")
        if self._resumo.logs:
            Botao(rodape, "Abrir pasta do log",
                  lambda: sistema.abrir_local(self._resumo.logs[0]), icone="pasta",
                  fundo_externo=tema.BRANCO).pack(side="left", padx=(px(6), 0))
        for texto, comando, icone in self._acoes:
            Botao(rodape, texto, lambda c=comando: (self.destroy(), c()), icone=icone,
                  fundo_externo=tema.BRANCO).pack(side="left", padx=(px(6), 0))

    # --- ações ------------------------------------------------------------- #
    def exportar_csv(self, caminho: Path | None = None) -> Path | None:
        if caminho is None:
            pasta = self._resumo.logs[0].parent if self._resumo.logs else None
            escolhido = filedialog.asksaveasfilename(
                parent=self, title="Exportar resumo em CSV", defaultextension=".csv",
                initialdir=str(pasta) if pasta else None, initialfile=self._resumo.nome_csv(),
                filetypes=[("CSV (Excel)", "*.csv")])
            if not escolhido:
                return None
            caminho = Path(escolhido)
        try:
            quantidade = self._resumo.gravar_csv(caminho)
        except OSError as erro:
            messagebox.showerror("Exportar CSV", f"Não foi possível salvar:\n\n{erro}",
                                 parent=self)
            return None
        mostrar_aviso(self.master, f"{quantidade} item(ns) exportado(s) para {caminho.name}.",
                      tipo="sucesso", titulo="CSV exportado")
        return caminho
