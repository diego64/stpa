"""=================================================================================================
 *  SPTA | paginas/painel — números operacionais do histórico (Hoje, 7 dias, 30 dias, período)
 *  Ordem     → filtros | indicadores | gráfico único (processados por hora/dia/mês) | tabela
 *  Processo  → Dados bancários ou Renomear PDF: troca os agrupamentos (banco/layout/status ou
 *              empresa/contrato/status), os títulos dos indicadores e os números exibidos
 *  Gráfico   → uma série só (azul), sem empilhar cores de status; o detalhe fica na dica
 *              (passe o mouse) e os números de aviso/erro ficam nos indicadores e na tabela
 *  Obs: somente leitura; os dados vêm de spta.painel (banco local).
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta import historico, painel
from spta.interface import tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.componentes.indicador import FaixaIndicadores
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.paginas._consulta import (
    FORMATO_DATA,
    SETE_DIAS,
    CampoPeriodo,
    combo,
    grade,
    rotulo,
)
from spta.interface.tema import px

COLUNAS_GRUPOS = [("grupo", "Grupo", 200), ("itens", "Itens", 70),
                  ("processados", "Processados", 90), ("sucessos", "Sucessos", 80),
                  ("avisos", "Com aviso", 80), ("erros", "Erros", 70),
                  ("ignorados", "Ignorados", 80), ("duplicados", "Duplicados", 85),
                  ("desfeitos", "Desfeitos", 80), ("taxa", "% processado", 95)]
TITULO_GRAFICO = {painel.HORA: "Itens processados por hora", painel.DIA: "Itens processados "
                  "por dia", painel.MES: "Itens processados por mês"}
TITULO_GRAFICO_PDF = {painel.HORA: "PDFs renomeados por hora",
                      painel.DIA: "PDFs renomeados por dia",
                      painel.MES: "PDFs renomeados por mês"}
PROCESSOS = {rotulo: codigo for codigo, rotulo in historico.ROTULOS_PROCESSO.items()
             if codigo in painel.AGRUPAMENTOS_POR_PROCESSO}  # o painel não agrupa arquivamento
# (chave do indicador) → título por processo
TITULOS_INDICADORES = {
    historico.PROCESSO_BANCARIO: {
        "processamentos": ("Processamentos", "processar"),
        "processados": ("Itens processados", "sucesso"),
        "ignorados": ("Ignorados", "info")},
    historico.PROCESSO_PDF: {
        "processamentos": ("Renomeações", "renomear"),
        "processados": ("PDFs renomeados", "sucesso"),
        "ignorados": ("Empresas", "info")},
}
ALTURA_GRAFICO = 190
MARGEM_ESQUERDA, MARGEM_INFERIOR, MARGEM_SUPERIOR = 44, 26, 14
VAO_ENTRE_BARRAS = 2  # px de superfície entre barras vizinhas


def _escala(maximo: int) -> int:
    """Topo "redondo" do eixo (1, 2, 5, 10, 20, 50...)."""
    passo = 1
    while True:
        for fator in (1, 2, 5):
            if maximo <= passo * fator:
                return passo * fator
        passo *= 10


class GraficoBarras(tk.Canvas):
    """Barras verticais de uma série; dica com o detalhe ao passar o mouse."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, height=px(ALTURA_GRAFICO), bg=tema.BRANCO,
                         highlightthickness=0, bd=0)
        self._barras: list[painel.Barra] = []
        self._colunas: list[tuple[float, float]] = []
        self._sob_mouse: int | None = None
        self.bind("<Configure>", lambda _e: self.desenhar())
        self.bind("<Motion>", self._mover)
        self.bind("<Leave>", lambda _e: self._destacar(None))

    def definir(self, barras: list[painel.Barra]) -> None:
        self._barras = barras
        self._sob_mouse = None
        self.desenhar()

    def desenhar(self) -> None:
        self.delete("all")
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura < 50 or not self._barras:
            return
        esquerda, base = px(MARGEM_ESQUERDA), altura - px(MARGEM_INFERIOR)
        topo = px(MARGEM_SUPERIOR)
        maximo = _escala(max(1, max(b.contagem.processados for b in self._barras)))
        fonte = tema.fonte("pequeno")
        for fracao in (0, 0.5, 1):  # grade discreta: base, meio e topo
            y = base - (base - topo) * fracao
            self.create_line(esquerda, y, largura - px(4), y,
                             fill=tema.BORDA_FORTE if fracao == 0 else tema.BORDA)
            self.create_text(esquerda - px(8), y, text=str(round(maximo * fracao)),
                             anchor="e", fill=tema.TEXTO_SECUNDARIO, font=fonte)
        passo = (largura - px(4) - esquerda) / len(self._barras)
        espessura = max(2.0, min(passo - px(VAO_ENTRE_BARRAS), px(28)))
        rotulos_a_cada = max(1, round(px(44) / passo))
        self._colunas = []
        for indice, barra in enumerate(self._barras):
            centro = esquerda + passo * (indice + 0.5)
            self._colunas.append((centro - passo / 2, centro + passo / 2))
            valor = barra.contagem.processados
            if valor:
                y = base - (base - topo) * valor / maximo
                self.create_rectangle(centro - espessura / 2, y, centro + espessura / 2,
                                      base - 1, fill=tema.AZUL_FORTE, outline="",
                                      tags=("barra", f"barra{indice}"))
            if indice % rotulos_a_cada == 0:
                self.create_text(centro, base + px(12), text=barra.rotulo, anchor="center",
                                 fill=tema.TEXTO_SECUNDARIO, font=fonte)
        if self._sob_mouse is not None:
            self._destacar(self._sob_mouse, forcar=True)

    def _mover(self, evento: tk.Event) -> None:
        indice = next((i for i, (a, b) in enumerate(self._colunas) if a <= evento.x < b), None)
        self._destacar(indice)

    def _destacar(self, indice: int | None, forcar: bool = False) -> None:
        if indice == self._sob_mouse and not forcar:
            return
        self._sob_mouse = indice
        self.delete("dica")
        self.itemconfigure("barra", fill=tema.AZUL_FORTE)
        if indice is None or indice >= len(self._barras):
            return
        self.itemconfigure(f"barra{indice}", fill=tema.AZUL)
        barra = self._barras[indice]
        c = barra.contagem
        texto = (f"{barra.rotulo}: {c.processados} processado(s)\n"
                 f"{c.sucessos} sem aviso · {c.avisos} com aviso\n"
                 f"{c.erros} erro(s) · {c.ignorados} ignorado(s) · {c.duplicados} duplicado(s)")
        a, b = self._colunas[indice]
        x = (a + b) / 2
        largura = self.winfo_width()
        ancora = "nw" if x < largura * 0.6 else "ne"
        deslocamento = px(10) if ancora == "nw" else -px(10)
        item = self.create_text(x + deslocamento, px(6), text=texto, anchor=ancora,
                                fill=tema.TEXTO, font=tema.fonte("pequeno"), tags="dica",
                                justify="left")
        x1, y1, x2, y2 = self.bbox(item)
        fundo = self.create_rectangle(x1 - px(8), y1 - px(5), x2 + px(8), y2 + px(5),
                                      fill=tema.BRANCO, outline=tema.BORDA_FORTE, tags="dica")
        self.tag_lower(fundo, item)


