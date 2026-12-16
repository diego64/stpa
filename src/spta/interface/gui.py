"""=================================================================================================
 *  SPTA | interface/gui — janela principal: menu lateral e páginas
 *  Atalhos → interface/atalhos (Ctrl+O, Ctrl+Shift+O, Ctrl+Enter, F5, Ctrl+F, Esc, F1,
 *            Ctrl+M, Ctrl+1...4 para ir às telas de Operação); a página é resolvida na hora
 *            (sobrevive à troca de tema)
 *  Tema    → botão no canto superior direito de cada página alterna claro (padrão) / escuro;
 *            a janela é remontada com as novas cores e o estado da tela volta. O último
 *            tema escolhido fica nas preferências e é usado na próxima abertura
 *  Menu    → estrutura em interface/navegacao (seções Operação | Consultas | Sistema; em
 *            Operação: Arquivos bancários, Renomear PDF, Agendamento e Monitoramento, todos no
 *            mesmo nível). Menu aberto/recolhido (e submenus, se um dia houver) nas
 *            preferências; chaves antigas (grupo "Processamento") são ignoradas sem erro.
 *            Arquivos bancários ganha um selo "●" enquanto processa (o Monitoramento, o número
 *            de arquivos novos)
 *  Fechar  → bloqueado enquanto há análise/processamento em andamento
 *  Arrastar e soltar → ativado uma vez na janela (interface/arrastar_soltar); as páginas
 *            registram suas zonas e as registram de novo quando são remontadas
 *  Fluidez → só a página visível fica no layout (grid_remove nas demais): mudar a largura
 *            (menu, janela) recalcula uma página, não todas
 *  Carregamento → tela com progresso na abertura e na troca de tema (componentes/carregamento)
 *  Sob demanda  → Layouts, Configurações e Ajuda (independentes) são montadas depois que a
 *                 janela aparece, uma por vez; se clicadas antes, são montadas na hora
 *  Ícone   → assets/icone/spta.ico na barra de título, na barra de tarefas e nos diálogos
 *            (o mesmo arquivo é o ícone do SPTA.exe, definido em SPTA.spec); variante de
 *            fundo escuro, como spta_escuro.png (tela de carregamento grafite). spta.png, de
 *            fundo claro, fica para o README. Artes originais em image/
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import ctypes
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox

from spta import __version__, eventos, monitoramento, preferencias
from spta.bancos import BANCO_PADRAO, Banco
from spta.interface import arrastar_soltar, atalhos, fontes, navegacao, tema
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.carregamento import TelaCarregamento
from spta.interface.componentes.menu_lateral import MenuLateral, montar_itens
from spta.interface.paginas._base import definir_acao_global
from spta.interface.paginas.agendamento import PaginaAgendamento
from spta.interface.paginas.ajuda import PaginaAjuda
from spta.interface.paginas.configuracoes import PaginaConfiguracoes
from spta.interface.paginas.contas import PaginaContas
from spta.interface.paginas.historico import PaginaHistorico
from spta.interface.paginas.lancamentos import PaginaLancamentos
from spta.interface.paginas.layouts import PaginaLayouts
from spta.interface.paginas.logs import PaginaLogs
from spta.interface.paginas.monitoramento import PaginaMonitoramento
from spta.interface.paginas.painel import PaginaPainel
from spta.interface.paginas.processamento import PaginaProcessamento
from spta.interface.paginas.renomear_pdf import PaginaRenomearPdf
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px

NOME_SISTEMA = "Sistema de Padronização e Transformação de Arquivos"
TITULO_JANELA = f"{NOME_SISTEMA}  v{__version__}"
TAMANHO_INICIAL, TAMANHO_MINIMO = (1360, 860), (1080, 680)
FRACAO_MAXIMA_LARGURA, FRACAO_MAXIMA_ALTURA = 0.92, 0.84  # deixa espaço p/ barra de tarefas
ATRASO_PRE_CARREGAMENTO_MS = 400  # depois que a janela aparece
INTERVALO_PRE_CARREGAMENTO_MS = 80  # entre uma página e outra (a janela responde no meio)
PASTA_ICONE = Path(__file__).parent / "assets" / "icone"
ICONE_ICO, ICONE_PNG = PASTA_ICONE / "spta.ico", PASTA_ICONE / "spta_escuro.png"
# identifica o app no Windows: a barra de tarefas usa o ícone do SPTA, não o do Python
ID_APLICATIVO_WINDOWS = "SPTA.SistemaPadronizacaoArquivos"

ITENS_MENU = montar_itens(navegacao.DESTINOS)  # a estrutura fica em interface/navegacao
SELO_PROCESSANDO = "●"
INTERVALO_SELO_MS = 1000
PREFERENCIA_MENU_ABERTO = "menu.aberto"
PREFERENCIA_TEMA = "aparencia.tema"
PREFERENCIA_MENU_GRUPOS = "menu.grupos"


# Eventos ligados com bind_all pelos componentes; limpos antes de remontar a janela.
EVENTOS_GLOBAIS = ("<MouseWheel>", "<Shift-MouseWheel>", "<Button-1>")


Progresso = Callable[[str, float], None]  # (mensagem, fração de 0 a 1)


def _sem_progresso(_texto: str, _fracao: float) -> None:
    pass


class JanelaPrincipal:
    def __init__(self, root: tk.Tk, progresso: Progresso | None = None) -> None:
        self._root = root
        self._executor = ExecutorEmSegundoPlano(root)
        self._pagina_atual = navegacao.PAGINA_INICIAL
        self._selo_processando: bool | None = None
        self._pagina_visivel: str | None = None
        self._progresso = progresso or _sem_progresso
        self._pre_carregamento: str | None = None  # id do after() pendente
        # vive fora das páginas: continua rodando quando a janela é remontada (troca de tema)
        self.monitoramento = monitoramento.ServicoMonitoramento()
        self._configurar_janela()
        arrastar_soltar.ativar(root)  # antes das páginas: elas registram suas zonas
        self._montar()
        self._configurar_atalhos()
        self.monitoramento.iniciar()
        self._root.after(INTERVALO_SELO_MS, self._atualizar_selo)

    def _montar(self) -> None:
        """Cria menu e páginas com as cores do tema atual.
        Nome do sistema e versão ficam só na barra de título do Windows."""
        root = self._root
        grupos = preferencias.obter(PREFERENCIA_MENU_GRUPOS, {})
        self._menu = MenuLateral(root, ITENS_MENU, self._mostrar_pagina, __version__,
                                 inicia_aberto=preferencias.obter(PREFERENCIA_MENU_ABERTO, None),
                                 grupos_abertos=grupos if isinstance(grupos, dict) else {},
                                 ao_mudar_estado=self._salvar_estado_menu)
        self._menu.grid(row=0, column=0, sticky="ns")
        self._mostrar_banco(BANCO_PADRAO)
        area = tk.Frame(root, bg=tema.FUNDO)
        area.grid(row=0, column=1, sticky="nsew")
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)

        self._botoes_tema: list[Botao] = []
        definir_acao_global(self._criar_botao_tema)

        total, etapa = 7, iter(range(1, 8))

        def avancar(texto: str) -> None:
            self._progresso(texto, next(etapa) / total)

        avancar("Carregando logs…")
        self._logs = PaginaLogs(area)
        avancar("Carregando histórico…")
        self._historico = PaginaHistorico(area, self._executor)
        avancar("Carregando processamento…")
        self.processamento = PaginaProcessamento(
            area, self._executor, ao_gerar_logs=self._logs.registrar_logs,
            ao_analisar=self._logs.registrar_pastas, ao_mudar_banco=self._mostrar_banco)
        avancar("Carregando renomeação de PDF…")
        self._renomear_pdf = PaginaRenomearPdf(area, self._executor)
        avancar("Carregando painel…")
        self._painel = PaginaPainel(area)
        avancar("Carregando monitoramento…")
        self._monitoramento = PaginaMonitoramento(
            area, self.monitoramento, self._levar_ao_processamento,
            lambda total: self._menu.definir_etiqueta("monitoramento",
                                                      str(total) if total else ""))
        self._paginas: dict[str, tk.Frame] = {}
        for chave, pagina in (("processamento", self.processamento),
                              ("renomear_pdf", self._renomear_pdf),
                              ("historico", self._historico), ("painel", self._painel),
                              ("monitoramento", self._monitoramento), ("logs", self._logs)):
            self._registrar_pagina(chave, pagina)
        # independentes das demais: montadas depois (pré-carregamento) ou no primeiro clique
        self._fabricas: dict[str, Callable[[], tk.Frame]] = {
            "agendamento": lambda: PaginaAgendamento(area),
            "lancamentos": lambda: PaginaLancamentos(area),
            "contas": lambda: PaginaContas(area),
            "layouts": lambda: PaginaLayouts(area),
            "configuracoes": lambda: PaginaConfiguracoes(area),
            "ajuda": lambda: PaginaAjuda(area),
        }
        self._pagina_visivel = None
        avancar("Abrindo…")
        self._menu.selecionar(self._pagina_atual)
        self._agendar_pre_carregamento(ATRASO_PRE_CARREGAMENTO_MS)

    def _registrar_pagina(self, chave: str, pagina: tk.Frame) -> None:
        """Só a página visível fica no layout; as outras entram quando forem abertas."""
        pagina.grid(row=0, column=0, sticky="nsew")
        pagina.grid_remove()
        self._paginas[chave] = pagina

    def _obter_pagina(self, chave: str) -> tk.Frame:
        if chave not in self._paginas:
            self._registrar_pagina(chave, self._fabricas.pop(chave)())
        return self._paginas[chave]

    def _agendar_pre_carregamento(self, atraso_ms: int) -> None:
        self._cancelar_pre_carregamento()
        if self._fabricas:
            self._pre_carregamento = self._root.after(atraso_ms, self._pre_carregar)

    def _cancelar_pre_carregamento(self) -> None:
        if self._pre_carregamento is not None:
            self._root.after_cancel(self._pre_carregamento)
            self._pre_carregamento = None

    def _pre_carregar(self) -> None:
        """Monta uma página pendente por vez, devolvendo o controle à janela entre elas."""
        self._pre_carregamento = None
        if self._fabricas:
            self._obter_pagina(next(iter(self._fabricas)))
            self._agendar_pre_carregamento(INTERVALO_PRE_CARREGAMENTO_MS)

    # --- tema ----------------------------------------------------------------- #
    def alternar_tema(self) -> None:
        novo = tema.ESCURO if tema.tema_atual() == tema.CLARO else tema.CLARO
        self.aplicar_tema(novo)

    def aplicar_tema(self, nome: str) -> None:
        """Troca as cores e remonta a janela preservando o que o usuário estava fazendo."""
        if self._executor.ocupado or nome == tema.tema_atual():
            return
        estado = self._capturar_estado()
        self._cancelar_pre_carregamento()
        carregando = TelaCarregamento(self._root, ICONE_PNG, "Aplicando tema…", sobre=self._root)
        self._progresso = carregando.etapa
        try:
            tema.aplicar_tema(nome, self._root)
            for evento in EVENTOS_GLOBAIS:
                self._root.unbind_all(evento)
            for filho in self._root.winfo_children():
                if filho is not carregando.janela:
                    filho.destroy()
            self._montar()
            self._restaurar_estado(estado)
            self._root.update_idletasks()  # a janela já redesenhada quando a tela sair
            preferencias.definir(PREFERENCIA_TEMA, nome)
        finally:
            self._progresso = _sem_progresso
            carregando.fechar()

    def encerrar_carregamento(self) -> None:
        """Depois da abertura, novas montagens não avisam mais a tela de carregamento."""
        self._progresso = _sem_progresso

    def _capturar_estado(self) -> dict:
        return {"pagina": self._pagina_atual, "menu_aberto": self._menu.aberto,
                "processamento": self.processamento.capturar_estado(),
                "logs": self._logs.capturar_estado(),
                "historico": self._historico.capturar_estado(),
                "painel": self._painel.capturar_estado(),
                "renomear_pdf": self._renomear_pdf.capturar_estado(),
                "grupos": self._menu.grupos_abertos}

    def _restaurar_estado(self, estado: dict) -> None:
        self._menu.definir_aberto(estado["menu_aberto"])
        self._logs.restaurar_estado(estado["logs"])
        self._historico.restaurar_estado(estado["historico"])
        self._painel.restaurar_estado(estado["painel"])
        self.processamento.restaurar_estado(estado["processamento"])
        self._renomear_pdf.restaurar_estado(estado["renomear_pdf"])
        for grupo, aberto in estado["grupos"].items():
            if grupo in self._menu.grupos_abertos:
                self._menu.definir_grupo_aberto(grupo, aberto)
        self._selo_processando = None  # menu novo: o selo é posto de novo
        self._menu.selecionar(navegacao.resolver(estado["pagina"]))

    def _configurar_janela(self) -> None:
        root = self._root
        root.title(TITULO_JANELA)
        _aplicar_icone(root)
        largura = min(px(TAMANHO_INICIAL[0]),
                      int(root.winfo_screenwidth() * FRACAO_MAXIMA_LARGURA))
        altura = min(px(TAMANHO_INICIAL[1]),
                     int(root.winfo_screenheight() * FRACAO_MAXIMA_ALTURA))
        x = (root.winfo_screenwidth() - largura) // 2
        y = max(0, (root.winfo_screenheight() - altura) // 2 - px(24))
        root.geometry(f"{largura}x{altura}+{x}+{y}")
        root.minsize(min(px(TAMANHO_MINIMO[0]), largura), min(px(TAMANHO_MINIMO[1]), altura))
        if sys.platform == "win32":
            root.state("zoomed")  # abre sempre maximizada; restaurar volta ao tamanho acima
        root.protocol("WM_DELETE_WINDOW", self._fechar)

    def _criar_botao_tema(self, pai: tk.Misc) -> Botao:
        """Botão de tema no canto superior direito (um no cabeçalho de cada página)."""
        escuro = tema.tema_atual() == tema.ESCURO
        botao = Botao(pai, "Tema claro" if escuro else "Tema escuro", self.alternar_tema,
                      icone="sol" if escuro else "lua")
        self._botoes_tema.append(botao)
        return botao

    def _mostrar_banco(self, banco: Banco) -> None:
        self._root.title(TITULO_JANELA)

    def _salvar_estado_menu(self) -> None:
        preferencias.definir(PREFERENCIA_MENU_ABERTO, self._menu.aberto)
        preferencias.definir(PREFERENCIA_MENU_GRUPOS, self._menu.grupos_abertos)

    def _configurar_atalhos(self) -> None:
        """Liga as teclas de interface/atalhos. A página é buscada na hora (depois de uma
        troca de tema ela é outra) e o atalho não age sobre diálogos abertos."""
        def na_pagina_processamento(nome_metodo: str):
            def executar(_evento=None):
                if self._dialogo_aberto():
                    return None
                self._menu.selecionar("processamento")
                getattr(self.processamento, nome_metodo)()
                return "break"
            return executar

        def pesquisar(_evento=None):
            if self._dialogo_aberto():
                return None
            pagina = self._paginas.get(self._pagina_atual)
            if pagina is not None and hasattr(pagina, "focar_pesquisa"):
                pagina.focar_pesquisa()
            else:
                na_pagina_processamento("focar_pesquisa")()
            return "break"

        def cancelar(_evento=None):
            if self._executor.ocupado and self.processamento.processando:
                self.processamento.pedir_cancelamento()
                return "break"
            return None

        def ajuda(_evento=None):
            self._menu.selecionar("ajuda")
            return "break"

        def menu(_evento=None):
            self._menu.alternar()
            return "break"

        def pela_pagina(acao: str, padrao):
            """A página atual pode tratar o atalho (ao_atalho → True); senão vale o padrão."""
            def executar(evento=None):
                if self._dialogo_aberto():
                    return None
                pagina = self._paginas.get(self._pagina_atual)
                tratar = getattr(pagina, "ao_atalho", None)
                if tratar is not None and tratar(acao):
                    return "break"
                return padrao(evento) if padrao is not None else None
            return executar

        def ir_para(chave: str):
            def executar(_evento=None):
                self._menu.selecionar(chave)
                return "break"
            return executar

        acoes = {destino.acao_atalho: ir_para(destino.chave)
                 for destino in navegacao.com_atalhos()}
        acoes |= {"pasta": na_pagina_processamento("escolher_pasta"),
                 "arquivos": na_pagina_processamento("escolher_arquivos"),
                 "processar": na_pagina_processamento("processar"),
                 "reanalisar": na_pagina_processamento("reanalisar"),
                 "pesquisar": pesquisar, "cancelar": cancelar, "ajuda": ajuda, "menu": menu}
        for atalho in atalhos.ATALHOS:
            for sequencia in atalho.sequencias:
                self._root.bind(sequencia, pela_pagina(atalho.acao, acoes.get(atalho.acao)))

    def _atualizar_selo(self) -> None:
        """Selo discreto em Arquivos bancários enquanto há processamento (informação que a
        página já tem; só muda o menu quando o estado muda)."""
        try:
            ativo = bool(self.processamento.processando)
            if ativo != self._selo_processando:
                self._selo_processando = ativo
                self._menu.definir_etiqueta("processamento", SELO_PROCESSANDO if ativo else "")
        except tk.TclError:
            return  # janela fechada
        self._root.after(INTERVALO_SELO_MS, self._atualizar_selo)

    def _dialogo_aberto(self) -> bool:
        """Há uma janela modal (grab) aberta sobre a principal?"""
        atual = self._root.grab_current()
        return atual is not None and atual.winfo_toplevel() is not self._root

    def _mostrar_pagina(self, chave: str) -> None:
        self._pagina_atual = chave
        pagina = self._obter_pagina(chave)
        if self._pagina_visivel != chave:
            pagina.grid()
            if self._pagina_visivel is not None:
                self._paginas[self._pagina_visivel].grid_remove()
            self._pagina_visivel = chave
        if chave == "logs":
            self._logs.atualizar()
        elif chave == "historico":
            self._historico.atualizar()
        elif chave == "processamento":
            self.processamento.atualizar_nomenclatura()
        elif chave == "configuracoes":
            pagina.nomenclatura.atualizar()
        elif chave == "monitoramento":
            self._monitoramento.atualizar()
        elif chave == "painel":
            self._painel.atualizar()
        elif chave in ("agendamento", "lancamentos", "contas"):  # consultam só quando abertas
            pagina.atualizar()

    def _fechar(self) -> None:
        if self._executor.ocupado:
            messagebox.showwarning("SPTA", "Aguarde o término da operação em andamento "
                                           "antes de fechar o SPTA.")
            return
        self._cancelar_pre_carregamento()
        self.monitoramento.parar()
        self._executor.encerrar()
        self._root.destroy()

    def _levar_ao_processamento(self, banco_codigo: str, caminhos: list[str]) -> bool:
        """Do monitoramento para Arquivos bancários: só analisa; quem processa é você."""
        if self._executor.ocupado:
            messagebox.showwarning("SPTA", "Aguarde o término da operação em andamento.")
            return False
        self._menu.selecionar("processamento")
        self.processamento.carregar_arquivos(banco_codigo, caminhos)
        return True


def tema_inicial() -> str:
    nome = preferencias.obter(PREFERENCIA_TEMA, tema.CLARO)
    return nome if nome in tema.PALETAS else tema.CLARO


def criar_janela() -> tuple[tk.Tk, JanelaPrincipal]:
    tema.ativar_dpi_windows()
    fontes.registrar_fontes_privadas()
    tema.aplicar_tema(tema_inicial())  # o último usado; na primeira vez, o claro
    eventos.registrar(eventos.INFO, eventos.APLICACAO_INICIO, f"SPTA {__version__}",
                      acao="iniciar")
    root = tk.Tk()
    root.withdraw()  # a janela só aparece montada; até lá, a tela de carregamento
    tema.inicializar(root)
    carregando = TelaCarregamento(root, ICONE_PNG, "Iniciando…")
    try:
        janela = JanelaPrincipal(root, carregando.etapa)
        carregando.etapa("Pronto", 1.0)
        root.deiconify()
        root.update_idletasks()
    finally:
        carregando.fechar()
    janela.encerrar_carregamento()
    return root, janela


def iniciar_gui() -> None:
    root, _janela = criar_janela()
    root.mainloop()


def _aplicar_icone(root: tk.Tk) -> None:
    """Ícone da janela, da barra de tarefas e (via default) das janelas de diálogo.
    Falha ao carregar o ícone nunca impede a aplicação de abrir."""
    if sys.platform == "win32":
        with contextlib.suppress(AttributeError, OSError):
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APLICATIVO_WINDOWS)
    try:
        if sys.platform == "win32" and ICONE_ICO.is_file():
            root.iconbitmap(default=str(ICONE_ICO))
        elif ICONE_PNG.is_file():
            root._icone_spta = tk.PhotoImage(file=str(ICONE_PNG))  # referência evita o GC
            root.iconphoto(True, root._icone_spta)
    except tk.TclError:
        pass
