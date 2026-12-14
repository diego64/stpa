"""=================================================================================================
 *  SPTA | paginas/processamento — seleção → análise → processamento → conferência
 *  Regras de negócio → servico.analisar / servico.processar (planejador e executor existentes,
 *                      mais hash, duplicidade, histórico e eventos)
 *  Esta página       → apresentação, bloqueio de clique duplicado e tarefas em segundo plano
 *  Ordem visual      → título + etapas | Banco | Arquivos + Processar | indicadores | lista |
 *                      rodapé
 *  Etapas            → 1. Selecionar → 2. Analisar/Validar → 3. Processar (selecao.etapa_atual)
 *  Arrastar e soltar → na área Arquivos e na lista: pastas e .RET entram na seleção; o resto é
 *                      ignorado com aviso (interface/arrastar_soltar + selecao.separar_soltos)
 *  Banco             → seletor com selo/cor de cada banco (interface/identidade_bancos) e
 *                      "Mais bancos" acima de 6; abaixo, chips COMPE e Layouts (clicar num
 *                      layout filtra a lista); o último banco usado volta na próxima abertura
 *  Lista vazia       → ZonaEntrada: botões de seleção, Favoritos e Últimos usados (5 pastas)
 *  Processar         → desabilitado mostra o motivo na dica e em texto discreto abaixo
 *  Lista             → filtro rápido (Todos | Sucesso | Avisos | Erros, com contagem),
 *                      colunas redimensionáveis/reordenáveis (salvas nas preferências),
 *                      painel lateral de detalhes recolhível e menu de contexto por linha
 *                      (abrir local, copiar caminhos, marcar, remover da lista)
 *  Progresso         → rodapé: barra (indeterminada na análise; com % e tempo restante no
 *                      processamento) e Cancelar seguro (para entre arquivos, nunca no meio)
 *  Fim               → aviso flutuante + JanelaResumo (contagens, itens com problema, logs,
 *                      Exportar CSV); o rodapé guarda o último resultado e "Ver resumo"
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from spta import favoritos, nomenclatura, preferencias, servico
from spta.bancos import BANCO_PADRAO, BANCOS, Banco, banco_por_codigo
from spta.interface import (
    arrastar_soltar,
    atalhos,
    icones,
    progresso,
    selecao,
    sistema,
    tabela_modelo,
    tema,
)
from spta.interface.apresentacao import (
    CABECALHO_TSV,
    EstadoProcessamento,
    LinhaTabela,
    Resumo,
    TipoBadge,
    estado_apos_analise,
    estado_apos_processamento,
    filtrar,
    montar_linhas,
    opcoes_de_filtro,
    resumir,
    texto_resultado_analise,
)
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.aviso_flutuante import mostrar_aviso
from spta.interface.componentes.barra_progresso import BarraProgresso
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.caixa_selecao import CaixaSelecao
from spta.interface.componentes.campo_pesquisa import CampoPesquisa
from spta.interface.componentes.chip import Chip
from spta.interface.componentes.detalhes import abrir_detalhes
from spta.interface.componentes.dica import associar_dica
from spta.interface.componentes.etapas import IndicadorEtapas
from spta.interface.componentes.foco import focavel
from spta.interface.componentes.fundo_arredondado import FundoArredondado
from spta.interface.componentes.indicador import FaixaIndicadores
from spta.interface.componentes.janela_resumo import JanelaResumo
from spta.interface.componentes.painel_detalhes import LARGURA_PAINEL, PainelDetalhes
from spta.interface.componentes.painel_filtros import Filtros, PainelFiltros
from spta.interface.componentes.seletor_banco import TEXTO_SEM_FORMATO, SeletorBanco
from spta.interface.componentes.tabela import TabelaArquivos
from spta.interface.componentes.zona_entrada import ZonaEntrada
from spta.interface.identidade_bancos import fichas
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina
from spta.interface.resumo_final import ResumoFinal
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px
from spta.planejador import PlanoDaPasta, caminhos_inexistentes

TITULO = "SPTA"
SEPARADOR_CAMINHOS = ";"
FORMATO_DATA_HORA = "%d/%m/%Y %H:%M"
PALETA_DO_BADGE = {TipoBadge.SUCESSO: "verde", TipoBadge.AVISO: "laranja",
                   TipoBadge.ERRO: "vermelho", TipoBadge.INFO: "azul",
                   TipoBadge.NEUTRO: "cinza"}
ICONE_DO_ESTADO = {
    EstadoProcessamento.AGUARDANDO: "relogio", EstadoProcessamento.ANALISANDO: "sincronizar",
    EstadoProcessamento.PRONTO: "processar", EstadoProcessamento.NADA_A_PROCESSAR: "info",
    EstadoProcessamento.PROCESSANDO: "sincronizar", EstadoProcessamento.CONCLUIDO: "sucesso",
    EstadoProcessamento.CONCLUIDO_COM_AVISOS: "aviso",
    EstadoProcessamento.CONCLUIDO_COM_ERROS: "erro", EstadoProcessamento.ERRO: "erro"}
ALTURA_MINIMA_CONTEUDO = 640  # abaixo disso a página rola; acima, a tabela cresce
MENSAGEM_INICIAL = "Pronto para processar."
TEXTO_CAMPO_VAZIO = "Selecione uma pasta ou arquivos..."
TABELA_VAZIA = ("Nenhum arquivo processado.",
                "Selecione uma pasta ou arquivo(s) e clique em Processar.")
ROTULO_ULTIMO_PROCESSAMENTO = "Último processamento:"
INTERVALO_PROGRESSO_MS = 150
DICA_CANCELAR = ("Cancela com segurança: o arquivo em andamento é concluído (um arquivo nunca "
                 "fica pela metade) e os demais permanecem na pasta de origem. (Esc)")
ESPACO_SECAO = tema.ESPACO_BLOCO  # distância vertical entre os blocos da página
TABELA_LENDO = ("Lendo arquivos...", "A lista aparece assim que a análise terminar.")
TEXTO_REANALISAR = ("Reanalisar (F5): lê de novo os arquivos selecionados com o banco, a opção "
                    "de subpastas e a regra de nomenclatura atuais.\nNada é alterado no disco.")
DESCRICAO_ETAPA = {
    selecao.Etapa.SELECIONAR: "Escolha o banco e selecione (ou arraste para cá) pastas e "
                              "arquivos .RET.",
    selecao.Etapa.ANALISAR: "O SPTA lê os arquivos, identifica layout e conta e mostra o novo "
                            "nome e o destino de cada um. Nada é alterado no disco.\n"
                            "Mudou banco, subpastas ou regra de nomenclatura? Use Reanalisar "
                            "(F5).",
    selecao.Etapa.PROCESSAR: "Confira a lista e clique em Processar: os arquivos prontos são "
                             "movidos (ou copiados) para o destino, um log CSV é salvo e a "
                             "execução fica no Histórico.",
}


PREFERENCIA_BANCO = "processamento.banco"
PREFERENCIA_COLUNAS = "processamento.colunas"
PREFERENCIA_DETALHES = "processamento.painel_detalhes"


def banco_inicial() -> Banco:
    """Último banco usado (preferência), ou o padrão se não houver ou não existir mais."""
    try:
        return banco_por_codigo(str(preferencias.obter(PREFERENCIA_BANCO, BANCO_PADRAO.codigo)))
    except KeyError:
        return BANCO_PADRAO


def tipos_de_arquivo(banco: Banco) -> list[tuple[str, str]]:
    return [(f"Extratos {banco.sigla} (.RET)", " ".join(banco.extensoes))]


def separar_caminhos(texto: str) -> list[Path]:
    partes = (p.strip().strip('"') for p in texto.split(SEPARADOR_CAMINHOS))
    return [Path(p) for p in partes if p]


class PaginaProcessamento(tk.Frame):
    def __init__(self, master: tk.Misc, executor: ExecutorEmSegundoPlano,
                 ao_gerar_logs: Callable[[list[Path]], None],
                 ao_analisar: Callable[[list[Path]], None],
                 ao_mudar_banco: Callable[[Banco], None] | None = None) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._executor = executor
        self._ao_gerar_logs, self._ao_analisar_raizes = ao_gerar_logs, ao_analisar
        self._ao_mudar_banco = ao_mudar_banco
        self._banco = banco_inicial()
        self._caminhos = tk.StringVar()
        self._incluir_subpastas = tk.BooleanVar(value=False)
        self._pesquisa = tk.StringVar()
        self._mensagem = tk.StringVar(value=MENSAGEM_INICIAL)
        self._data_processamento = tk.StringVar(value=f"{ROTULO_ULTIMO_PROCESSAMENTO} —")
        self._planos: list[PlanoDaPasta] = []
        self._linhas: list[LinhaTabela] = []
        self._filtros = Filtros()
        self._painel_filtros: PainelFiltros | None = None
        self._estado, self._legenda_estado = EstadoProcessamento.AGUARDANDO, ""
        self._motivo_processar = ""
        self._categoria = tabela_modelo.TODOS
        self._acompanhamento: progresso.Acompanhamento | None = None
        self._ultimo_resumo: ResumoFinal | None = None
        # None = automático (abre só se a tabela couber ao lado); True/False = escolha salva
        self._preferencia_detalhes = preferencias.obter(PREFERENCIA_DETALHES, None)

        # Conteúdo rolável só quando a janela for mais baixa que o mínimo; o rodapé fica fixo.
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        area = AreaRolavel(self, altura_minima=px(ALTURA_MINIMA_CONTEUDO))
        area.grid(row=0, column=0, sticky="nsew")
        self._conteudo = area.conteudo
        self._conteudo.columnconfigure(0, weight=1)
        self._conteudo.rowconfigure(5, weight=1)  # a lista recebe o espaço que sobrar
        self._criar_cabecalho()
        self._criar_banco()
        self._criar_arquivos()
        self._criar_indicadores()
        self._criar_lista()
        self._criar_rodape()

        self._registrar_arrastar_soltar()
        self._zona.definir_recentes(preferencias.ultimas_pastas())
        self._pesquisa.trace_add("write", lambda *_: self._aplicar_filtros())
        self._caminhos.trace_add("write", lambda *_: self._atualizar_fluxo())
        self.bind_all("<Button-1>", self._fechar_filtros_ao_clicar_fora, add="+")
        self._definir_estado(EstadoProcessamento.AGUARDANDO, "Selecione pasta ou arquivos")
        self._atualizar_tudo(reiniciar_selecao=True)

    # ===================================================================== #
    # Montagem da tela
    # ===================================================================== #
    def _bloco(self, linha: int, espaco_acima: int = ESPACO_SECAO) -> tk.Frame:
        """Bloco sem cartão: só alinhamento e espaçamento."""
        bloco = tk.Frame(self._conteudo, bg=tema.FUNDO)
        bloco.grid(row=linha, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                   pady=(px(espaco_acima), 0))
        return bloco

    @staticmethod
    def _rotulo_secao(pai: tk.Misc, texto: str) -> tk.Label:
        return tk.Label(pai, text=texto, bg=tema.FUNDO, fg=tema.TEXTO,
                        font=tema.fonte("secao"), anchor="w")

    def _criar_cabecalho(self) -> None:
        cabecalho = cabecalho_pagina(
            self._conteudo, "Arquivos bancários",
            "Selecione o banco, os arquivos e processe a padronização.")
        cabecalho.grid(row=0, column=0, sticky="ew",
                       padx=px(MARGEM_PAGINA), pady=(px(tema.ESPACO_LG), 0))
        self._etapas = IndicadorEtapas(cabecalho, DESCRICAO_ETAPA.__getitem__)
        # à direita, sob as ações: a faixa grafite não ganha uma linha só para as etapas
        self._etapas.grid(row=1, column=1, sticky="e", padx=(px(16), 0),
                          pady=(px(tema.ESPACO_SM), 0))
        self._botao_reanalisar = Botao(cabecalho.acoes, "Reanalisar", self.reanalisar,
                                       icone="reanalisar")
        self._botao_reanalisar.pack(side="right")
        associar_dica(self._botao_reanalisar, TEXTO_REANALISAR)

    def _criar_banco(self) -> None:
        bloco = self._bloco(1)
        bloco.columnconfigure(1, weight=1)
        self._rotulo_secao(bloco, "Banco:").grid(row=0, column=0, sticky="nw",
                                                 padx=(0, px(tema.ESPACO_MD)), pady=(px(5), 0))
        self._seletor_banco = SeletorBanco(bloco, fichas(BANCOS), self._banco.codigo,
                                           self._trocar_banco, fundo=tema.FUNDO)
        self._seletor_banco.grid(row=0, column=1, sticky="ew")
        self._info_banco = tk.Frame(bloco, bg=tema.FUNDO)
        self._info_banco.grid(row=1, column=1, sticky="w", pady=(px(tema.ESPACO_SM), 0))
        self._chips_layout: dict[str, Chip] = {}
        self._montar_info_banco()

    def _montar_info_banco(self) -> None:
        """Chips "COMPE nnn" e um chip por layout do banco (clicar filtra a lista)."""
        for filho in self._info_banco.winfo_children():
            filho.destroy()
        self._chips_layout.clear()
        banco, pai = self._banco, self._info_banco
        Chip(pai, f"COMPE {banco.compe}", dica="Código do banco na compensação (COMPE)").pack(
            side="left")
        if not banco.tem_formato:
            Chip(pai, TEXTO_SEM_FORMATO, dica="Os arquivos deste banco ainda não podem ser "
                                              "lidos: o layout não foi cadastrado.").pack(
                side="left", padx=(px(tema.ESPACO_SM), 0))
            return
        tk.Label(pai, text="Layouts:", bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno")).pack(side="left",
                                                  padx=(px(tema.ESPACO_MD), px(tema.ESPACO_XS)))
        for layout in banco.layouts:
            chip = Chip(pai, layout, lambda ativo, nome=layout: self._alternar_layout(nome, ativo),
                        ativo=layout in self._filtros.layouts_somente,
                        dica=lambda nome=layout: self._dica_chip(nome))
            chip.pack(side="left", padx=(px(tema.ESPACO_XS), 0))
            self._chips_layout[layout] = chip

    def _dica_chip(self, layout: str) -> str:
        if layout in self._filtros.layouts_somente:
            return f"Filtro ativo: a lista mostra só {layout}.\nClique para remover o filtro."
        return (f"Clique para mostrar só os arquivos {layout} na lista.\n"
                f"Pode marcar mais de um layout.")

    def _alternar_layout(self, layout: str, ativo: bool) -> None:
        if ativo:
            self._filtros.layouts_somente.add(layout)
        else:
            self._filtros.layouts_somente.discard(layout)
        self._aplicar_filtros()

    def _criar_arquivos(self) -> None:
        tk.Frame(self._conteudo, height=1, bg=tema.BORDA).grid(
            row=2, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(px(tema.ESPACO_LG), 0))
        # borda (invisível até o arraste passar por cima) + respiro interno: o conteúdo fica
        # alinhado aos outros blocos porque a margem externa desconta os dois
        borda, respiro = px(tema.ESPESSURA_FOCO), px(tema.ESPACO_XS)
        bloco = tk.Frame(self._conteudo, bg=tema.FUNDO, padx=borda + respiro,
                         pady=borda + respiro)
        self._moldura_arquivos = FundoArredondado(bloco, tema.FUNDO, espessura=borda,
                                                  raio=tema.RAIO_GRANDE)
        bloco.grid(row=3, column=0, sticky="ew", padx=px(MARGEM_PAGINA) - borda - respiro,
                   pady=(px(tema.ESPACO_LG) - borda - respiro, 0))
        self._bloco_arquivos = bloco
        bloco.columnconfigure(0, weight=1)
        self._rotulo_secao(bloco, "Arquivos:").grid(row=0, column=0, columnspan=4, sticky="w",
                                                    pady=(0, px(tema.ESPACO_ENTRE_CONTROLES)))
        campo = ttk.Entry(bloco, textvariable=self._caminhos, style="SPTA.TEntry",
                          font=tema.fonte("texto"))
        campo.grid(row=1, column=0, sticky="ew")
        campo.bind("<Return>", lambda _e: self.reanalisar())
        associar_dica(campo, lambda: "\n".join(map(str, separar_caminhos(self._caminhos.get()))))
        self._texto_campo_vazio = tk.Label(campo, text=TEXTO_CAMPO_VAZIO, bg=tema.BRANCO,
                                           fg=tema.TEXTO_PLACEHOLDER, font=tema.fonte("texto"))
        self._texto_campo_vazio.bind("<Button-1>", lambda _e: campo.focus_set())
        self._caminhos.trace_add("write", lambda *_: self._atualizar_texto_campo())
        self._atualizar_texto_campo()

        self._botao_pasta = Botao(bloco, "Selecionar pasta...", self.escolher_pasta,
                                  icone="pasta")
        self._botao_pasta.grid(row=1, column=1, padx=(px(tema.ESPACO_SM), 0))
        associar_dica(self._botao_pasta, atalhos.com_atalho(
            "Escolhe uma pasta: todos os extratos dela são analisados", "pasta"))
        self._botao_arquivos = Botao(bloco, "Selecionar arquivo(s)...", self.escolher_arquivos,
                                     icone="arquivo")
        self._botao_arquivos.grid(row=1, column=2, padx=(px(tema.ESPACO_ENTRE_CONTROLES), 0))
        associar_dica(self._botao_arquivos, atalhos.com_atalho(
            "Escolhe um ou mais extratos .RET", "arquivos"))
        self._botao_favoritos = Botao(bloco, "Favoritos", self.abrir_favoritos,
                                      icone="favorito")
        self._botao_favoritos.grid(row=1, column=3, padx=(px(tema.ESPACO_ENTRE_CONTROLES), 0))
        self._botao_processar = Botao(bloco, "Processar", self.processar,
                                      icone="processar", variante="primario")
        self._botao_processar.grid(row=1, column=4, padx=(px(tema.ESPACO_MD), 0))
        associar_dica(self._botao_processar, self._dica_processar)

        CaixaSelecao(bloco, "Incluir subpastas (vale para pastas)", self._incluir_subpastas,
                     comando=self.reanalisar, fundo=tema.FUNDO).grid(
            row=2, column=0, sticky="w", pady=(px(tema.ESPACO_SM), 0))
        self._rotulo_motivo = tk.Label(bloco, bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                                       font=tema.fonte("pequeno"), anchor="e")
        self._rotulo_motivo.grid(row=2, column=1, columnspan=4, sticky="e",
                                 pady=(px(tema.ESPACO_SM), 0))
        self._info_nomenclatura = tk.Label(bloco, bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                                           font=tema.fonte("pequeno"), anchor="e")
        self._info_nomenclatura.grid(row=3, column=0, columnspan=5, sticky="e",
                                     pady=(px(tema.ESPACO_XS), 0))
        self._dica_nomenclatura = ""
        associar_dica(self._info_nomenclatura, lambda: self._dica_nomenclatura)
        self.atualizar_nomenclatura()

    def atualizar_nomenclatura(self) -> None:
        """Regra ativa e o nome que o 1º arquivo da lista vai receber (ou um exemplo genérico
        antes da análise). Avisa se a lista foi analisada com outra regra."""
        try:
            ativa = nomenclatura.regra_ativa()
        except Exception:  # noqa: BLE001
            self._info_nomenclatura.configure(text="Nomenclatura: indisponível (banco local)",
                                              fg=tema.VERMELHO)
            self._dica_nomenclatura = "Não foi possível ler a regra ativa no banco local."
            return
        analisada = self._planos[0].regra if self._planos else ativa
        mesma_regra = analisada.assinatura == ativa.assinatura
        real = selecao.exemplo_real(self._linhas) if mesma_regra else None
        if real:
            texto = f"Nomenclatura: {ativa.nome}  →  {real.novo_caminho}  (1º arquivo)"
        else:
            texto = f"Nomenclatura: {ativa.nome}  →  {nomenclatura.exemplo(ativa)}  (exemplo)"
        cor = tema.TEXTO_SECUNDARIO
        if not mesma_regra:
            texto += "   (a lista foi analisada com outra regra: clique em Reanalisar)"
            cor = tema.LARANJA
        self._info_nomenclatura.configure(text=texto, fg=cor)
        self._dica_nomenclatura = selecao.explicar_nomenclatura(ativa, real)

    # --- favoritos ------------------------------------------------------- #
    def abrir_favoritos(self, ancora: tk.Misc | None = None) -> None:
        if self._executor.ocupado:
            return
        try:
            lista = favoritos.listar()
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível ler os favoritos:\n\n{erro}")
            return
        menu = tk.Menu(self, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                       activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                       font=tema.fonte("texto"))
        for favorito in lista:
            menu.add_command(label=favorito.rotulo + ("" if favorito.existe
                                                      else "   (pasta não encontrada)"),
                             command=lambda f=favorito: self.usar_favorito(f))
        if not lista:
            menu.add_command(label="Nenhum favorito ainda", state="disabled")
        menu.add_separator()
        pastas = [c for c in separar_caminhos(self._caminhos.get()) if Path(c).is_dir()]
        menu.add_command(label="Adicionar pasta atual aos favoritos",
                         command=lambda: self.adicionar_favorito(pastas[0]),
                         state="normal" if len(pastas) == 1 else "disabled")
        if lista:
            remover = tk.Menu(menu, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                              activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                              font=tema.fonte("texto"))
            for favorito in lista:
                remover.add_command(label=favorito.rotulo,
                                    command=lambda f=favorito: self.remover_favorito(f))
            renomear = tk.Menu(menu, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                               activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                               font=tema.fonte("texto"))
            for favorito in lista:
                renomear.add_command(label=favorito.rotulo,
                                     command=lambda f=favorito: self.renomear_favorito(f))
            menu.add_cascade(label="Renomear favorito", menu=renomear)
            menu.add_cascade(label="Remover favorito", menu=remover)
        botao = ancora or self._botao_favoritos
        menu.tk_popup(botao.winfo_rootx(), botao.winfo_rooty() + botao.winfo_height())

    def usar_favorito(self, favorito: favoritos.Favorito) -> None:
        if not favorito.existe:
            messagebox.showwarning(TITULO, f"A pasta favorita não foi encontrada:\n\n"
                                         f"{favorito.caminho}\n\nVerifique se ela foi movida "
                                         f"ou se a unidade de rede está conectada.")
            return
        with contextlib.suppress(Exception):  # não impede o uso da pasta
            favoritos.marcar_uso(favorito.id)
        self._usar_caminhos([favorito.caminho])

    def adicionar_favorito(self, pasta: str | Path) -> None:
        try:
            favorito = favoritos.adicionar(pasta)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível adicionar o favorito:\n\n{erro}")
            return
        messagebox.showinfo(TITULO, f"Pasta adicionada aos favoritos:\n\n{favorito.caminho}")

    def renomear_favorito(self, favorito: favoritos.Favorito) -> None:
        nome = simpledialog.askstring(TITULO, f"Novo nome para o favorito:\n{favorito.caminho}",
                                      initialvalue=favorito.nome, parent=self)
        if nome is None:
            return
        try:
            favoritos.renomear(favorito.id, nome)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível renomear o favorito:\n\n{erro}")

    def remover_favorito(self, favorito: favoritos.Favorito) -> None:
        if not messagebox.askyesno(TITULO, f"Remover dos favoritos?\n\n{favorito.caminho}\n\n"
                                           f"A pasta e os arquivos não são alterados."):
            return
        try:
            favoritos.remover(favorito.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível remover o favorito:\n\n{erro}")

    def _atualizar_texto_campo(self) -> None:
        if self._caminhos.get():
            self._texto_campo_vazio.place_forget()
        else:
            self._texto_campo_vazio.place(x=px(9), rely=0.5, anchor="w")

    def _criar_indicadores(self) -> None:
        faixa = FaixaIndicadores(self._conteudo)
        faixa.grid(row=4, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                   pady=(px(ESPACO_SECAO), 0))
        self._ind_total = faixa.adicionar("Total de arquivos", "documentos", "azul")
        self._ind_sucesso = faixa.adicionar("Processados com sucesso", "sucesso", "verde")
        self._ind_erros = faixa.adicionar("Erros", "erro", "vermelho")
        self._ind_status = faixa.adicionar("Status", "status", "cinza",
                                           valor_inicial="Aguardando",
                                           fonte_valor="indicador_texto")

    def _criar_lista(self) -> None:
        bloco = tk.Frame(self._conteudo, bg=tema.FUNDO)
        bloco.grid(row=5, column=0, sticky="nsew", padx=px(MARGEM_PAGINA),
                   pady=(px(ESPACO_SECAO), px(ESPACO_SECAO)))
        bloco.columnconfigure(0, weight=1)
        bloco.rowconfigure(2, weight=1)

        # Linha 1: título | pesquisa, Filtros, Detalhes
        topo = tk.Frame(bloco, bg=tema.FUNDO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        self._titulo_lista = self._rotulo_secao(topo, "Lista de Arquivos (0)")
        self._titulo_lista.pack(side="left")
        self._botao_detalhes = Botao(topo, "Detalhes", self._alternar_detalhes, icone="info")
        self._botao_detalhes.pack(side="right")
        associar_dica(self._botao_detalhes, lambda: (
            "Oculta o painel de detalhes da linha atual." if self._detalhes_visiveis()
            else "Mostra, ao lado da lista, os detalhes da linha atual."))
        self._botao_filtros = Botao(topo, "Filtros", self._alternar_filtros, icone="filtro")
        self._botao_filtros.pack(side="right", padx=(0, px(tema.ESPACO_ENTRE_CONTROLES)))
        self._campo_pesquisa = CampoPesquisa(
            topo, self._pesquisa, altura=32,
            placeholder=f"Pesquisar arquivo... ({atalhos.teclas('pesquisar')})")
        self._campo_pesquisa.pack(side="right", padx=(0, px(tema.ESPACO_ENTRE_CONTROLES)))

        # Linha 2: filtro rápido por status | seleção e Copiar seleção
        barra = tk.Frame(bloco, bg=tema.FUNDO)
        barra.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        tk.Label(barra, text="Mostrar:", bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno")).pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._chips_categoria: dict[str, Chip] = {}
        for categoria in tabela_modelo.CATEGORIAS:
            chip = Chip(barra, tabela_modelo.ROTULOS_CATEGORIA[categoria],
                        ao_alternar=lambda _ativo, c=categoria: self._escolher_categoria(c),
                        ativo=categoria == self._categoria,
                        dica=tabela_modelo.DICAS_CATEGORIA[categoria])
            chip.pack(side="left", padx=(0, px(tema.ESPACO_ENTRE_CONTROLES)))
            self._chips_categoria[categoria] = chip
        self._botao_copiar = Botao(barra, "Copiar seleção", self._copiar_selecao,
                                   icone="copiar", altura=28)
        self._botao_copiar.pack(side="right")
        self._texto_selecao = tk.Label(barra, text="", bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                                       font=tema.fonte("pequeno"))
        self._texto_selecao.pack(side="right", padx=(0, px(tema.ESPACO_MD)))

        self._tabela = TabelaArquivos(
            bloco, ao_mudar_selecao=self._atualizar_selecao,
            ao_abrir_detalhes=lambda linha: abrir_detalhes(self, linha),
            ao_mudar_atual=self._ao_mudar_linha_atual, ao_menu_contexto=self._menu_linha,
            config_colunas=tabela_modelo.ConfigColunas.de_dict(
                preferencias.obter(PREFERENCIA_COLUNAS, None)),
            ao_mudar_colunas=lambda config: preferencias.definir(PREFERENCIA_COLUNAS,
                                                                 config.como_dict()))
        self._tabela.grid(row=2, column=0, sticky="nsew")
        self._painel_detalhes = PainelDetalhes(
            bloco, ao_fechar=self._alternar_detalhes, ao_abrir_local=self._abrir_local,
            ao_copiar_caminho=lambda linha: self._copiar_texto(
                str(linha.item.origem), "Caminho de origem copiado."),
            ao_mais_detalhes=lambda linha: abrir_detalhes(self, linha))
        self._bloco_lista = bloco
        bloco.bind("<Configure>", lambda _e: self._preferencia_detalhes is None
                   and self._aplicar_painel_detalhes(), add="+")
        self._zona = ZonaEntrada(bloco, self.escolher_pasta, self.escolher_arquivos,
                                 self.abrir_favoritos, self.usar_pasta_recente,
                                 arrastar_disponivel=arrastar_soltar.alvo_de(self) is not None)

    def _criar_rodape(self) -> None:
        rodape = tk.Frame(self, bg=tema.AZUL_MARINHO)
        rodape.grid(row=1, column=0, sticky="ew")
        interno = tk.Frame(rodape, bg=tema.AZUL_MARINHO)
        interno.pack(fill="x", padx=px(MARGEM_PAGINA), pady=px(tema.ESPACO_ENTRE_CONTROLES))
        self._icone_rodape = tk.Label(interno, text=icones.glifo("info"),
                                      font=icones.fonte_icone(9), bg=tema.AZUL_MARINHO,
                                      fg=tema.TEXTO_MENU)
        self._icone_rodape.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._rotulo_mensagem = tk.Label(interno, textvariable=self._mensagem, bg=tema.AZUL_MARINHO,
                                         fg=tema.SOBRE_COR, font=tema.fonte("pequeno"), anchor="w")
        self._rotulo_mensagem.pack(side="left", fill="x", expand=True)

        # À direita: o último processamento OU, durante uma tarefa, a barra e o Cancelar
        self._area_ultimo = tk.Frame(interno, bg=tema.AZUL_MARINHO)
        self._area_ultimo.pack(side="right")
        tk.Label(self._area_ultimo, textvariable=self._data_processamento, bg=tema.AZUL_MARINHO,
                 fg=tema.TEXTO_MENU, font=tema.fonte("pequeno")).pack(side="left")
        self._link_resumo = tk.Label(self._area_ultimo, text="Ver resumo", bg=tema.AZUL_MARINHO,
                                     fg=tema.AZUL, font=tema.fonte("link"),
                                     cursor="hand2", takefocus=1)
        self._link_resumo.bind("<Button-1>", lambda _e: self.abrir_ultimo_resumo())
        focavel(self._link_resumo, self.abrir_ultimo_resumo)

        self._faixa_progresso = tk.Frame(interno, bg=tema.AZUL_MARINHO)
        self._barra_progresso = BarraProgresso(self._faixa_progresso, largura=200,
                                               fundo=tema.AZUL_MARINHO)
        self._barra_progresso.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._percentual = tk.Label(self._faixa_progresso, text="", width=5, anchor="e",
                                    bg=tema.AZUL_MARINHO, fg=tema.TEXTO_MENU,
                                    font=tema.fonte("pequeno"))
        self._percentual.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._botao_cancelar = Botao(self._faixa_progresso, "Cancelar",
                                     self.cancelar_processamento, icone="fechar",
                                     fundo_externo=tema.AZUL_MARINHO, altura=28)
        associar_dica(self._botao_cancelar, DICA_CANCELAR)

    # ===================================================================== #
    # Ações (mesmo fluxo da interface anterior)
    # ===================================================================== #
    @property
    def banco(self) -> Banco:
        return self._banco

    def selecionar_banco(self, codigo: str) -> None:
        """Mesmo efeito de clicar no botão do banco."""
        if codigo != self._banco.codigo and not self._executor.ocupado:
            self._seletor_banco.selecionar(codigo)
            self._trocar_banco(codigo)

    def _trocar_banco(self, codigo: str) -> None:
        if self._executor.ocupado:  # segurança extra: o seletor já fica desabilitado
            self._seletor_banco.selecionar(self._banco.codigo)
            return
        self._banco = banco_por_codigo(codigo)
        preferencias.definir(PREFERENCIA_BANCO, codigo)
        self._filtros.layouts_somente.clear()  # os layouts mudam com o banco
        self._montar_info_banco()
        if self._ao_mudar_banco:
            self._ao_mudar_banco(self._banco)
        if self._caminhos.get().strip():
            self.analisar()  # a lista passa a refletir o modelo do banco escolhido
        else:
            self._mensagem.set(MENSAGEM_INICIAL)

    def escolher_pasta(self) -> None:
        if self._executor.ocupado:
            return
        # O seletor de pasta do Windows não mostra arquivos: abre o explorador filtrado em
        # .RET e usa a PASTA do extrato clicado (a pasta inteira é analisada).
        arquivo = filedialog.askopenfilename(
            title=f"Abra a pasta e clique em qualquer extrato {self._banco.sigla} "
                  f"(a pasta inteira será usada)",
            filetypes=tipos_de_arquivo(self._banco))
        if arquivo:
            self._usar_caminhos([str(Path(arquivo).parent)])

    def escolher_arquivos(self) -> None:
        if self._executor.ocupado:
            return
        arquivos = filedialog.askopenfilenames(
            title=f"Selecione o(s) extrato(s) {self._banco.sigla}",
            filetypes=tipos_de_arquivo(self._banco))
        if arquivos:
            self._usar_caminhos(arquivos)

    # --- arrastar e soltar / últimos usados ------------------------------- #
    def _registrar_arrastar_soltar(self) -> None:
        arrastar_soltar.registrar_zona(self._bloco_arquivos, self.soltar_itens,
                                       self._destacar_arquivos)
        arrastar_soltar.registrar_zona(self._bloco_lista, self.soltar_itens,
                                       self._destacar_lista)

    def _destacar_arquivos(self, ativo: bool) -> None:
        self._moldura_arquivos.definir_borda(tema.AZUL_FORTE if ativo else None)

    def _destacar_lista(self, ativo: bool) -> None:
        self._zona.destacar(ativo)
        self._atualizar_fluxo()  # mostra a zona sobre a lista preenchida só durante o arraste

    def soltar_itens(self, caminhos: list[str]) -> None:
        """Itens arrastados do Explorer: pastas e .RET entram na seleção atual."""
        if self._executor.ocupado:
            mostrar_aviso(self, "Aguarde a análise ou o processamento em andamento terminar "
                                "para adicionar arquivos.", "aviso")
            return
        itens = selecao.separar_soltos(caminhos)
        if itens.ignorados:
            mostrar_aviso(self, selecao.descrever_ignorados(itens.ignorados), "aviso",
                          titulo="Itens ignorados")
        if itens.aceitos:
            self.adicionar_caminhos(itens.aceitos)

    def adicionar_caminhos(self, caminhos: Iterable[str | Path]) -> None:
        atuais = separar_caminhos(self._caminhos.get())
        self._usar_caminhos(selecao.juntar_caminhos(atuais, caminhos))

    def usar_pasta_recente(self, pasta: str) -> None:
        if self._executor.ocupado:
            return
        if not Path(pasta).is_dir():
            mostrar_aviso(self, f"A pasta não foi encontrada:\n{pasta}\n\nVerifique se ela foi "
                                f"movida ou se a unidade de rede está conectada.", "aviso")
            return
        self._usar_caminhos([pasta])

    def _registrar_ultimas_pastas(self, caminhos: list[Path]) -> None:
        recentes = preferencias.registrar_pastas(selecao.pastas_de(caminhos))
        self._zona.definir_recentes(recentes)

    def _usar_caminhos(self, caminhos: Iterable[str]) -> None:
        self._caminhos.set(f"{SEPARADOR_CAMINHOS} ".join(str(Path(c)) for c in caminhos))
        self.analisar()

    def carregar_arquivos(self, banco_codigo: str, caminhos: list[str]) -> None:
        """Usado pelo monitoramento: escolhe o banco e analisa os arquivos (não processa)."""
        if self._executor.ocupado:
            return
        self._caminhos.set("")  # evita reanalisar a lista anterior ao trocar o banco
        self.selecionar_banco(banco_codigo)
        self._usar_caminhos(caminhos)

    def reanalisar(self) -> None:
        if self._caminhos.get().strip():
            self.analisar()

    def analisar(self) -> None:
        if self._executor.ocupado:
            return
        caminhos = separar_caminhos(self._caminhos.get())
        invalidos = caminhos_inexistentes(caminhos)
        if not caminhos or invalidos:
            detalhe = "\n".join(map(str, invalidos))
            messagebox.showerror(TITULO, f"Pasta ou arquivo não encontrado.\n\n{detalhe}".strip())
            return

        self._registrar_ultimas_pastas(caminhos)
        incluir_subpastas, banco = self._incluir_subpastas.get(), self._banco
        self._iniciar_tarefa(EstadoProcessamento.ANALISANDO,
                             f"Lendo arquivos com o modelo {banco.sigla}...",
                             lambda: servico.analisar(caminhos, incluir_subpastas, banco),
                             self._concluir_analise)

    def processar(self) -> None:
        resumo = resumir(self._planos)
        if self._executor.ocupado or not resumo.itens_prontos:
            return
        duplicados = sum(1 for plano in self._planos for item in plano.itens
                         if item.pronto and item.duplicidade)
        alerta = (f"ATENÇÃO: {duplicados} item(ns) com conteúdo já processado anteriormente "
                  f"(veja os avisos na lista).\n" if duplicados else "")
        if resumo.itens_validacao_aviso:
            alerta += (f"{resumo.itens_validacao_aviso} item(ns) com AVISO na validação "
                       f"(serão processados).\n")
        if resumo.itens_bloqueados:
            alerta += (f"{resumo.itens_bloqueados} item(ns) BLOQUEADO(s) NÃO serão "
                       f"processados.\n")
        alerta += "\n" if alerta else ""
        try:
            ativa = nomenclatura.regra_ativa()
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível ler a regra de nomenclatura "
                                         f"ativa:\n\n{erro}\n\nNenhum arquivo foi alterado.")
            return
        if any(plano.regra.assinatura != ativa.assinatura for plano in self._planos):
            self.atualizar_nomenclatura()
            messagebox.showwarning(TITULO, f"A regra de nomenclatura mudou depois da análise "
                                           f"(agora: {ativa.nome}).\n\nClique em Reanalisar "
                                           f"para ver os novos nomes antes de processar. "
                                           f"Nenhum arquivo foi alterado.")
            return
        if not ativa.padrao:
            alerta += f"Nomenclatura: {ativa.nome} ({nomenclatura.exemplo(ativa)}).\n\n"
        if not messagebox.askyesno(TITULO, f"Organizar {resumo.itens_prontos} item(ns)?\n\n"
                                           f"{alerta}O conteúdo não será alterado, um log CSV "
                                           f"será salvo na pasta e a execução ficará no "
                                           f"Histórico."):
            return
        planos, banco = self._planos, self._banco
        acompanhamento = progresso.Acompanhamento()
        self._acompanhamento = acompanhamento
        self._data_processamento.set(
            f"{ROTULO_ULTIMO_PROCESSAMENTO} {datetime.now().strftime(FORMATO_DATA_HORA)}")
        self._iniciar_tarefa(EstadoProcessamento.PROCESSANDO, "Organizando arquivos...",
                             lambda: servico.processar(
                                 planos, banco, ao_progredir=acompanhamento.informar,
                                 cancelado=lambda: acompanhamento.cancelado),
                             self._concluir_processamento)

    @property
    def processando(self) -> bool:
        return self._acompanhamento is not None and self._executor.ocupado

    def pedir_cancelamento(self) -> None:
        """Esc: confirma antes de cancelar (uma tecla não deve interromper sem querer)."""
        if not self.processando or self._acompanhamento.cancelado:
            return
        if messagebox.askyesno(TITULO, "Cancelar o processamento?\n\nO arquivo em andamento "
                                       "é concluído e os demais ficam na pasta de origem.",
                               icon="warning", default="no"):
            self.cancelar_processamento()

    def cancelar_processamento(self) -> None:
        """Pede o cancelamento; o processamento para antes do próximo arquivo."""
        if self._acompanhamento is None or not self._executor.ocupado:
            return
        self._acompanhamento.cancelar()
        self._botao_cancelar.definir_texto("Cancelando…")
        self._botao_cancelar.habilitar(False)
        self._atualizar_progresso(agendar=False)

    def abrir_ultimo_resumo(self) -> None:
        if self._ultimo_resumo is not None:
            JanelaResumo(self, self._ultimo_resumo)

    # --- barra de progresso no rodapé -------------------------------------- #
    def _mostrar_progresso(self, cancelavel: bool) -> None:
        self._area_ultimo.pack_forget()
        self._faixa_progresso.pack(side="right")
        self._percentual.configure(text="")
        if cancelavel:
            self._barra_progresso.definir(0)
            self._botao_cancelar.definir_texto("Cancelar")
            self._botao_cancelar.habilitar(True)
            self._botao_cancelar.pack(side="left")
        else:
            self._barra_progresso.indeterminada()
            self._botao_cancelar.pack_forget()

    def _esconder_progresso(self) -> None:
        self._barra_progresso.parar()
        self._faixa_progresso.pack_forget()
        self._area_ultimo.pack(side="right")
        if self._ultimo_resumo is not None:
            self._link_resumo.pack(side="left", padx=(px(tema.ESPACO_SM), 0))

    def _atualizar_progresso(self, agendar: bool = True) -> None:
        acompanhamento = self._acompanhamento
        if acompanhamento is None or not self._executor.ocupado:
            return
        retrato = acompanhamento.ler()
        self._mensagem.set(progresso.texto_progresso(retrato))
        if retrato.total:
            self._barra_progresso.definir(retrato.fracao)
            percentual = f"{int(retrato.fracao * 100)}%"
            self._percentual.configure(text=percentual)
            self._ind_status.atualizar(f"Processando {percentual}",
                                       f"{retrato.feitos} de {retrato.total} arquivo(s)")
        if agendar:
            self.after(INTERVALO_PROGRESSO_MS, self._atualizar_progresso)

    # ===================================================================== #
    # Execução em segundo plano
    # ===================================================================== #
    def _iniciar_tarefa(self, estado: EstadoProcessamento, legenda: str, tarefa,
                        ao_concluir: Callable) -> None:
        if not self._executor.executar(tarefa, ao_concluir, self._falhar):
            return
        self._definir_estado(estado, legenda)
        self._mensagem.set("Processando arquivos..." if estado is EstadoProcessamento.PROCESSANDO
                           else "Analisando arquivos...")
        self._habilitar_acoes(False)
        self._aplicar_filtros()
        self.winfo_toplevel().configure(cursor="watch")
        processando = estado is EstadoProcessamento.PROCESSANDO
        self._mostrar_progresso(cancelavel=processando)
        if processando:
            self._atualizar_progresso()

    def _finalizar_tarefa(self) -> None:
        self.winfo_toplevel().configure(cursor="")
        self._esconder_progresso()
        self._habilitar_acoes(True)

    def _concluir_analise(self, planos: list[PlanoDaPasta]) -> None:
        self._planos = planos
        self._finalizar_tarefa()
        self._atualizar_tudo(reiniciar_selecao=True)
        resumo = resumir(planos)
        self._definir_estado(estado_apos_analise(resumo),
                             f"{resumo.itens_prontos} item(ns) pronto(s) para processar "
                             f"(modelo {self._banco.sigla})")
        self._mensagem.set(texto_resultado_analise(resumo))
        self._ao_analisar_raizes([plano.raiz for plano in planos])
        if resumo.itens_com_erro:
            mostrar_aviso(self, f"{resumo.itens_com_erro} item(ns) com erro ou bloqueado(s) não "
                                f"serão processados. Use o filtro “Erros” para vê-los.",
                          tipo="aviso", titulo="Análise concluída")

    def _concluir_processamento(self, resultado: servico.ResultadoProcessamento) -> None:
        logs = resultado.logs
        decorrido = (self._acompanhamento.ler().decorrido if self._acompanhamento else 0.0)
        self._acompanhamento = None
        resumo_final = ResumoFinal(
            itens=tuple(item for plano in self._planos for item in plano.itens),
            duracao_s=decorrido, logs=tuple(logs), execucao_id=resultado.execucao_id,
            cancelado=resultado.cancelado,
            falhas_de_registro=tuple(resultado.falhas_de_registro))
        self._ultimo_resumo = resumo_final
        self._finalizar_tarefa()
        self._atualizar_tudo(reiniciar_selecao=False)
        resumo = resumir(self._planos)
        self._definir_estado(estado_apos_processamento(resumo),
                             f"Log salvo em {len(logs)} pasta(s)")
        self._ao_gerar_logs(logs)
        self.limpar()
        if resultado.cancelado:
            self._definir_estado(EstadoProcessamento.AGUARDANDO,
                                 f"Cancelado: {resultado.nao_executados} não executado(s)")
        self._mensagem.set(resumo_final.frase())
        self._data_processamento.set(
            f"{ROTULO_ULTIMO_PROCESSAMENTO} {datetime.now().strftime(FORMATO_DATA_HORA)}")
        mostrar_aviso(self, resumo_final.frase(), tipo=resumo_final.tipo,
                      titulo=resumo_final.titulo)
        JanelaResumo(self, resumo_final)

    def limpar(self) -> None:
        """Volta campos, lista e indicadores ao estado inicial. O rodapé mantém o resumo e a
        data do último processamento (o detalhe fica no log CSV e na página Logs)."""
        self._planos = []
        self._caminhos.set("")
        self._pesquisa.set("")
        self._filtros.limpar()
        self._definir_estado(EstadoProcessamento.AGUARDANDO, "Selecione pasta ou arquivos")
        self._atualizar_tudo(reiniciar_selecao=True)

    def _falhar(self, erro: BaseException) -> None:
        self._acompanhamento = None
        self._finalizar_tarefa()
        self._atualizar_tudo(reiniciar_selecao=False)
        self._definir_estado(EstadoProcessamento.ERRO, "Falha inesperada")
        self._mensagem.set(f"Erro: {erro}")
        messagebox.showerror(TITULO, f"Ocorreu um erro inesperado:\n\n{erro}")

    # ===================================================================== #
    # Atualização da tela
    # ===================================================================== #
    def _habilitar_acoes(self, ativo: bool) -> None:
        for botao in (self._botao_reanalisar, self._botao_pasta, self._botao_arquivos,
                      self._botao_favoritos):
            botao.habilitar(ativo)
        self._seletor_banco.habilitar(ativo)
        self._atualizar_fluxo()

    def _atualizar_tudo(self, reiniciar_selecao: bool) -> None:
        self._linhas = montar_linhas(self._planos)
        self.atualizar_nomenclatura()
        if reiniciar_selecao:  # arquivos recém-importados já entram todos marcados
            self._tabela.selecionados.clear()
            self._tabela.selecionados.update(linha.indice for linha in self._linhas)
        self._atualizar_indicadores(resumir(self._planos))
        self._aplicar_filtros()
        self._atualizar_selecao()
        self._atualizar_fluxo()
        self._aplicar_painel_detalhes()

    def _atualizar_indicadores(self, resumo: Resumo) -> None:
        self._ind_total.atualizar(
            str(resumo.total_arquivos),
            f"{resumo.total_arquivos} arquivo(s) analisado(s), {resumo.total_itens} item(ns) "
            f"na lista (um arquivo com várias contas gera um item por conta).",
            f"{resumo.total_itens} item(ns)" if resumo.total_itens != resumo.total_arquivos
            else "")
        if resumo.itens_concluidos:
            curta = f"{resumo.itens_concluidos} gerado(s)"
            legenda = (f"{resumo.arquivos_concluidos} arquivo(s) processado(s) com sucesso, "
                       f"gerando {resumo.itens_concluidos} arquivo(s).")
        else:
            curta = f"{resumo.itens_prontos} pronto(s)" if resumo.itens_prontos else ""
            legenda = f"{resumo.itens_prontos} item(ns) pronto(s) para processar."
        self._ind_sucesso.atualizar(str(resumo.arquivos_concluidos), legenda, curta)
        self._ind_sucesso.definir_paleta("verde", colorir_valor=resumo.arquivos_concluidos > 0)
        self._ind_erros.atualizar(str(resumo.itens_com_erro),
                                  f"{resumo.itens_com_erro} item(ns) com erro ou bloqueado(s) "
                                  f"pela validação ({resumo.itens_bloqueados} bloqueado(s)). "
                                  f"Filtre por Status para vê-los." if resumo.itens_com_erro
                                  else "Nenhum erro encontrado.")
        self._ind_erros.definir_paleta("vermelho", colorir_valor=resumo.itens_com_erro > 0)

    def _definir_estado(self, estado: EstadoProcessamento, legenda: str) -> None:
        self._estado, self._legenda_estado = estado, legenda
        paleta = PALETA_DO_BADGE[estado.badge]
        self._ind_status.atualizar(estado.texto, legenda)
        self._ind_status.definir_paleta(paleta, colorir_valor=True)
        self._ind_status.definir_icone(ICONE_DO_ESTADO[estado])
        cor = {"verde": tema.SUCESSO_SOBRE_GRAFITE, "laranja": tema.AVISO_SOBRE_GRAFITE,
               "vermelho": tema.ERRO_SOBRE_GRAFITE}.get(paleta, tema.TEXTO_MENU)  # rodapé grafite
        self._icone_rodape.configure(fg=cor)
        self._atualizar_fluxo()

    def _atualizar_fluxo(self) -> None:
        """Etapa atual, motivo do Processar desabilitado, Reanalisar e zona de entrada."""
        resumo = resumir(self._planos)
        ocupado = self._executor.ocupado
        tem_caminhos = bool(self._caminhos.get().strip())
        analisando = self._estado is EstadoProcessamento.ANALISANDO and ocupado
        processando = self._estado is EstadoProcessamento.PROCESSANDO and ocupado
        self._etapas.definir(selecao.etapa_atual(tem_caminhos, bool(self._planos),
                                                 resumo.itens_prontos, analisando, processando),
                             em_andamento=analisando or processando)
        self._motivo_processar = selecao.motivo_processar_desabilitado(
            ocupado, tem_caminhos, bool(self._planos), resumo.total_itens, resumo.itens_prontos,
            banco_tem_formato=self._banco.tem_formato)
        self._botao_processar.habilitar(not self._motivo_processar)
        self._rotulo_motivo.configure(text=self._motivo_processar)
        self._botao_reanalisar.habilitar(not ocupado and tem_caminhos)
        if self._zona.destacada or (not self._planos and not ocupado):
            self._zona.place(in_=self._tabela, x=0, y=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(self._zona)  # Canvas.lift é tag_raise (itens), não a janela
        else:
            self._zona.place_forget()

    def _dica_processar(self) -> str:
        if self._motivo_processar:
            return f"Processar indisponível: {self._motivo_processar}."
        prontos = resumir(self._planos).itens_prontos
        return atalhos.com_atalho(
            f"Organiza {prontos} item(ns) pronto(s): move ou copia cada um para o destino "
            f"mostrado na lista. Pede confirmação antes", "processar")

    @property
    def estado(self) -> EstadoProcessamento:
        return self._estado

    # --- troca de tema: a página é recriada e volta exatamente como estava ------ #
    def capturar_estado(self) -> dict:
        return {"banco": self._banco.codigo, "caminhos": self._caminhos.get(),
                "subpastas": self._incluir_subpastas.get(), "pesquisa": self._pesquisa.get(),
                "filtros": self._filtros, "planos": self._planos,
                "selecionados": set(self._tabela.selecionados),
                "categoria": self._categoria, "ordem": self._tabela.ordem,
                "atual": self._tabela.atual.item if self._tabela.atual else None,
                "estado": (self._estado, self._legenda_estado),
                "mensagem": self._mensagem.get(),
                "data_processamento": self._data_processamento.get(),
                "ultimo_resumo": self._ultimo_resumo}

    def restaurar_estado(self, estado: dict) -> None:
        self._banco = banco_por_codigo(estado["banco"])
        self._seletor_banco.selecionar(self._banco.codigo)
        if self._ao_mudar_banco:
            self._ao_mudar_banco(self._banco)
        self._caminhos.set(estado["caminhos"])
        self._incluir_subpastas.set(estado["subpastas"])
        self._filtros = estado["filtros"]
        self._categoria = estado.get("categoria", tabela_modelo.TODOS)
        self._montar_info_banco()
        self._planos = estado["planos"]
        self._pesquisa.set(estado["pesquisa"])
        self._atualizar_tudo(reiniciar_selecao=False)
        self._tabela.selecionados.update(estado["selecionados"])
        self._tabela.ordem = estado.get("ordem")
        self._aplicar_filtros()
        self._tabela.definir_atual(estado.get("atual"))
        self._atualizar_selecao()
        self._definir_estado(*estado["estado"])
        self._mensagem.set(estado["mensagem"])
        self._data_processamento.set(estado["data_processamento"])
        self._ultimo_resumo = estado.get("ultimo_resumo")
        self._esconder_progresso()

    def _aplicar_filtros(self) -> None:
        layouts, status = opcoes_de_filtro(self._linhas)
        filtradas = filtrar(self._linhas, self._pesquisa.get(),
                            self._filtros.layouts_visiveis(layouts),
                            self._filtros.status_visiveis(status))
        contagem_categoria = tabela_modelo.contar_categorias(filtradas)
        visiveis = tabela_modelo.filtrar_categoria(filtradas, self._categoria)
        for categoria, chip in self._chips_categoria.items():
            rotulo = tabela_modelo.ROTULOS_CATEGORIA[categoria]
            chip.definir_texto(f"{rotulo} ({contagem_categoria[categoria]})" if self._linhas
                               else rotulo)
            chip.definir_ativo(categoria == self._categoria)
            chip.habilitar(bool(self._linhas))
        if not self._planos:
            vazio, detalhe = TABELA_LENDO if self._executor.ocupado else TABELA_VAZIA
        elif not self._linhas:
            vazio, detalhe = "Nenhum arquivo encontrado nesta seleção.", ""
        elif self._categoria != tabela_modelo.TODOS and filtradas:
            rotulo = tabela_modelo.ROTULOS_CATEGORIA[self._categoria]
            vazio, detalhe = (f"Nenhum item em “{rotulo}”.",
                              "Clique em “Todos” para ver a lista inteira.")
        else:
            vazio, detalhe = "Nenhum arquivo corresponde à pesquisa ou aos filtros.", ""
        self._tabela.exibir(visiveis, vazio, detalhe)
        total = len(self._linhas)
        contagem = str(total) if len(visiveis) == total else f"{len(visiveis)} de {total}"
        self._titulo_lista.configure(text=f"Lista de Arquivos ({contagem})")
        for layout, chip in self._chips_layout.items():
            chip.definir_ativo(layout in self._filtros.layouts_somente)
        ativos = self._filtros.quantidade_ativa
        self._botao_filtros.definir_texto(f"Filtros ({ativos})" if ativos else "Filtros")

    def _atualizar_selecao(self) -> None:
        quantidade = len(self._tabela.selecionados)
        self._texto_selecao.configure(text=f"{quantidade} selecionado(s)" if quantidade else "")
        self._botao_copiar.habilitar(quantidade > 0)

    def _copiar_selecao(self) -> None:
        selecionadas = [linha for linha in self._linhas
                        if linha.indice in self._tabela.selecionados]
        if not selecionadas:
            return
        cabecalho = "\t".join(CABECALHO_TSV)
        self.clipboard_clear()
        self.clipboard_append("\n".join([cabecalho, *(linha.como_tsv() for linha in selecionadas)]))
        self._mensagem.set(f"{len(selecionadas)} linha(s) copiada(s) para a área de "
                           f"transferência.")

    # --- lista: filtro rápido, painel de detalhes e menu de contexto --------- #
    def _escolher_categoria(self, categoria: str) -> None:
        self._categoria = categoria  # escolha única: clicar no ativo mantém ativo
        self._aplicar_filtros()

    def _alternar_detalhes(self) -> None:
        self._preferencia_detalhes = not self._detalhes_visiveis()
        preferencias.definir(PREFERENCIA_DETALHES, self._preferencia_detalhes)
        self._aplicar_painel_detalhes()

    def _detalhes_visiveis(self) -> bool:
        if self._preferencia_detalhes is not None:
            return bool(self._preferencia_detalhes)
        necessario = sum(c.largura for c in tabela_modelo.COLUNAS) + LARGURA_PAINEL
        return self._bloco_lista.winfo_width() >= px(necessario + tema.ESPACO_MD)

    def _aplicar_painel_detalhes(self) -> None:
        """O painel aparece quando ligado e há itens na lista (na lista vazia, só a zona)."""
        if self._detalhes_visiveis() and self._planos:
            self._painel_detalhes.grid(row=2, column=1, sticky="ns",
                                       padx=(px(tema.ESPACO_MD), 0))
        else:
            self._painel_detalhes.grid_remove()
        self._botao_detalhes.definir_texto(
            "Ocultar detalhes" if self._detalhes_visiveis() else "Detalhes")
        self._botao_detalhes.habilitar(bool(self._planos))  # lista vazia: não há o que mostrar

    def _ao_mudar_linha_atual(self, linha: LinhaTabela | None) -> None:
        self._painel_detalhes.exibir(linha)

    def _menu_linha(self, linha: LinhaTabela, x: int, y: int) -> None:
        item, ocupado = linha.item, self._executor.ocupado
        marcada = linha.indice in self._tabela.selecionados
        destino_existe = bool(item.concluido and item.destino and item.destino.exists())
        do_mesmo_arquivo = tabela_modelo.itens_da_origem(self._planos, item.origem)
        menu = tk.Menu(self, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                       activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                       disabledforeground=tema.TEXTO_DESABILITADO, font=tema.fonte("texto"))
        menu.add_command(label="Ver detalhes…", accelerator="Enter",
                         command=lambda: abrir_detalhes(self, linha))
        menu.add_command(label="Abrir local do arquivo",
                         command=lambda: self._abrir_local(linha))
        menu.add_command(label="Abrir arquivo processado (destino)",
                         state="normal" if destino_existe else "disabled",
                         command=lambda: self._abrir_caminho(item.destino))
        menu.add_separator()
        menu.add_command(label="Copiar caminho de origem", command=lambda: self._copiar_texto(
            str(item.origem), "Caminho de origem copiado."))
        menu.add_command(label="Copiar novo caminho",
                         state="normal" if linha.novo_caminho else "disabled",
                         command=lambda: self._copiar_texto(
                             str(item.destino or linha.novo_caminho), "Novo caminho copiado."))
        menu.add_command(label="Copiar linha", command=lambda: self._copiar_texto(
            "\t".join(CABECALHO_TSV) + "\n" + linha.como_tsv(), "Linha copiada."))
        menu.add_separator()
        menu.add_command(label="Desmarcar" if marcada else "Marcar", accelerator="Espaço",
                         command=lambda: self._marcar_linha(linha, not marcada))
        rotulo_remover = ("Remover da lista" if do_mesmo_arquivo <= 1 else
                          f"Remover da lista ({do_mesmo_arquivo} itens deste arquivo)")
        menu.add_command(label=rotulo_remover, state="disabled" if ocupado else "normal",
                         command=lambda: self._remover_da_lista(linha))
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _marcar_linha(self, linha: LinhaTabela, marcar: bool) -> None:
        if marcar:
            self._tabela.selecionados.add(linha.indice)
        else:
            self._tabela.selecionados.discard(linha.indice)
        self._aplicar_filtros()
        self._atualizar_selecao()

    def _abrir_local(self, linha: LinhaTabela) -> None:
        self._abrir_caminho(linha.item.origem)

    def _abrir_caminho(self, caminho: Path | None) -> None:
        if caminho is None or not sistema.abrir_local(caminho):
            mostrar_aviso(self, f"Não encontrado: {caminho}" if caminho else "Sem caminho.",
                          tipo="aviso", titulo="Não foi possível abrir")

    def _copiar_texto(self, texto: str, mensagem: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(texto)
        self._mensagem.set(mensagem)

    def _remover_da_lista(self, linha: LinhaTabela) -> None:
        """Tira o arquivo só da lista desta análise (nada é apagado do disco). Todos os itens
        do mesmo arquivo saem juntos; se ele foi escolhido como arquivo, sai da seleção."""
        if self._executor.ocupado:
            return
        origem = linha.item.origem
        marcados = {id(linha_.item) for linha_ in self._linhas
                    if linha_.indice in self._tabela.selecionados}
        self._planos = tabela_modelo.remover_origem(self._planos, origem)
        caminhos = separar_caminhos(self._caminhos.get())
        restantes = [c for c in caminhos if Path(c) != origem]
        if len(restantes) != len(caminhos):
            self._caminhos.set(f"{SEPARADOR_CAMINHOS} ".join(map(str, restantes)))
            dica = ""
        else:
            dica = " Reanalisar (F5) traz de volta."
        self._atualizar_tudo(reiniciar_selecao=False)
        self._tabela.selecionados.clear()
        self._tabela.selecionados.update(linha_.indice for linha_ in self._linhas
                                         if id(linha_.item) in marcados)
        self._aplicar_filtros()
        self._atualizar_selecao()
        self._mensagem.set(f"{origem.name} removido da lista. Nada foi apagado do disco.{dica}")

    # --- filtros ---------------------------------------------------------- #
    def _alternar_filtros(self) -> None:
        if self._painel_filtros is not None and self._painel_filtros.winfo_exists():
            self._painel_filtros.destroy()
            self._painel_filtros = None
            return
        layouts, status = opcoes_de_filtro(self._linhas)
        self._painel_filtros = PainelFiltros(self, self._botao_filtros, self._filtros,
                                             layouts, status, self._aplicar_filtros)

    def _fechar_filtros_ao_clicar_fora(self, evento: tk.Event) -> None:
        painel = self._painel_filtros
        if painel is None or not painel.winfo_exists():
            return
        widget = evento.widget if isinstance(evento.widget, tk.Misc) else None
        if widget is self._botao_filtros or painel.contem(widget):
            return
        painel.destroy()
        self._painel_filtros = None

    def focar_pesquisa(self) -> None:
        self._campo_pesquisa.focar()