class PaginaPainel(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(5, weight=1)
        cabecalho = cabecalho_pagina(self, "Painel",
                                     "Números do histórico real por processo: dados bancários "
                                     "ou renomeação de PDF.")
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(16), px(10)))
        Botao(cabecalho.acoes, "Atualizar", self.atualizar, icone="reanalisar").pack(
            side="right")

        filtros = tk.Frame(self, bg=tema.FUNDO)
        filtros.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(10)))
        self._processo = tk.StringVar(self, historico.ROTULOS_PROCESSO[
            historico.PROCESSO_BANCARIO])
        rotulo(filtros, "Processo").pack(side="left", padx=(0, px(6)))
        combo(filtros, self._processo, list(PROCESSOS), 16, self._mudou_processo).pack(
            side="left", padx=(0, px(20)))
        self._periodo = CampoPeriodo(filtros, self.atualizar)
        self._periodo.periodo.set(SETE_DIAS)
        self._periodo._mudou_periodo(avisar=False)
        self._periodo.pack(side="left")
        self._agrupar = tk.StringVar(self, painel.POR_BANCO)
        rotulo(filtros, "Agrupar por").pack(side="left", padx=(px(20), px(6)))
        self._combo_agrupar = combo(filtros, self._agrupar, painel.AGRUPAMENTOS, 10,
                                    self.atualizar)
        self._combo_agrupar.pack(side="left")
        self._aviso = tk.Label(filtros, bg=tema.FUNDO, fg=tema.VERMELHO,
                               font=tema.fonte("pequeno"))
        self._aviso.pack(side="left", padx=(px(14), 0))

        faixa = FaixaIndicadores(self)
        faixa.grid(row=2, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(12)))
        self.indicadores = {
            "processamentos": faixa.adicionar("Processamentos", "processar", "azul"),
            "processados": faixa.adicionar("Itens processados", "sucesso", "azul"),
            "sucessos": faixa.adicionar("Sem aviso", "sucesso", "verde"),
            "avisos": faixa.adicionar("Com aviso", "aviso", "laranja"),
            "erros": faixa.adicionar("Erros", "erro", "vermelho"),
            "duplicados": faixa.adicionar("Duplicidades", "copiar", "laranja"),
            "ignorados": faixa.adicionar("Ignorados", "info", "cinza"),
        }

        cartao_grafico = Cartao(self)
        cartao_grafico.grid(row=3, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                            pady=(0, px(12)))
        corpo = cartao_grafico.conteudo
        self._titulo_grafico = tk.Label(corpo, bg=tema.BRANCO, fg=tema.TEXTO,
                                        font=tema.fonte("secao"), anchor="w")
        self._titulo_grafico.pack(fill="x")
        self._vazio = tk.Label(corpo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                               font=tema.fonte("texto"))
        self.grafico = GraficoBarras(corpo)
        self.grafico.pack(fill="x", pady=(px(6), 0))

        cartao_tabela = Cartao(self)
        cartao_tabela.grid(row=5, column=0, sticky="nsew", padx=px(MARGEM_PAGINA),
                           pady=(0, px(16)))
        corpo = cartao_tabela.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(1, weight=1)
        self._titulo_tabela = titulo_secao(corpo, "Por banco", "layouts")
        self._titulo_tabela.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        self.tabela = grade(corpo, COLUNAS_GRUPOS, altura=5, linha=1)
        self.dados: painel.Painel | None = None

    @property
    def processo(self) -> str:
        return PROCESSOS.get(self._processo.get(), historico.PROCESSO_BANCARIO)

    def _mudou_processo(self) -> None:
        """Troca os agrupamentos (mantém Status, se estava nele) e os títulos."""
        opcoes = painel.AGRUPAMENTOS_POR_PROCESSO[self.processo]
        self._combo_agrupar.configure(values=list(opcoes))
        if self._agrupar.get() not in opcoes:
            self._agrupar.set(opcoes[0])
        for chave, (titulo, icone) in TITULOS_INDICADORES[self.processo].items():
            self.indicadores[chave].definir_titulo(titulo, icone)
        self.atualizar()

    def atualizar(self) -> None:
        try:
            inicio, fim = self._periodo.intervalo()
        except ValueError as erro:
            self._aviso.configure(text=f"Período inválido (use dd/mm/aaaa): {erro}")
            return
        try:
            dados = painel.montar(inicio, fim, self._agrupar.get(), self.processo)
        except Exception as erro:  # noqa: BLE001
            self._aviso.configure(text=f"Banco local indisponível: {erro}")
            return
        self._aviso.configure(text="")
        self.dados = dados
        self._mostrar(dados)

    def _mostrar(self, dados: painel.Painel) -> None:
        if dados.processo == historico.PROCESSO_PDF:
            self._mostrar_indicadores_pdf(dados)
        else:
            self._mostrar_indicadores_bancarios(dados)
        self._mostrar_grafico_e_tabela(dados)

    def _mostrar_indicadores_pdf(self, dados: painel.Painel) -> None:
        t = dados.total
        ind = self.indicadores
        ind["processamentos"].atualizar(
            str(dados.processamentos), f"Cliques em Renomear no período; "
            f"{dados.processamentos_com_erro} com erro ou bloqueio.",
            f"{dados.processamentos_com_erro} com erro" if dados.processamentos_com_erro else "")
        ind["processados"].atualizar(
            str(t.processados), f"PDFs renomeados no padrão. {t.desfeitos} desfeito(s) depois.",
            f"{t.desfeitos} desfeito(s)" if t.desfeitos else "")
        ind["sucessos"].atualizar(str(t.sucessos), "Renomeados sem nenhum aviso.")
        ind["avisos"].atualizar(str(t.avisos), "Renomeados com aviso (ex.: conteúdo já "
                                               "renomeado antes).")
        ind["erros"].atualizar(str(t.erros), f"PDFs com erro ou bloqueados na conferência "
                                             f"final ({t.bloqueados} bloqueado(s)); não "
                                             f"renomeados.",
                               f"{t.bloqueados} bloq." if t.bloqueados else "")
        ind["duplicados"].atualizar(str(t.duplicados), "Conteúdo já renomeado antes "
                                                       "(mesmo SHA-256).")
        ind["ignorados"].atualizar(str(dados.empresas), f"Empresas distintas nos PDFs "
                                                        f"renomeados; {dados.contratos} "
                                                        f"contrato(s).",
                                   f"{dados.contratos} contrato(s)" if dados.contratos else "")

    def _mostrar_indicadores_bancarios(self, dados: painel.Painel) -> None:
        t = dados.total
        ind = self.indicadores
        ind["processamentos"].atualizar(
            str(dados.processamentos), f"Execuções de processamento no período; "
            f"{dados.processamentos_com_erro} com erro ou bloqueio.",
            f"{dados.processamentos_com_erro} com erro" if dados.processamentos_com_erro else "")
        ind["processados"].atualizar(
            str(t.processados), f"Arquivos gerados (um por conta) a partir de "
            f"{dados.arquivos_de_origem} arquivo(s) de origem. {t.desfeitos} desfeito(s) depois.",
            f"{dados.arquivos_de_origem} origem(ns)")
        ind["sucessos"].atualizar(str(t.sucessos), "Processados sem nenhum aviso.")
        ind["avisos"].atualizar(str(t.avisos), "Processados, mas com aviso a conferir "
                                               "(várias contas, nome repetido, duplicidade...).")
        ind["erros"].atualizar(str(t.erros), f"Itens com erro ou bloqueados pela validação "
                                             f"({t.bloqueados} bloqueado(s)); não processados.",
                               f"{t.bloqueados} bloq." if t.bloqueados else "")
        ind["duplicados"].atualizar(str(t.duplicados), "Conteúdo já processado antes "
                                                       "(mesmo SHA-256).")
        ind["ignorados"].atualizar(str(t.ignorados), "Arquivos que não são extrato do banco "
                                                     "ou não são .RET.")

    def _mostrar_grafico_e_tabela(self, dados: painel.Painel) -> None:
        t = dados.total
        titulos = (TITULO_GRAFICO_PDF if dados.processo == historico.PROCESSO_PDF
                   else TITULO_GRAFICO)
        de = dados.inicio.strftime(FORMATO_DATA) if dados.inicio else "início"
        ate = dados.fim.strftime(FORMATO_DATA) if dados.fim else "hoje"
        self._titulo_grafico.configure(
            text=f"{titulos[dados.granularidade]}   ·   {de} a {ate}")
        if dados.vazio:
            self.grafico.pack_forget()
            self._vazio.configure(text="Nenhum processamento no período."
                                  if dados.processo == historico.PROCESSO_BANCARIO
                                  else "Nenhuma renomeação de PDF no período.")
            self._vazio.pack(fill="x", pady=px(30))
        else:
            self._vazio.pack_forget()
            self.grafico.pack(fill="x", pady=(px(6), 0))
            self.grafico.definir(dados.serie)
        self._titulo_tabela.destroy()
        self._titulo_tabela = titulo_secao(self.tabela.master, f"Por {dados.agrupamento.lower()}",
                                           "layouts")
        self._titulo_tabela.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        self.tabela.delete(*self.tabela.get_children())
        for nome, c in dados.grupos:
            taxa = f"{100 * c.processados / c.itens:.0f}%" if c.itens else "—"
            tags = ("erro",) if c.erros else ("aviso",) if c.avisos else ()
            self.tabela.insert("", "end", tags=tags, values=(
                nome, c.itens, c.processados, c.sucessos, c.avisos, c.erros, c.ignorados,
                c.duplicados, c.desfeitos, taxa))
        if dados.grupos:
            self.tabela.insert("", "end", tags=("neutro",), values=(
                "Total", t.itens, t.processados, t.sucessos, t.avisos, t.erros, t.ignorados,
                t.duplicados, t.desfeitos,
                f"{100 * t.processados / t.itens:.0f}%" if t.itens else "—"))

    def capturar_estado(self) -> dict:
        return {"periodo": self._periodo.estado(), "agrupar": self._agrupar.get(),
                "processo": self._processo.get()}

    def restaurar_estado(self, estado: dict) -> None:
        self._periodo.restaurar(estado["periodo"])
        self._processo.set(estado["processo"])
        agrupar = estado["agrupar"]
        self._mudou_processo()  # ajusta opções e títulos (e atualiza)
        if agrupar in painel.AGRUPAMENTOS_POR_PROCESSO[self.processo]:
            self._agrupar.set(agrupar)
            self.atualizar()
