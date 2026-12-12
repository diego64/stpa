"""=================================================================================================
 *  SPTA | paginas/renomear_pdf — renomeia arquivos .pdf no padrão de medição
 *  Fluxo      → 1. Carregar (botões, arrastar PDFs/pastas, últimos usados, importar planilha)
 *               → 2. Preencher (na tabela ou no painel, com lote, sugestões e autocompletar)
 *               → 3. Renomear (confirmação com Atual → Novo, progresso, cancelar, resumo)
 *  Lista      → tabela virtualizada (componentes/tabela + tabela_pdf): edição na célula,
 *               campos obrigatórios destacados, Status com ícone + texto, ordenação, busca,
 *               filtro por status (chips e cartões), seleção múltipla, menu de contexto
 *  Painel     → Dados: arquivo (pasta, tamanho, Abrir PDF), Anterior/Próximo ("3 de 25"),
 *               campos com mensagem abaixo, sugestões do nome e do conteúdo, prévia colorida
 *               | Visualizar: 1ª página do PDF (opcional, pypdfium2). Largura ajustável (divisória)
 *  Segurança  → regras e disco em spta.renomeacao (conferência final, nunca sobrescreve,
 *               histórico antes de mexer). Desfazer: o mesmo do Histórico (tudo ou nada)
 *  Persistência → últimas pastas, colunas, largura do painel, filtro, ordenação, subpastas,
 *               "não mostrar a confirmação" e o preenchimento automático com sugestões
 *  Atalhos    → ao_atalho (gui despacha): Ctrl+O, Ctrl+Shift+O, Ctrl+Enter, F5, Esc, Alt+↑/↓,
 *               Ctrl+D, Ctrl+Z; Delete e F2 na própria tabela
 *  Regras de negócio → spta.renomeacao; regras da tela → interface.pdf_modelo (testáveis)
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from spta import desfazer, historico, planilha, preferencias, renomeacao
from spta.interface import arrastar_soltar, atalhos, icones, pdf_modelo, sistema, tema
from spta.interface import visualizacao_pdf as visualizacao
from spta.interface.componentes import confirmacao
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.autocompletar import Autocompletar
from spta.interface.componentes.aviso_flutuante import mostrar_aviso
from spta.interface.componentes.barra_progresso import BarraProgresso
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.campo_pesquisa import CampoPesquisa
from spta.interface.componentes.cartao import Cartao
from spta.interface.componentes.chip import Chip
from spta.interface.componentes.colar import colar_limpo
from spta.interface.componentes.dica import associar_dica
from spta.interface.componentes.foco import focavel
from spta.interface.componentes.indicador import FaixaIndicadores
from spta.interface.componentes.janela_confirmar_pdf import LOTE_PEQUENO
from spta.interface.componentes.janela_confirmar_pdf import confirmar as confirmar_lote
from spta.interface.componentes.janela_resumo import JanelaResumo
from spta.interface.componentes.partes_nome import PadraoNome, PreviaNome
from spta.interface.componentes.tabela import TabelaArquivos
from spta.interface.componentes.zona_entrada import ZonaEntrada
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.progresso import Acompanhamento, texto_progresso
from spta.interface.resumo_pdf import ResumoPdf
from spta.interface.tabela_modelo import ConfigColunas
from spta.interface.tabela_pdf import COLUNAS_PDF, DefinicaoPdf, LinhaPdf
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px
from spta.renomeacao import CAMPOS, DadosPdf, ItemPdf

TITULO = "SPTA"
SUBTITULO = "Preencha empresa, contrato, medição e NF de cada PDF e renomeie no padrão."
AJUDA = ("Os PDFs são renomeados na mesma pasta, sem alterar o conteúdo e sem sobrescrever "
         "nenhum arquivo. Antes de renomear, cada PDF é conferido de novo; tudo fica no "
         "Histórico e pode ser desfeito (Ctrl+Z ou pelo Histórico).\n\nPreencha na tabela "
         "(duplo clique, F2 ou comece a digitar) ou no painel à direita. Empresa: só letras e "
         "espaços, sempre em MAIÚSCULAS. Contrato, medição e NF: só números.")
PASSOS = "1. Carregar  →  2. Preencher  →  3. Renomear"
TITULO_ZONA = "Arraste PDFs ou pastas aqui ou clique para selecionar"
SUBTITULO_ZONA = "Nada é alterado até você clicar em Renomear. O conteúdo dos PDFs nunca muda."
SEM_SELECAO = "Selecione um PDF na lista para preencher os campos."
DICA_RENOMEAR_DESABILITADO = "Preencha todos os campos de ao menos um PDF."
OBRIGATORIO = "*"
DICAS_CAMPO = {"empresa": "Só letras e espaços; fica em MAIÚSCULAS. Alt+↓ mostra as já usadas.",
               "contrato": "Só números. Alt+↓ mostra os contratos já usados com a empresa.",
               "medicao": "Só números.", "nota_fiscal": "Só números."}
ROTULOS_LOTE = {"empresa": "empresa", "contrato": "contrato"}

# preferências (prefixo "ui." no banco local)
P_ULTIMAS = "renomear_pdf.ultimas_pastas"
P_COLUNAS = "renomear_pdf.colunas"
P_PAINEL = "renomear_pdf.largura_painel"
P_FILTRO = "renomear_pdf.filtro"
P_ORDEM = "renomear_pdf.ordem"
P_SUBPASTAS = "renomear_pdf.subpastas"
P_SEM_CONFIRMAR = "renomear_pdf.sem_confirmar_lote_pequeno"
P_AUTO = "renomear_pdf.preencher_sugestoes"
P_PADROES = "renomear_pdf.padroes_sugestao"
LARGURA_PAINEL, LARGURA_MINIMA_PAINEL, LARGURA_MINIMA_LISTA = 360, 300, 460
LARGURA_PREVIA_PDF = 600


class PaginaRenomearPdf(tk.Frame):
    def __init__(self, master: tk.Misc, executor: ExecutorEmSegundoPlano) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._executor = executor
        self._itens: list[ItemPdf] = []
        self._atual: ItemPdf | None = None
        filtro = preferencias.obter(P_FILTRO, pdf_modelo.TODOS)
        self._filtro = filtro if filtro in pdf_modelo.FILTROS else pdf_modelo.TODOS
        self._pesquisa = tk.StringVar(self)
        self._subpastas = tk.BooleanVar(self, value=bool(preferencias.obter(P_SUBPASTAS, False)))
        self._auto_sugestao = tk.BooleanVar(self, value=bool(preferencias.obter(P_AUTO, False)))
        self._variaveis = {campo: tk.StringVar(self) for campo in CAMPOS}
        self._entradas: dict[str, ttk.Entry] = {}
        self._mensagens: dict[str, tk.Label] = {}
        self._sugestoes_campo: dict[str, tk.Frame] = {}
        self._carregando_formulario = False
        self._padroes = pdf_modelo.compilar_padroes(preferencias.obter(P_PADROES, None))
        self._texto_pdf: dict[str, dict[str, list[str]]] = {}
        self._memoria = pdf_modelo.Memoria()
        self._acompanhamento: Acompanhamento | None = None
        self._inicio = 0.0
        self._renomeando = False
        self._aba = "dados"
        self._visualizador = visualizacao.Trabalhador(self.after)
        self._imagem: tk.PhotoImage | None = None
        self._ultima_desfazivel: historico.Execucao | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        self._criar_cabecalho()
        self._criar_barra()
        self._criar_padrao()
        self._criar_indicadores()
        self._criar_corpo()
        self._criar_rodape()
        for campo, variavel in self._variaveis.items():
            variavel.trace_add("write", lambda *_a, c=campo: self._ao_editar_formulario(c))
        self._pesquisa.trace_add("write", lambda *_a: self._atualizar_lista())
        self._registrar_arrastar_soltar()
        self.bind("<Destroy>", self._ao_destruir, add="+")
        self._carregar_memoria()
        self._atualizar_desfazer()
        self._atualizar_tudo()

    # ===================================================================== montagem
    def _criar_cabecalho(self) -> None:
        cabecalho = cabecalho_pagina(self, "Renomear PDF", SUBTITULO, ajuda=AJUDA)
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(tema.ESPACO_LG), px(tema.ESPACO_SM)))
        self._botao_desfazer = Botao(cabecalho.acoes, "Desfazer última renomeação",
                                     self.desfazer_ultima, icone="desfazer")
        self._botao_desfazer.pack(side="right")
        associar_dica(self._botao_desfazer, lambda: self._dica_desfazer())

    def _criar_barra(self) -> None:
        barra = tk.Frame(self, bg=tema.FUNDO)
        barra.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                   pady=(0, px(tema.ESPACO_SM)))
        espaco = px(tema.ESPACO_ENTRE_CONTROLES)
        self._botao_pdfs = Botao(barra, "Selecionar PDF(s)...", self.escolher_pdfs,
                                 icone="arquivo")
        self._botao_pdfs.pack(side="left")
        associar_dica(self._botao_pdfs, atalhos.com_atalho("Selecionar PDF(s)", "pdf_selecionar"))
        self._botao_pasta = Botao(barra, "Selecionar pasta", self.escolher_pasta, icone="pasta")
        self._botao_pasta.pack(side="left", padx=(espaco, 0))
        associar_dica(self._botao_pasta, atalhos.com_atalho("Selecionar pasta com PDFs",
                                                            "pdf_pasta"))
        self._botao_importar = Botao(barra, "Importar dados...", self.importar_dados,
                                     icone="importar")
        self._botao_importar.pack(side="left", padx=(espaco, 0))
        associar_dica(self._botao_importar,
                      "Preenche os campos a partir de uma planilha CSV ou Excel (.xlsx) com as "
                      "colunas Arquivo, Empresa, Contrato, Medição e NF.")
        self._botao_limpar = Botao(barra, "Limpar lista", self.limpar, icone="fechar",
                                   variante="texto")
        self._botao_limpar.pack(side="left", padx=(espaco, 0))
        from spta.interface.componentes.caixa_selecao import CaixaSelecao
        CaixaSelecao(barra, "Incluir subpastas", self._subpastas, fundo=tema.FUNDO,
                     comando=lambda: preferencias.definir(P_SUBPASTAS, self._subpastas.get())
                     ).pack(side="left", padx=(px(tema.ESPACO_LG), 0))
        self._botao_renomear = Botao(barra, "Renomear", self.renomear, icone="renomear",
                                     variante="primario")
        self._botao_renomear.pack(side="right")
        associar_dica(self._botao_renomear, self._dica_renomear)

    def _criar_padrao(self) -> None:
        PadraoNome(self).grid(row=2, column=0, sticky="w", padx=px(MARGEM_PAGINA),
                              pady=(0, px(tema.ESPACO_MD)))

    def _criar_indicadores(self) -> None:
        faixa = FaixaIndicadores(self)
        faixa.grid(row=3, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                   pady=(0, px(tema.ESPACO_MD)))
        self._indicadores = {
            pdf_modelo.TODOS: faixa.adicionar("PDFs carregados", "documentos", "azul"),
            pdf_modelo.PRONTOS: faixa.adicionar("Prontos", "relogio", "verde"),
            pdf_modelo.INCOMPLETOS: faixa.adicionar("Campos a preencher", "editar", "laranja"),
            pdf_modelo.BLOQUEADOS: faixa.adicionar("Bloqueados / erros", "bloqueado",
                                                   "vermelho"),
            pdf_modelo.RENOMEADOS: faixa.adicionar("Renomeados", "sucesso", "verde"),
        }
        for chave, indicador in self._indicadores.items():
            indicador.tornar_clicavel(lambda c=chave: self.escolher_filtro(c))

    def _criar_corpo(self) -> None:
        self._divisoria = tk.PanedWindow(self, orient="horizontal", bg=tema.FUNDO, bd=0,
                                         sashwidth=px(tema.ESPACO_MD), sashrelief="flat",
                                         showhandle=False, opaqueresize=True)
        self._divisoria.grid(row=4, column=0, sticky="nsew", padx=px(MARGEM_PAGINA),
                             pady=(0, px(tema.ESPACO_SM)))
        self._divisoria.bind("<ButtonRelease-1>", lambda _e: self._salvar_largura_painel(),
                             add="+")
        cartao_lista = Cartao(self._divisoria, expandir_altura=True)
        self._criar_lista(cartao_lista.conteudo)
        cartao_painel = Cartao(self._divisoria, expandir_altura=True)
        self._criar_painel(cartao_painel.conteudo)
        largura = preferencias.obter(P_PAINEL, LARGURA_PAINEL)
        largura = largura if isinstance(largura, int) else LARGURA_PAINEL
        self._divisoria.add(cartao_lista, minsize=px(LARGURA_MINIMA_LISTA), stretch="always")
        self._divisoria.add(cartao_painel, minsize=px(LARGURA_MINIMA_PAINEL), stretch="never",
                            width=px(max(LARGURA_MINIMA_PAINEL, largura)))
        self._cartao_painel = cartao_painel

    def _criar_lista(self, lista: tk.Frame) -> None:
        lista.columnconfigure(0, weight=1)
        lista.rowconfigure(3, weight=1)
        topo = tk.Frame(lista, bg=tema.BRANCO)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        self._titulo_lista = tk.Frame(topo, bg=tema.BRANCO)
        self._titulo_lista.pack(side="left")
        self._campo_pesquisa = CampoPesquisa(
            topo, self._pesquisa, "Buscar arquivo, empresa, NF... (Ctrl+F)", largura=290)
        associar_dica(self._campo_pesquisa, "Busca no nome do arquivo, empresa, contrato, "
                                            "medição e NF (sem diferenciar acentos)")
        self._campo_pesquisa.pack(side="right")

        filtros = tk.Frame(lista, bg=tema.BRANCO)
        filtros.grid(row=1, column=0, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        tk.Label(filtros, text="Mostrar:", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno")).pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._chips: dict[str, Chip] = {}
        for chave in pdf_modelo.FILTROS:
            chip = Chip(filtros, pdf_modelo.ROTULOS_FILTRO[chave],
                        lambda _ativo, c=chave: self.escolher_filtro(c),
                        ativo=chave == self._filtro, dica=pdf_modelo.DICAS_FILTRO[chave],
                        fundo_externo=tema.BRANCO)
            chip.pack(side="left", padx=(0, px(tema.ESPACO_XS)))
            self._chips[chave] = chip

        acoes = tk.Frame(lista, bg=tema.BRANCO)
        acoes.grid(row=2, column=0, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        self._botao_aplicar = Botao(acoes, "Aplicar...", self._abrir_menu_aplicar,
                                    icone="copiar", fundo_externo=tema.BRANCO, altura=28)
        self._botao_aplicar.pack(side="left")
        associar_dica(self._botao_aplicar, "Copiar empresa e/ou contrato do PDF atual para "
                                           "todos, para os marcados ou só para os vazios.")
        self._botao_baixo = Botao(acoes, "Preencher para baixo", self.preencher_para_baixo,
                                  icone="editar", variante="texto", fundo_externo=tema.BRANCO,
                                  altura=28)
        self._botao_baixo.pack(side="left", padx=(px(tema.ESPACO_ENTRE_CONTROLES), 0))
        associar_dica(self._botao_baixo, atalhos.com_atalho(
            "Copia o valor da célula de cima (coluna atual) para as linhas marcadas",
            "pdf_preencher"))
        self._botao_remover = Botao(acoes, "Remover da lista", self.remover_selecionados,
                                    icone="excluir", variante="texto",
                                    fundo_externo=tema.BRANCO, altura=28)
        self._botao_remover.pack(side="left", padx=(px(tema.ESPACO_ENTRE_CONTROLES), 0))
        associar_dica(self._botao_remover, "Tira os PDFs marcados (ou o atual) só da lista: "
                                           "nada é apagado do disco (Delete).")
        self._texto_selecao = tk.Label(acoes, text="", bg=tema.BRANCO,
                                       fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"))
        self._texto_selecao.pack(side="right")

        area = tk.Frame(lista, bg=tema.BRANCO)
        area.grid(row=3, column=0, sticky="nsew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self._area_lista = area
        self._tabela = TabelaArquivos(
            area, self._ao_mudar_selecao, lambda _linha: self._focar_formulario(),
            ao_mudar_atual=self._ao_mudar_atual, ao_menu_contexto=self._menu_linha,
            config_colunas=ConfigColunas.de_dict(preferencias.obter(P_COLUNAS, None),
                                                 COLUNAS_PDF),
            ao_mudar_colunas=lambda c: preferencias.definir(P_COLUNAS, c.como_dict()),
            ao_mudar_ordem=lambda _ordem: self._salvar_ordem(),
            definicao=DefinicaoPdf(), ao_editar_celula=self._ao_editar_celula,
            ao_avisar=lambda texto: mostrar_aviso(self, texto, "aviso"))
        self._tabela.grid(row=0, column=0, sticky="nsew")
        ordem = preferencias.obter(P_ORDEM, None)
        if isinstance(ordem, list) and len(ordem) == 2 and isinstance(ordem[0], str):
            self._tabela.ordem = (ordem[0], bool(ordem[1]))
        self._tabela.ligar("<Delete>", self.remover_selecionados)
        self._tabela.ligar("<Control-a>", self._marcar_visiveis)
        self._zona = ZonaEntrada(
            area, self.escolher_pasta, self.escolher_pdfs, None, self.usar_pasta_recente,
            arrastar_disponivel=arrastar_soltar.alvo_de(self) is not None, titulo=TITULO_ZONA,
            subtitulo=SUBTITULO_ZONA, icone="arquivo", passos=PASSOS,
            botoes=[("Selecionar PDF(s)...", self.escolher_pdfs, "arquivo"),
                    ("Selecionar pasta", self.escolher_pasta, "pasta")])
        self._zona.definir_recentes(preferencias.ultimas_pastas(P_ULTIMAS))

    def _criar_painel(self, painel: tk.Frame) -> None:
        painel.columnconfigure(0, weight=1)
        painel.rowconfigure(2, weight=1)
        abas = tk.Frame(painel, bg=tema.BRANCO)
        abas.grid(row=0, column=0, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        titulo_secao(abas, "Dados do PDF", "editar").pack(side="left")
        self._botoes_aba = {
            "visualizar": Botao(abas, "Visualizar", lambda: self.mostrar_aba("visualizar"),
                                icone="visualizar", variante="texto", fundo_externo=tema.BRANCO,
                                altura=26),
            "dados": Botao(abas, "Dados", lambda: self.mostrar_aba("dados"), icone="editar",
                           variante="texto", fundo_externo=tema.BRANCO, altura=26),
        }
        for botao in self._botoes_aba.values():
            botao.pack(side="right", padx=(px(tema.ESPACO_XS), 0))

        self._criar_identificacao(painel)
        self._quadro_dados = AreaRolavel(painel, fundo=tema.BRANCO)  # cabe em 125/150%
        self._quadro_visualizar = tk.Frame(painel, bg=tema.BRANCO)
        for quadro in (self._quadro_dados, self._quadro_visualizar):
            quadro.grid(row=2, column=0, sticky="nsew")
        self._criar_formulario(self._quadro_dados.conteudo)
        self._criar_visualizacao(self._quadro_visualizar)
        self.mostrar_aba("dados")

    def _criar_identificacao(self, painel: tk.Frame) -> None:
        bloco = tk.Frame(painel, bg=tema.BRANCO)
        bloco.grid(row=1, column=0, sticky="ew", pady=(0, px(tema.ESPACO_SM)))
        bloco.columnconfigure(0, weight=1)
        self._nome_arquivo = tk.Label(bloco, text=SEM_SELECAO, bg=tema.BRANCO, fg=tema.TEXTO,
                                      font=tema.fonte("texto_negrito"), anchor="w",
                                      justify="left")
        self._nome_arquivo.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._info_arquivo = tk.Label(bloco, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                      font=tema.fonte("pequeno"), anchor="w", justify="left")
        self._info_arquivo.grid(row=1, column=0, columnspan=2, sticky="ew")
        for rotulo in (self._nome_arquivo, self._info_arquivo):
            rotulo.bind("<Configure>", lambda e, r=rotulo: r.configure(
                wraplength=max(px(120), e.width)))
        botoes = tk.Frame(bloco, bg=tema.BRANCO)
        botoes.grid(row=2, column=0, sticky="w", pady=(px(tema.ESPACO_XS), 0))
        self._botao_abrir_pdf = Botao(botoes, "Abrir PDF", self.abrir_pdf, icone="abrir",
                                      fundo_externo=tema.BRANCO, altura=26)
        self._botao_abrir_pdf.pack(side="left")
        associar_dica(self._botao_abrir_pdf, "Abre no aplicativo padrão do Windows.")
        self._botao_abrir_pasta = Botao(botoes, "", self.abrir_pasta, icone="pasta",
                                        fundo_externo=tema.BRANCO, altura=26)
        self._botao_abrir_pasta.pack(side="left", padx=(px(tema.ESPACO_XS), 0))
        associar_dica(self._botao_abrir_pasta, "Abrir a pasta do arquivo no Explorer")
        navegacao = tk.Frame(bloco, bg=tema.BRANCO)
        navegacao.grid(row=2, column=1, sticky="e", pady=(px(tema.ESPACO_XS), 0))
        self._botao_anterior = Botao(navegacao, "", lambda: self.navegar(-1), icone="anterior",
                                     fundo_externo=tema.BRANCO, altura=26)
        self._botao_anterior.pack(side="left")
        associar_dica(self._botao_anterior, atalhos.com_atalho("PDF anterior", "pdf_anterior"))
        self._posicao = tk.Label(navegacao, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                 font=tema.fonte("pequeno"), padx=px(tema.ESPACO_XS))
        self._posicao.pack(side="left")
        self._botao_proximo = Botao(navegacao, "", lambda: self.navegar(1), icone="proximo",
                                    fundo_externo=tema.BRANCO, altura=26)
        self._botao_proximo.pack(side="left")
        associar_dica(self._botao_proximo, atalhos.com_atalho("Próximo PDF", "pdf_proximo"))
        bloco.columnconfigure(1, weight=0)

    def _criar_formulario(self, form: tk.Frame) -> None:
        form.columnconfigure(1, weight=1)
        form.configure(padx=px(2))  # o anel de foco das entradas não encosta na rolagem
        linha = 0
        for campo in CAMPOS:
            rotulo = tk.Label(form, text=f"{renomeacao.ROTULOS_CAMPOS[campo]} {OBRIGATORIO}",
                              bg=tema.BRANCO, fg=tema.TEXTO, font=tema.fonte("texto_negrito"),
                              anchor="w")
            rotulo.grid(row=linha, column=0, sticky="w",
                        pady=(px(tema.ESPACO_SM if linha else 0), 0),
                        padx=(0, px(tema.ESPACO_SM)))
            validar = (self.register(lambda texto, c=campo:
                                     renomeacao.texto_permitido(c, texto)), "%P")
            entrada = ttk.Entry(form, textvariable=self._variaveis[campo], style="SPTA.TEntry",
                                font=tema.fonte("texto"), validate="key",
                                validatecommand=validar)
            entrada.grid(row=linha, column=1, sticky="ew",
                         pady=(px(tema.ESPACO_SM if linha else 0), 0))
            rotulo.bind("<Button-1>", lambda _e, w=entrada: w.focus_set())  # rótulo → campo
            if campo == "empresa":
                Autocompletar(entrada, self._memoria.empresas)
            elif campo == "contrato":
                Autocompletar(entrada, lambda texto: self._memoria.contratos_de(
                    self._variaveis["empresa"].get(), texto))
            entrada.bind("<Return>", lambda _e, c=campo: self._enter_no_campo(c), add="+")
            entrada.bind("<Control-d>", lambda _e, c=campo: self._ctrl_d_no_campo(c))
            entrada.bind("<Control-D>", lambda _e, c=campo: self._ctrl_d_no_campo(c))
            colar_limpo(entrada, lambda texto, c=campo: renomeacao.limpar_texto(c, texto),
                        lambda texto: self._avisar_campo(texto))
            associar_dica(entrada, DICAS_CAMPO[campo])
            self._entradas[campo] = entrada
            mensagem = tk.Frame(form, bg=tema.BRANCO)
            mensagem.grid(row=linha + 1, column=0, columnspan=2, sticky="ew", pady=(px(2), 0))
            mensagem.grid_remove()
            self._mensagens[campo] = tk.Label(mensagem, text="", bg=tema.BRANCO,
                                              fg=tema.VERMELHO, font=tema.fonte("pequeno"),
                                              anchor="w", justify="left")
            self._mensagens[campo].pack(side="left")
            self._sugestoes_campo[campo] = mensagem
            linha += 2
        tk.Label(form, text=f"{OBRIGATORIO} campo obrigatório", bg=tema.BRANCO,
                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"), anchor="w").grid(
            row=linha, column=0, columnspan=2, sticky="ew", pady=(px(tema.ESPACO_XS), 0))
        self._linha_conteudo = tk.Frame(form, bg=tema.BRANCO)
        self._linha_conteudo.grid(row=linha + 1, column=0, columnspan=2, sticky="ew")
        self._previa = PreviaNome(form)
        self._previa.grid(row=linha + 2, column=0, columnspan=2, sticky="ew",
                          pady=(px(tema.ESPACO_SM), 0))

    def _criar_visualizacao(self, quadro: tk.Frame) -> None:
        quadro.columnconfigure(0, weight=1)
        quadro.rowconfigure(0, weight=1)
        self._tela_pdf = tk.Canvas(quadro, bg=tema.CINZA_CLARO, highlightthickness=0, bd=0)
        self._tela_pdf.grid(row=0, column=0, sticky="nsew")
        self._tela_pdf.bind("<Configure>", lambda _e: self._desenhar_visualizacao())
        self._estado_pdf = tk.Label(quadro, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                    font=tema.fonte("pequeno"), anchor="w", justify="left")
        self._estado_pdf.grid(row=1, column=0, sticky="ew", pady=(px(tema.ESPACO_XS), 0))
        self._estado_pdf.bind("<Configure>", lambda e: self._estado_pdf.configure(
            wraplength=max(px(120), e.width)))
        self._visualizacao: visualizacao.Visualizacao | None = None

    def _criar_rodape(self) -> None:
        rodape = tk.Frame(self, bg=tema.BRANCO, highlightthickness=1,
                          highlightbackground=tema.BORDA)
        rodape.grid(row=5, column=0, sticky="ew")
        interno = tk.Frame(rodape, bg=tema.BRANCO)
        interno.pack(fill="x", padx=px(MARGEM_PAGINA), pady=px(tema.ESPACO_ENTRE_CONTROLES))
        self._icone_rodape = tk.Label(interno, text=icones.glifo("info"), bg=tema.BRANCO,
                                      fg=tema.TEXTO_SECUNDARIO, font=icones.fonte_icone(10))
        self._icone_rodape.pack(side="left", padx=(0, px(tema.ESPACO_SM)))
        self._texto_rodape = tk.Label(interno, text="", bg=tema.BRANCO, fg=tema.TEXTO,
                                      font=tema.fonte("pequeno"), anchor="w")
        self._texto_rodape.pack(side="left", fill="x", expand=True)
        self._botao_renomear_rodape = Botao(interno, "Renomear", self.renomear,
                                            icone="renomear", variante="primario",
                                            fundo_externo=tema.BRANCO)
        self._botao_renomear_rodape.pack(side="right")
        associar_dica(self._botao_renomear_rodape, self._dica_renomear)
        self._faixa_progresso = tk.Frame(interno, bg=tema.BRANCO)
        self._barra_progresso = BarraProgresso(self._faixa_progresso, largura=200,
                                               fundo=tema.BRANCO)
        self._barra_progresso.pack(side="left")
        self._texto_progresso = tk.Label(self._faixa_progresso, text="", bg=tema.BRANCO,
                                         fg=tema.TEXTO, font=tema.fonte("pequeno"))
        self._texto_progresso.pack(side="left", padx=(px(tema.ESPACO_SM), px(tema.ESPACO_SM)))
        self._botao_cancelar = Botao(self._faixa_progresso, "Cancelar", self.pedir_cancelamento,
                                     icone="fechar", variante="perigo",
                                     fundo_externo=tema.BRANCO, altura=28)
        self._botao_cancelar.pack(side="left")
        associar_dica(self._botao_cancelar, "Termina o PDF atual e para (Esc). Os que faltarem "
                                            "continuam na lista, prontos.")

    # ===================================================================== entrada
    def escolher_pdfs(self) -> None:
        if self._ocupado():
            return
        arquivos = filedialog.askopenfilenames(
            title="Selecione o(s) PDF(s) para renomear",
            filetypes=[("Arquivos PDF", "*.pdf *.PDF")])
        if arquivos:
            self.adicionar(list(arquivos))

    def escolher_pasta(self) -> None:
        if self._ocupado():
            return
        recentes = preferencias.ultimas_pastas(P_ULTIMAS)
        pasta = filedialog.askdirectory(title="Selecione a pasta com os PDFs",
                                        initialdir=recentes[0] if recentes else None)
        if pasta:
            self.adicionar([pasta])

    def usar_pasta_recente(self, pasta: str) -> None:
        if not Path(pasta).is_dir():
            mostrar_aviso(self, f"A pasta não foi encontrada:\n{pasta}", "aviso")
            return
        self.adicionar([pasta])

    def soltar_itens(self, caminhos: list[str]) -> None:
        self.adicionar(caminhos)

    def adicionar(self, caminhos: list[str]) -> None:
        """Arquivos e pastas: PDFs entram na lista (sem repetir); o resto é avisado."""
        if self._ocupado():
            mostrar_aviso(self, "Aguarde a operação em andamento terminar para adicionar PDFs.",
                          "aviso")
            return
        ja = [i.origem for i in self._itens]
        subpastas = self._subpastas.get()
        pastas = [c for c in caminhos if Path(c).is_dir()] or [str(Path(c).parent)
                                                               for c in caminhos[:1]]
        self._zona.definir_recentes(preferencias.registrar_pastas(pastas, P_ULTIMAS))

        def tarefa():
            entrada = pdf_modelo.expandir_entrada(caminhos, ja, subpastas)
            return entrada, renomeacao.carregar(entrada.pdfs) if entrada.pdfs else []

        self._ocupar(True, "Lendo os PDFs…")
        self._executor.executar(tarefa, self._concluir_carga, self._falhar)

    def _concluir_carga(self, resultado) -> None:
        entrada, novos = resultado
        self._ocupar(False)
        if aviso := pdf_modelo.descrever_entrada(entrada):
            mostrar_aviso(self, aviso, "aviso", titulo="Itens ignorados")
        if not novos:
            if not entrada.ignorados and not entrada.repetidos:
                mostrar_aviso(self, "Nenhum PDF encontrado na seleção.", "aviso")
            self._atualizar_tudo()
            return
        preencher = self._auto_sugestao.get()
        for item in novos:
            if preencher and (sugestoes := pdf_modelo.sugerir_do_nome(item.origem.name,
                                                                       self._padroes)):
                item.dados = DadosPdf(**sugestoes)
        self._itens.extend(novos)
        renomeacao.planejar(self._itens)
        self._atualizar_tudo()
        primeiro = next((i for i in novos if i.situacao == renomeacao.PENDENTE), novos[0])
        self._tabela.definir_atual(primeiro)
        self._ao_mudar_atual(self._tabela.atual)
        mostrar_aviso(self, f"{len(novos)} PDF(s) adicionado(s) à lista.", "sucesso")

    def limpar(self) -> None:
        if self._ocupado() or not self._itens:
            return
        preenchidos = pdf_modelo.tem_dados(self._itens)
        if preenchidos and not messagebox.askyesno(
                TITULO, f"{preenchidos} PDF(s) têm campos preenchidos que ainda não foram "
                        f"usados.\n\nLimpar a lista mesmo assim? Os arquivos não são "
                        f"alterados.", icon="warning", default="no"):
            return
        self._itens = []
        self._tabela.limpar_selecao()
        self._atualizar_tudo()

    def remover_selecionados(self) -> None:
        if self._ocupado():
            return
        alvos = self._alvos()
        if not alvos:
            return
        ids = set(map(id, alvos))
        self._itens = [i for i in self._itens if id(i) not in ids]
        renomeacao.planejar(self._itens)  # um conflito de nome pode ter sumido
        self._tabela.limpar_selecao()
        self._atualizar_tudo()
        mostrar_aviso(self, f"{len(alvos)} PDF(s) removido(s) da lista (nada foi apagado do "
                            f"disco).", "info")

    def _registrar_arrastar_soltar(self) -> None:
        for widget in (self._area_lista, self._tabela):
            arrastar_soltar.registrar_zona(widget, self.soltar_itens, self._destacar_arraste)

    def _destacar_arraste(self, ativo: bool) -> None:
        self._zona.destacar(ativo)
        self._mostrar_zona(ativo or not self._itens)

    def _mostrar_zona(self, mostrar: bool) -> None:
        if mostrar:
            self._zona.grid(row=0, column=0, sticky="nsew")
            tk.Misc.tkraise(self._zona)  # Canvas.tkraise é o raise de itens, não do widget
        else:
            self._zona.grid_remove()

    # ===================================================================== planilha
    def importar_dados(self) -> None:
        if self._ocupado():
            return
        if not self._itens:
            mostrar_aviso(self, "Carregue os PDFs antes de importar os dados da planilha.",
                          "aviso")
            return
        caminho = filedialog.askopenfilename(
            title="Importar dados de planilha",
            filetypes=[("Planilhas", "*.csv *.xlsx *.txt"), ("CSV", "*.csv"),
                       ("Excel", "*.xlsx")])
        if not caminho:
            return
        self._ocupar(True, "Lendo a planilha…")
        self._executor.executar(lambda: planilha.ler(caminho),
                                lambda linhas: self._concluir_importacao(caminho, linhas),
                                self._falhar)

    def _concluir_importacao(self, caminho: str, linhas: list[list[str]]) -> None:
        self._ocupar(False)
        plano = pdf_modelo.planejar_importacao(self._itens, linhas)
        if plano.erro:
            messagebox.showerror(TITULO, f"Não foi possível usar a planilha "
                                         f"{Path(caminho).name}:\n\n{plano.erro}.")
            return
        if not plano.preenchidos:
            messagebox.showwarning(TITULO, "Nenhuma linha da planilha corresponde aos PDFs da "
                                           "lista (a correspondência é pelo nome do arquivo)."
                                   + self._lista_curta("Não encontrados", plano.nao_encontrados))
            return
        if plano.sobrescritos and not messagebox.askyesno(
                TITULO, f"A planilha vai preencher {len(plano.preenchidos)} PDF(s) e trocar "
                        f"{plano.sobrescritos} valor(es) já digitado(s).\n\nContinuar?",
                icon="warning", default="no"):
            return
        quantidade = pdf_modelo.aplicar_importacao(plano)
        renomeacao.planejar(self._itens)
        self._atualizar_tudo()
        self._carregar_formulario()
        texto = (f"{quantidade} PDF(s) preenchido(s) pela planilha.\n"
                 f"{len(plano.nao_encontrados)} linha(s) sem PDF correspondente na lista.\n"
                 f"{plano.sem_linha} PDF(s) da lista sem linha na planilha."
                 + self._lista_curta("Não encontrados", plano.nao_encontrados)
                 + self._lista_curta("Valores ajustados", plano.ajustes))
        messagebox.showinfo(TITULO, texto)

    @staticmethod
    def _lista_curta(titulo: str, nomes: list[str], limite: int = 8) -> str:
        if not nomes:
            return ""
        linhas = "\n".join(f"• {n}" for n in nomes[:limite])
        resto = f"\n• ... e mais {len(nomes) - limite}" if len(nomes) > limite else ""
        return f"\n\n{titulo}:\n{linhas}{resto}"

    # ===================================================================== lote
    def _alvos(self) -> list[ItemPdf]:
        """Os marcados (checkbox); sem marcação, o PDF atual."""
        marcados = [self._itens[i] for i in sorted(self._tabela.selecionados)
                    if i < len(self._itens)]
        if marcados:
            return marcados
        return [self._atual] if self._atual is not None else []

    def _abrir_menu_aplicar(self) -> None:
        menu = tk.Menu(self, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                       activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                       font=tema.fonte("texto"))
        atual = self._atual.dados.normalizados() if self._atual else DadosPdf()
        marcados = len(self._tabela.selecionados)
        for campo in ("empresa", "contrato"):
            valor = getattr(atual, campo)
            estado = "normal" if valor else "disabled"
            nome = ROTULOS_LOTE[campo]
            menu.add_command(label=f"Aplicar {nome} \"{valor or '—'}\" a todos",
                             state=estado, command=lambda c=campo: self.aplicar_em_lote(
                                 {c: getattr(atual, c)}, todos=True))
            menu.add_command(label=f"Aplicar {nome} aos marcados ({marcados})",
                             state=estado if marcados else "disabled",
                             command=lambda c=campo: self.aplicar_em_lote(
                                 {c: getattr(atual, c)}, todos=False))
            menu.add_separator()
        ambos = {c: getattr(atual, c) for c in ("empresa", "contrato") if getattr(atual, c)}
        menu.add_command(label="Aplicar empresa e contrato aos que estão vazios",
                         state="normal" if ambos else "disabled",
                         command=lambda: self.aplicar_em_lote(ambos, todos=True, so_vazios=True))
        menu.add_command(label=atalhos.com_atalho("Preencher para baixo", "pdf_preencher"),
                         command=self.preencher_para_baixo)
        menu.add_separator()
        menu.add_command(label="Usar as sugestões do nome nos PDFs marcados (só vazios)",
                         command=self.aplicar_sugestoes_em_lote)
        menu.add_checkbutton(label="Preencher com as sugestões do nome ao carregar",
                             variable=self._auto_sugestao,
                             command=lambda: preferencias.definir(P_AUTO,
                                                                  self._auto_sugestao.get()))
        botao = self._botao_aplicar
        menu.tk_popup(botao.winfo_rootx(), botao.winfo_rooty() + botao.winfo_height())

    def aplicar_em_lote(self, valores: dict[str, str], todos: bool,
                        so_vazios: bool = False) -> None:
        if self._ocupado() or not valores:
            return
        alvos = self._itens if todos else self._alvos()
        plano = pdf_modelo.planejar_aplicacao(alvos, valores, so_vazios)
        if not plano.afetados:
            mostrar_aviso(self, "Nenhum PDF seria alterado (os valores já são esses).", "info")
            return
        descricao = ", ".join(f"{renomeacao.ROTULOS_CAMPOS[c].lower()} \"{v}\""
                              for c, v in valores.items())
        if plano.sobrescritos and not messagebox.askyesno(
                TITULO, f"Aplicar {descricao} em {len(plano.afetados)} PDF(s)?\n\n"
                        f"{plano.sobrescritos} valor(es) já preenchido(s) será(ão) "
                        f"substituído(s).", icon="warning", default="no"):
            return
        quantidade = pdf_modelo.aplicar(alvos, valores, so_vazios)
        self._depois_de_alterar()
        mostrar_aviso(self, f"{descricao.capitalize()} aplicado(s) em {quantidade} PDF(s).",
                      "sucesso")

    def preencher_para_baixo(self, campo: str | None = None) -> None:
        if self._ocupado():
            return
        campo = campo or self._tabela.coluna_atual or "empresa"
        ordem = [linha.item for linha in self._tabela.linhas_visiveis]
        marcados = self._alvos()
        plano = pdf_modelo.preencher_para_baixo(ordem, marcados, campo)
        nome = renomeacao.ROTULOS_CAMPOS[campo]
        if plano is None or not plano.afetados:
            mostrar_aviso(self, f"Nada a copiar em {nome}: marque as linhas (a de cima tem o "
                                f"valor) ou fique numa linha abaixo de uma preenchida.", "info")
            return
        if plano.sobrescritos and not messagebox.askyesno(
                TITULO, f"Copiar {nome} para {len(plano.afetados)} PDF(s)?\n\n"
                        f"{plano.sobrescritos} valor(es) já preenchido(s) será(ão) "
                        f"substituído(s).", icon="warning", default="no"):
            return
        valor = plano.valor
        pdf_modelo.aplicar(plano.afetados, {campo: valor})
        self._depois_de_alterar()
        mostrar_aviso(self, f"{nome}: \"{valor}\" copiado para {len(plano.afetados)} PDF(s).",
                      "sucesso")

    def aplicar_sugestoes_em_lote(self) -> None:
        alterados = 0
        for item in self._alvos() if self._tabela.selecionados else self._itens:
            if item.situacao == renomeacao.RENOMEADO:
                continue
            sugestoes = pdf_modelo.sugerir_do_nome(item.origem.name, self._padroes)
            vazios = {c: v for c, v in sugestoes.items() if not getattr(item.dados, c).strip()}
            if vazios:
                item.dados = DadosPdf(**{**vars(item.dados), **vazios})
                alterados += 1
        self._depois_de_alterar()
        mostrar_aviso(self, f"Sugestões do nome usadas em {alterados} PDF(s)." if alterados
                      else "Nenhuma sugestão nova encontrada nos nomes dos arquivos.",
                      "sucesso" if alterados else "info")

    def _depois_de_alterar(self) -> None:
        renomeacao.planejar(self._itens)
        self._atualizar_lista()
        self._atualizar_indicadores()
        self._carregar_formulario()

    # ===================================================================== tabela
    def _linhas(self) -> list[LinhaPdf]:
        posicoes = {id(item): n for n, item in enumerate(self._itens)}
        visiveis = pdf_modelo.filtrar(self._itens, self._filtro, self._pesquisa.get())
        return [LinhaPdf(posicoes[id(item)], item) for item in visiveis]

    def _atualizar_lista(self) -> None:
        if self._filtro == pdf_modelo.TODOS and not self._pesquisa.get().strip():
            vazio, detalhe = "Nenhum PDF na lista.", ""
        else:
            vazio = "Nenhum PDF corresponde ao filtro ou à busca."
            detalhe = "Escolha \"Todos\" ou limpe a busca para ver a lista inteira."
        self._tabela.exibir(self._linhas(), vazio, detalhe)
        self._mostrar_zona(not self._itens)

    def _salvar_ordem(self) -> None:
        ordem = self._tabela.ordem
        preferencias.definir(P_ORDEM, list(ordem) if ordem else None)

    def _ao_mudar_selecao(self) -> None:
        quantidade = len(self._tabela.selecionados)
        self._texto_selecao.configure(text=f"{quantidade} marcado(s)" if quantidade else "")

    def _marcar_visiveis(self) -> None:
        self._tabela.marcar({linha.indice for linha in self._tabela.linhas_visiveis})

    def _ao_mudar_atual(self, linha: LinhaPdf | None) -> None:
        item = linha.item if linha is not None else None
        mudou = item is not self._atual
        self._atual = item
        self._carregar_formulario()
        if mudou:
            self._pedir_visualizacao()

    def _ao_editar_celula(self, linha: LinhaPdf, campo: str, valor: str) -> None:
        item = linha.item
        if item.situacao == renomeacao.RENOMEADO:
            return
        item.dados = DadosPdf(**{**vars(item.dados), campo: valor})
        renomeacao.planejar(self._itens)
        self._atualizar_lista()
        self._atualizar_indicadores()
        if item is self._atual:
            self._carregar_formulario()

    def _menu_linha(self, linha: LinhaPdf, x: int, y: int) -> None:
        item = linha.item
        menu = tk.Menu(self, tearoff=False, bg=tema.BRANCO, fg=tema.TEXTO,
                       activebackground=tema.AZUL, activeforeground=tema.SOBRE_DESTAQUE,
                       font=tema.fonte("texto"))
        menu.add_command(label="Abrir PDF", command=self.abrir_pdf)
        menu.add_command(label="Abrir pasta do arquivo", command=self.abrir_pasta)
        menu.add_command(label="Copiar caminho",
                         command=lambda: self._copiar(str(self._caminho_atual(item))))
        menu.add_command(label="Copiar novo nome",
                         state="normal" if item.destino else "disabled",
                         command=lambda: self._copiar(item.destino.name if item.destino else ""))
        menu.add_separator()
        menu.add_command(label="Aplicar valores aos marcados...",
                         command=self._abrir_menu_aplicar)
        menu.add_command(label=atalhos.com_atalho("Preencher para baixo", "pdf_preencher"),
                         command=self.preencher_para_baixo)
        menu.add_separator()
        menu.add_command(label="Remover da lista (Delete)", command=self.remover_selecionados)
        menu.tk_popup(x, y)

    def escolher_filtro(self, filtro: str) -> None:
        self._filtro = filtro
        preferencias.definir(P_FILTRO, filtro)
        for chave, chip in self._chips.items():
            chip.definir_ativo(chave == filtro)
        self._atualizar_lista()
        self._atualizar_indicadores()

    def focar_pesquisa(self) -> None:
        self._campo_pesquisa.focar()

    # ===================================================================== formulário
    def _carregar_formulario(self) -> None:
        item = self._atual
        self._carregando_formulario = True
        try:
            for campo, variavel in self._variaveis.items():
                variavel.set(getattr(item.dados, campo) if item else "")
        finally:
            self._carregando_formulario = False
        editavel = item is not None and item.situacao != renomeacao.RENOMEADO
        for entrada in self._entradas.values():
            entrada.state(["!disabled"] if editavel else ["disabled"])
        ordem = [linha.item for linha in self._tabela.linhas_visiveis]
        self._posicao.configure(text=pdf_modelo.texto_posicao(ordem, item) if ordem else "")
        posicao = pdf_modelo.posicao(ordem, item)
        self._botao_anterior.habilitar(bool(posicao))
        self._botao_proximo.habilitar(posicao is not None and posicao < len(ordem) - 1)
        self._botao_abrir_pdf.habilitar(item is not None)
        self._botao_abrir_pasta.habilitar(item is not None)
        if item is None:
            self._nome_arquivo.configure(text=SEM_SELECAO, fg=tema.TEXTO_SECUNDARIO)
            self._info_arquivo.configure(text="")
        else:
            caminho = self._caminho_atual(item)
            self._nome_arquivo.configure(text=caminho.name, fg=tema.TEXTO)
            self._info_arquivo.configure(text=f"{caminho.parent}  ·  {self._tamanho(caminho)}")
        self._atualizar_formulario()

    @staticmethod
    def _caminho_atual(item: ItemPdf) -> Path:
        if item.situacao == renomeacao.RENOMEADO and item.destino is not None:
            return item.destino
        return item.origem

    @staticmethod
    def _tamanho(caminho: Path) -> str:
        try:
            tamanho = caminho.stat().st_size
        except OSError:
            return "arquivo não encontrado"
        if tamanho < 1024 * 1024:
            return f"{max(1, round(tamanho / 1024))} KB"
        return f"{tamanho / (1024 * 1024):.1f} MB".replace(".", ",")

    def _ao_editar_formulario(self, campo: str) -> None:
        variavel = self._variaveis[campo]
        if campo == "empresa":
            valor = variavel.get()
            if valor != valor.upper():
                # o Tcl não chama o trace de novo dentro dele mesmo: segue com o valor novo
                variavel.set(valor.upper())
        if self._carregando_formulario:
            return
        item = self._atual
        if item is None or item.situacao == renomeacao.RENOMEADO:
            return
        item.dados = DadosPdf(**{c: v.get() for c, v in self._variaveis.items()})
        renomeacao.planejar(self._itens)
        self._tabela.exibir(self._linhas(), *self._textos_vazio())
        self._atualizar_indicadores()
        self._atualizar_formulario()

    def _textos_vazio(self) -> tuple[str, str]:
        return ("Nenhum PDF corresponde ao filtro ou à busca.",
                "Escolha \"Todos\" ou limpe a busca para ver a lista inteira.")

    def _atualizar_formulario(self) -> None:
        item = self._atual
        invalidos = pdf_modelo.campos_invalidos(item) if item else {}
        sugestoes = {}
        if item is not None and item.situacao != renomeacao.RENOMEADO:
            sugestoes = pdf_modelo.sugestoes_pendentes(
                item, pdf_modelo.sugerir_do_nome(item.origem.name, self._padroes))
        for campo in CAMPOS:
            rotulo = self._mensagens[campo]
            quadro = self._sugestoes_campo[campo]
            for filho in quadro.winfo_children():
                if filho is not rotulo:
                    filho.destroy()
            if motivo := invalidos.get(campo):
                rotulo.configure(text=f"✕ {motivo[0].upper()}{motivo[1:]}", fg=tema.VERMELHO)
                quadro.grid()
            elif campo in sugestoes:
                rotulo.configure(text=f"Do nome do arquivo: {sugestoes[campo]}",
                                 fg=tema.TEXTO_SECUNDARIO)
                self._link(quadro, "usar", lambda c=campo, v=sugestoes[campo]:
                           self._usar_sugestao(c, v))
                quadro.grid()
            else:
                rotulo.configure(text="")
                quadro.grid_remove()
        self._atualizar_sugestoes_conteudo()
        if item is None:
            self._previa.limpar()
        elif item.situacao == renomeacao.RENOMEADO and item.destino is not None:
            self._previa.mostrar_renomeado(item.destino.name, item.origem.name)
        else:
            self._previa.mostrar(item.dados, item.origem.parent, item.situacao, item.motivo)

    def _link(self, pai: tk.Misc, texto: str, comando) -> tk.Label:
        link = tk.Label(pai, text=texto, bg=tema.BRANCO, fg=tema.AZUL_TEXTO,
                        font=tema.fonte("link"), cursor="hand2")
        link.pack(side="left", padx=(px(tema.ESPACO_SM), 0))
        link.bind("<Button-1>", lambda _e: comando())
        focavel(link, comando)
        return link

    def _usar_sugestao(self, campo: str, valor: str) -> None:
        if self._atual is None or self._atual.situacao == renomeacao.RENOMEADO:
            return
        self._variaveis[campo].set(valor)

    def _avisar_campo(self, texto: str) -> None:
        mostrar_aviso(self, texto, "aviso")

    def _focar_formulario(self) -> None:
        self.mostrar_aba("dados")
        for campo in CAMPOS:
            if not self._variaveis[campo].get().strip():
                self._entradas[campo].focus_set()
                return
        self._entradas["empresa"].focus_set()

    def _enter_no_campo(self, campo: str) -> str:
        """Enter: próximo campo; no último (NF), vai para o próximo PDF incompleto."""
        indice = CAMPOS.index(campo)
        if indice < len(CAMPOS) - 1:
            self._entradas[CAMPOS[indice + 1]].focus_set()
            self._entradas[CAMPOS[indice + 1]].icursor("end")
            return "break"
        ordem = [linha.item for linha in self._tabela.linhas_visiveis]
        if proximo := pdf_modelo.proximo_incompleto(ordem, self._atual):
            self._tabela.definir_atual(proximo)
            self._focar_formulario()
        else:
            mostrar_aviso(self, "Não há mais PDFs incompletos na lista.", "sucesso")
        return "break"

    def _ctrl_d_no_campo(self, campo: str) -> str:
        self.preencher_para_baixo(campo)
        return "break"

    def navegar(self, passo: int) -> None:
        ordem = [linha.item for linha in self._tabela.linhas_visiveis]
        if not ordem:
            return
        posicao = pdf_modelo.posicao(ordem, self._atual)
        destino = 0 if posicao is None else max(0, min(len(ordem) - 1, posicao + passo))
        self._tabela.definir_atual(ordem[destino])
        if self._atual is not ordem[destino]:
            self._ao_mudar_atual(self._tabela.atual)

    # --- sugestões do conteúdo do PDF -------------------------------------- #
    def _atualizar_sugestoes_conteudo(self) -> None:
        quadro = self._linha_conteudo
        for filho in quadro.winfo_children():
            filho.destroy()
        item = self._atual
        if item is None:
            return
        achados = self._texto_pdf.get(pdf_modelo.chave_caminho(self._caminho_atual(item)))
        if not achados or not any(achados.values()):
            return
        tk.Label(quadro, text="Encontrado no conteúdo do PDF:", bg=tema.BRANCO,
                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"), anchor="w").pack(
            side="top", fill="x", pady=(px(tema.ESPACO_XS), 0))
        quadro = tk.Frame(quadro, bg=tema.BRANCO)
        quadro.pack(side="top", fill="x")
        editavel = item.situacao != renomeacao.RENOMEADO
        for campo, prefixo in (("nota_fiscal", "NF"), ("contrato", "Contrato")):
            for valor in achados.get(campo, [])[:2]:
                if editavel and getattr(item.dados, campo).strip() != valor:
                    link = self._link(quadro, f"{prefixo} {valor}",
                                      lambda c=campo, v=valor: self._usar_sugestao(c, v))
                    associar_dica(link, f"Usar {valor} em {renomeacao.ROTULOS_CAMPOS[campo]}")
        for cnpj in achados.get("cnpj", [])[:1]:
            linha_cnpj = tk.Frame(self._linha_conteudo, bg=tema.BRANCO)
            linha_cnpj.pack(side="top", fill="x")
            link = self._link(linha_cnpj, f"CNPJ {cnpj}", lambda v=cnpj: self._copiar(v))
            associar_dica(link, "Copiar o CNPJ")

    # ===================================================================== visualização
    def mostrar_aba(self, aba: str) -> None:
        self._aba = aba
        (self._quadro_dados if aba == "dados" else self._quadro_visualizar).tkraise()
        for chave, botao in self._botoes_aba.items():
            botao.definir_variante("secundario" if chave == aba else "texto")
        if aba == "visualizar":
            self._desenhar_visualizacao()

    def _pedir_visualizacao(self) -> None:
        item = self._atual
        self._visualizacao = None
        if item is None:
            self._estado_pdf.configure(text="")
            self._desenhar_visualizacao()
            return
        if not visualizacao.disponivel():
            self._estado_pdf.configure(text=visualizacao.MENSAGEM_SEM_BIBLIOTECA)
            self._desenhar_visualizacao()
            return
        self._estado_pdf.configure(text="Carregando a visualização…")
        self._desenhar_visualizacao()
        caminho = self._caminho_atual(item)
        self._visualizador.pedir(caminho, px(LARGURA_PREVIA_PDF),
                                 lambda v, c=caminho: self._receber_visualizacao(c, v))

    def _receber_visualizacao(self, caminho: Path, resultado: visualizacao.Visualizacao) -> None:
        if not self.winfo_exists():
            return
        if resultado.texto:
            self._texto_pdf[pdf_modelo.chave_caminho(caminho)] = pdf_modelo.sugestoes_do_texto(
                resultado.texto)
        if self._atual is None or self._caminho_atual(self._atual) != caminho:
            return
        self._visualizacao = resultado
        if resultado.erro:
            self._estado_pdf.configure(text=resultado.erro)
        else:
            self._estado_pdf.configure(text=f"Página 1 de {resultado.paginas}. Para ver tudo, "
                                            f"use \"Abrir PDF\".")
        self._atualizar_sugestoes_conteudo()
        self._desenhar_visualizacao()

    def _desenhar_visualizacao(self) -> None:
        tela = self._tela_pdf
        tela.delete("all")
        largura, altura = tela.winfo_width(), tela.winfo_height()
        resultado = self._visualizacao
        if resultado is None or resultado.erro or not resultado.ppm:
            if icones.disponivel():
                tela.create_text(largura / 2, altura / 2 - px(14),
                                 text=icones.glifo("arquivo"), fill=tema.TEXTO_SECUNDARIO,
                                 font=icones.fonte_icone(22))
            texto = "Selecione um PDF" if self._atual is None else (
                "Sem visualização" if resultado is not None else "Carregando…")
            tela.create_text(largura / 2, altura / 2 + px(18), text=texto,
                             fill=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"))
            return
        try:
            imagem = tk.PhotoImage(data=resultado.ppm, format="ppm")
        except tk.TclError:
            self._estado_pdf.configure(text="Não foi possível mostrar a imagem do PDF.")
            return
        fator = max(1, -(-resultado.largura // max(1, largura - px(16))),
                    -(-resultado.altura // max(1, altura - px(16))))
        if fator > 1:
            imagem = imagem.subsample(fator, fator)
        self._imagem = imagem
        tela.create_image(largura / 2, altura / 2, image=imagem, anchor="center")

    # ===================================================================== renomear
    def _prontos(self) -> list[ItemPdf]:
        return [i for i in self._itens if i.pronto]

    def _dica_renomear(self) -> str:
        if self._renomeando:
            return "Renomeação em andamento."
        prontos = len(self._prontos())
        if not prontos:
            return DICA_RENOMEAR_DESABILITADO
        return atalhos.com_atalho(f"Renomear {prontos} PDF(s) pronto(s)", "pdf_renomear")

    def renomear(self) -> None:
        prontos = self._prontos()
        if self._ocupado() or not prontos:
            if not prontos and not self._ocupado():
                mostrar_aviso(self, DICA_RENOMEAR_DESABILITADO, "aviso")
            return
        if self._tabela.editando:
            self._tabela.exibir(self._linhas(), *self._textos_vazio())  # confirma a célula
            prontos = self._prontos()
        avisos = self._avisos_lote(prontos)
        pequeno = len(prontos) <= LOTE_PEQUENO
        if not (pequeno and preferencias.obter(P_SEM_CONFIRMAR, False) and not avisos):
            confirmado, nao_mostrar = confirmar_lote(self, prontos, avisos, pequeno)
            if not confirmado:
                return
            if nao_mostrar:
                preferencias.definir(P_SEM_CONFIRMAR, True)
        self._acompanhamento = Acompanhamento()
        acompanhamento = self._acompanhamento
        itens = self._itens
        self._inicio = time.monotonic()
        self._renomeando = True
        self._ocupar(True)
        self._mostrar_progresso(True)
        self._executor.executar(
            lambda: renomeacao.renomear(itens, ao_progredir=acompanhamento.informar,
                                        cancelado=lambda: acompanhamento.cancelado),
            lambda resultado: self._concluir_renomeacao(resultado, prontos), self._falhar)
        self.after(150, self._atualizar_progresso)

    def _avisos_lote(self, prontos: list[ItemPdf]) -> list[str]:
        avisos = []
        if duplicados := sum(1 for i in prontos if i.duplicidade):
            avisos.append(f"{duplicados} PDF(s) com conteúdo idêntico a outro já renomeado ou "
                          f"a outro desta lista.")
        longos = sum(1 for i in prontos if i.destino and len(str(i.destino))
                     > renomeacao.LIMITE_CAMINHO_WINDOWS - 25)
        if longos:
            avisos.append(f"{longos} PDF(s) com caminho perto do limite de "
                          f"{renomeacao.LIMITE_CAMINHO_WINDOWS} caracteres do Windows.")
        contagem = pdf_modelo.contar(self._itens)
        if contagem[pdf_modelo.INCOMPLETOS] or contagem[pdf_modelo.BLOQUEADOS]:
            avisos.append(f"{contagem[pdf_modelo.INCOMPLETOS]} incompleto(s) e "
                          f"{contagem[pdf_modelo.BLOQUEADOS]} bloqueado(s) NÃO serão "
                          f"renomeados.")
        return avisos

    def pedir_cancelamento(self) -> None:
        if not self._renomeando or self._acompanhamento is None:
            return
        if messagebox.askyesno(TITULO, "Cancelar a renomeação?\n\nO PDF atual termina e os "
                                       "demais continuam na lista, prontos.", icon="warning",
                               default="no"):
            self._acompanhamento.cancelar()
            self._botao_cancelar.habilitar(False)
            self._texto_progresso.configure(text="Cancelando…")

    def _mostrar_progresso(self, mostrar: bool) -> None:
        if mostrar:
            self._botao_cancelar.habilitar(True)
            self._barra_progresso.definir(0)
            self._texto_progresso.configure(text="Preparando…")
            self._faixa_progresso.pack(side="right", padx=(0, px(tema.ESPACO_MD)))
        else:
            self._barra_progresso.parar()
            self._faixa_progresso.pack_forget()

    def _atualizar_progresso(self) -> None:
        if not self._renomeando or self._acompanhamento is None or not self.winfo_exists():
            return
        retrato = self._acompanhamento.ler()
        self._barra_progresso.definir(retrato.fracao)
        if not self._acompanhamento.cancelado:
            texto = texto_progresso(retrato) if retrato.total else "Preparando…"
            if retrato.arquivo:
                texto += f" · {retrato.arquivo}"
            self._texto_progresso.configure(text=texto[:90])
        self.after(150, self._atualizar_progresso)

    def _concluir_renomeacao(self, resultado: renomeacao.ResultadoRenomeacao,
                             prontos: list[ItemPdf]) -> None:
        self._renomeando = False
        self._mostrar_progresso(False)
        self._ocupar(False)
        renomeacao.planejar(self._itens)
        self._memoria.registrar_varios((i.dados.normalizados().empresa,
                                        i.dados.normalizados().contrato)
                                       for i in prontos if i.situacao == renomeacao.RENOMEADO)
        resumo = ResumoPdf(tuple(prontos), time.monotonic() - self._inicio,
                           resultado.execucao_id, resultado.cancelado,
                           tuple(resultado.falhas_de_registro))
        self._atualizar_desfazer()
        self._atualizar_tudo()
        mostrar_aviso(self, resumo.frase(), resumo.tipo, titulo=resumo.titulo)
        self._texto_rodape.configure(text=f"Última renomeação: {resumo.frase()}")
        acoes = [("Abrir pasta", lambda: sistema.abrir_local(resumo.pastas[0]), "pasta")] \
            if resumo.pastas else []
        if resumo.problemas:
            acoes.append(("Ver apenas erros", lambda: self.escolher_filtro(
                pdf_modelo.BLOQUEADOS), "filtro"))
        JanelaResumo(self, resumo, acoes)

    def _falhar(self, erro: BaseException) -> None:
        self._renomeando = False
        self._mostrar_progresso(False)
        self._ocupar(False)
        self._atualizar_tudo()
        mensagem = str(erro)
        if isinstance(erro, planilha.ErroPlanilha):
            messagebox.showerror(TITULO, f"Não foi possível ler a planilha:\n\n{mensagem}")
            return
        messagebox.showerror(TITULO, f"Ocorreu um erro:\n\n{mensagem}\n\nNenhum arquivo foi "
                                     f"alterado além dos já indicados como renomeados. "
                                     f"Consulte o Histórico e os Logs.")

    # ===================================================================== desfazer
    def _atualizar_desfazer(self) -> None:
        try:
            self._ultima_desfazivel = pdf_modelo.ultima_renomeacao_desfazivel()
        except Exception:  # noqa: BLE001 - sem histórico, o botão só fica desabilitado
            self._ultima_desfazivel = None
        self._botao_desfazer.habilitar(self._ultima_desfazivel is not None
                                       and not self._ocupado())

    def _dica_desfazer(self) -> str:
        execucao = self._ultima_desfazivel
        if execucao is None:
            return "Nenhuma renomeação de PDF para desfazer."
        quando = execucao.iniciada_em.strftime("%d/%m/%Y %H:%M") if getattr(
            execucao, "iniciada_em", None) else ""
        return atalhos.com_atalho(f"Devolve os nomes anteriores da renomeação de {quando} "
                                  f"({execucao.processados} PDF(s))", "pdf_desfazer")

    def desfazer_ultima(self) -> None:
        if self._ocupado():
            return
        self._atualizar_desfazer()
        execucao = self._ultima_desfazivel
        if execucao is None:
            mostrar_aviso(self, "Nenhuma renomeação de PDF para desfazer.", "info")
            return
        try:
            plano = desfazer.planejar(execucao.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror(TITULO, f"Não foi possível conferir a renomeação:\n\n{erro}")
            return
        if not plano.permitido:
            motivos = "\n".join(f"• {motivo}" for motivo in plano.bloqueios[:15])
            messagebox.showerror(TITULO, f"Não foi possível desfazer: estes arquivos foram "
                                         f"movidos, alterados ou o nome antigo já está em "
                                         f"uso:\n\n{motivos}\n\nNenhum arquivo foi alterado "
                                         f"(o desfazer é tudo ou nada).")
            return
        if not confirmacao.confirmar_desfazer(self, execucao.id, plano.linhas_confirmacao()):
            return
        self._ocupar(True, "Desfazendo…")
        self._executor.executar(lambda: desfazer.executar(execucao.id),
                                lambda resultado: self._concluir_desfazer(resultado, plano),
                                self._falhar_desfazer)

    def _concluir_desfazer(self, resultado: desfazer.ResultadoDesfazer,
                           plano: desfazer.PlanoDesfazer) -> None:
        self._ocupar(False)
        devolvidos = {pdf_modelo.chave_caminho(op.caminho_original) for op in plano.operacoes}
        for item in self._itens:  # os da lista voltam a ser editáveis, com o nome antigo
            if (item.situacao == renomeacao.RENOMEADO
                    and pdf_modelo.chave_caminho(item.origem) in devolvidos):
                item.situacao = renomeacao.PENDENTE
        renomeacao.planejar(self._itens)
        self._atualizar_desfazer()
        self._atualizar_tudo()
        if resultado.erros:
            detalhes = "\n".join(f"• {erro}" for erro in resultado.erros[:10])
            messagebox.showerror(TITULO, f"{resultado.desfeitos} PDF(s) voltaram ao nome "
                                         f"anterior, mas houve erro em {len(resultado.erros)}:"
                                         f"\n\n{detalhes}\n\nRegistrado no Histórico.")
        else:
            mostrar_aviso(self, f"Renomeação desfeita: {resultado.desfeitos} PDF(s) com o nome "
                                f"anterior.", "sucesso", titulo="Desfeito")

    def _falhar_desfazer(self, erro: BaseException) -> None:
        self._ocupar(False)
        self._atualizar_desfazer()
        messagebox.showerror(TITULO, f"Não foi possível desfazer: {erro}\n\nConsulte o "
                                     f"Histórico.")

    # ===================================================================== estado da tela
    def _ocupado(self) -> bool:
        return self._executor.ocupado

    def _ocupar(self, ocupado: bool, texto: str = "") -> None:
        self.winfo_toplevel().configure(cursor="watch" if ocupado and not self._renomeando
                                        else "")
        for botao in (self._botao_pdfs, self._botao_pasta, self._botao_importar,
                      self._botao_limpar, self._botao_aplicar, self._botao_baixo,
                      self._botao_remover):
            botao.habilitar(not ocupado)
        if texto:
            self._texto_rodape.configure(text=texto)
        self._atualizar_botoes_renomear()
        if not ocupado:
            self._atualizar_desfazer()
        else:
            self._botao_desfazer.habilitar(False)

    def _atualizar_botoes_renomear(self) -> None:
        prontos = len(self._prontos())
        texto = (f"Renomear {prontos} arquivo" + ("s" if prontos != 1 else "")) if prontos \
            else "Renomear"
        for botao in (self._botao_renomear, self._botao_renomear_rodape):
            botao.definir_texto(texto)
            botao.habilitar(prontos > 0 and not self._ocupado())

    def _atualizar_indicadores(self) -> None:
        contagem = pdf_modelo.contar(self._itens)
        legendas = {pdf_modelo.TODOS: "PDFs na lista. Clique para ver todos.",
                    pdf_modelo.PRONTOS: "Campos válidos e nome livre: serão renomeados. "
                                        "Clique para filtrar.",
                    pdf_modelo.INCOMPLETOS: "Falta preencher ou corrigir algum campo. "
                                            "Clique para filtrar.",
                    pdf_modelo.BLOQUEADOS: "Não serão renomeados: conflito de nome, caminho "
                                           "longo ou erro. Clique para filtrar.",
                    pdf_modelo.RENOMEADOS: "Renomeados nesta tela (estão no Histórico). "
                                           "Clique para filtrar."}
        paletas = {pdf_modelo.TODOS: "azul", pdf_modelo.PRONTOS: "verde",
                   pdf_modelo.INCOMPLETOS: "laranja", pdf_modelo.BLOQUEADOS: "vermelho",
                   pdf_modelo.RENOMEADOS: "verde"}
        for chave, indicador in self._indicadores.items():
            valor = contagem[chave]
            indicador.atualizar(str(valor), legendas[chave])
            destaque = valor > 0 and chave != pdf_modelo.TODOS
            indicador.definir_paleta(paletas[chave], colorir_valor=destaque,
                                     icone_colorido=destaque or chave == pdf_modelo.TODOS)
            indicador.marcar_ativo(chave == self._filtro)
        for chave, chip in self._chips.items():
            chip.definir_texto(f"{pdf_modelo.ROTULOS_FILTRO[chave]} ({contagem[chave]})")
        for filho in self._titulo_lista.winfo_children():
            filho.destroy()
        titulo_secao(self._titulo_lista, f"PDFs ({len(self._itens)})", "documentos").pack(
            side="left")
        self._atualizar_botoes_renomear()
        if not self._renomeando:
            self._atualizar_rodape(contagem)

    def _atualizar_rodape(self, contagem: dict[str, int]) -> None:
        if not self._itens:
            texto = "Carregue PDFs para começar: botões acima, arrastar ou últimos usados."
        else:
            texto = (f"{contagem[pdf_modelo.PRONTOS]} pronto(s) · "
                     f"{contagem[pdf_modelo.INCOMPLETOS]} incompleto(s) · "
                     f"{contagem[pdf_modelo.BLOQUEADOS]} bloqueado(s) · "
                     f"{contagem[pdf_modelo.RENOMEADOS]} renomeado(s). Nada foi alterado "
                     f"ainda." if not contagem[pdf_modelo.RENOMEADOS] else
                     f"{contagem[pdf_modelo.PRONTOS]} pronto(s) · "
                     f"{contagem[pdf_modelo.INCOMPLETOS]} incompleto(s) · "
                     f"{contagem[pdf_modelo.BLOQUEADOS]} bloqueado(s) · "
                     f"{contagem[pdf_modelo.RENOMEADOS]} renomeado(s).")
        if not self._texto_rodape.cget("text").startswith("Última renomeação"):
            self._texto_rodape.configure(text=texto)

    def _atualizar_tudo(self) -> None:
        self._atualizar_lista()
        self._atualizar_indicadores()
        self._ao_mudar_selecao()
        self._carregar_formulario()

    def _salvar_largura_painel(self) -> None:
        try:
            total = self._divisoria.winfo_width()
            x, _y = self._divisoria.sash_coord(0)
        except tk.TclError:
            return
        largura = round((total - x - px(tema.ESPACO_MD)) / (px(1000) / 1000))
        preferencias.definir(P_PAINEL, max(LARGURA_MINIMA_PAINEL, largura))

    def _carregar_memoria(self) -> None:
        with contextlib.suppress(Exception):  # sem histórico, sem sugestões
            self._memoria.registrar_varios(historico.empresas_e_contratos())

    # ===================================================================== ações diversas
    def abrir_pdf(self) -> None:
        if self._atual is None:
            return
        caminho = self._caminho_atual(self._atual)
        if not caminho.is_file():
            mostrar_aviso(self, f"Arquivo não encontrado:\n{caminho}", "erro")
            return
        try:
            import os
            os.startfile(caminho)  # noqa: S606 - abre no aplicativo padrão do Windows
        except OSError as erro:
            mostrar_aviso(self, f"Não foi possível abrir o PDF: {erro}", "erro")

    def abrir_pasta(self) -> None:
        if self._atual is not None:
            sistema.abrir_local(self._caminho_atual(self._atual))

    def _copiar(self, texto: str) -> None:
        if not texto:
            return
        self.clipboard_clear()
        self.clipboard_append(texto)
        mostrar_aviso(self, "Copiado para a área de transferência.", "sucesso")

    def ao_atalho(self, acao: str) -> bool:
        """Atalhos da janela quando esta página está aberta (gui.pela_pagina)."""
        foco = self._foco()
        em_texto = isinstance(foco, (tk.Entry, ttk.Entry))
        if acao == "pasta":
            self.escolher_pdfs()
        elif acao == "arquivos":
            self.escolher_pasta()
        elif acao == "processar":
            self.renomear()
        elif acao == "reanalisar":
            self.reavaliar()
        elif acao == "cancelar":
            if not self._renomeando:
                return False
            self.pedir_cancelamento()
        elif acao == "pdf_anterior":
            self.navegar(-1)
        elif acao == "pdf_proximo":
            self.navegar(1)
        elif acao == "pdf_preencher":
            if em_texto:
                return False
            self.preencher_para_baixo()
        elif acao == "pdf_desfazer":
            if em_texto:
                return False
            self.desfazer_ultima()
        else:
            return False
        return True

    def reavaliar(self) -> None:
        """F5: confere de novo o disco (arquivos movidos, nomes que passaram a existir)."""
        if self._ocupado():
            return
        renomeacao.planejar(self._itens)
        self._atualizar_tudo()
        mostrar_aviso(self, "Lista conferida de novo com o disco.", "info")

    def _foco(self) -> tk.Misc | None:
        try:
            return self.focus_get()
        except (KeyError, tk.TclError):
            return None

    def _ao_destruir(self, evento: tk.Event) -> None:
        if evento.widget is self:
            self._visualizador.encerrar()

    # --- troca de tema: a página é recriada e volta como estava ----------------- #
    def capturar_estado(self) -> dict:
        return {"itens": self._itens, "atual": self._atual, "pesquisa": self._pesquisa.get(),
                "selecionados": set(self._tabela.selecionados), "aba": self._aba,
                "texto_pdf": self._texto_pdf}

    def restaurar_estado(self, estado: dict) -> None:
        self._itens = estado["itens"]
        self._texto_pdf = estado.get("texto_pdf", {})
        self._pesquisa.set(estado.get("pesquisa", ""))
        self._atualizar_tudo()
        self._tabela.marcar(estado.get("selecionados", set()))
        if (atual := estado.get("atual")) is not None:
            self._tabela.definir_atual(atual)
            self._ao_mudar_atual(self._tabela.atual)
        self.mostrar_aba(estado.get("aba", "dados"))

