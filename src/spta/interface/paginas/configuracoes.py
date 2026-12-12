"""=================================================================================================
 *  SPTA | paginas/configuracoes — regras de nomenclatura + configurações existentes no código
 *  Nomenclatura → criar, alterar, excluir e ativar regras (spta.nomenclatura); a padrão é fixa
 *  Demais       → somente leitura; os valores vêm das constantes do projeto.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from spta import arquivos, formatacao, nomenclatura, persistencia, relatorio
from spta.bancos import BANCO_PADRAO, BANCOS
from spta.interface import tema
from spta.interface.componentes import editor_regra
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.paginas._consulta import grade
from spta.interface.tema import px

BYTES_POR_MB = 1024 * 1024


def configuracoes_atuais() -> list[tuple[str, list[tuple[str, str]]]]:
    """(grupo, [(nome, valor)]) lidos das constantes do projeto."""
    return [
        ("Organização dos arquivos", [
            ("Arquivos lidos", f"somente {arquivos.EXTENSAO_ENTRADA.upper()} "
                               "(os demais são ignorados)"),
            ("Estrutura de destino",
             "definida pela regra de nomenclatura ativa (quadro acima); a padrão é "
             f"MM.AAAA\\DD.MM\\<conta sem DV>{arquivos.EXTENSAO_SAIDA}"),
            ("Extensão dos arquivos gerados", arquivos.EXTENSAO_SAIDA),
            ("Nomes repetidos", "recebem sufixo (1), (2)... (nunca sobrescreve)"),
            ("Conta sem movimento", "recebe sufixo .1, .2... (ex.: 551.1.txt)"),
            ("CNAB240 várias contas sem movimento", "um único arquivo cnab_DD_MM.txt"),
            ("Arquivo com várias contas", "uma cópia idêntica por conta; original removido "
                                          "após conferência por SHA-256"),
            ("Incluir subpastas", "desmarcado por padrão (opção na tela Arquivos bancários)"),
            ("Pastas ignoradas na varredura", "MM.AAAA já organizadas pelo SPTA"),
        ]),
        ("Leitura dos extratos", [
            ("Tamanho máximo de um extrato",
             f"{arquivos.TAMANHO_MAXIMO_EXTRATO // BYTES_POR_MB} MB"),
            ("Codificação de leitura", arquivos.ENCODING_BANCO),
            ("Ano com 2 dígitos", f"AA ≥ {formatacao.ANO_PIVO_DOIS_DIGITOS} → 19AA; "
                                  f"abaixo → 20AA"),
        ]),
        ("Bancos", [("Banco inicial", BANCO_PADRAO.nome)] + [
            (f"{banco.nome} ({banco.compe})",
             (f"layouts: {', '.join(banco.layouts)}" if banco.tem_formato
              else "formato do arquivo ainda não cadastrado")
             + (f" · nome de arquivo: {banco.re_nome_arquivo.pattern}"
                if banco.re_nome_arquivo else ""))
            for banco in BANCOS]),
        ("Dados locais (histórico, eventos e duplicidade)", [
            ("Banco de dados", f"{persistencia.caminho_banco()} (SQLite)"),
            ("Versão do esquema", str(persistencia.VERSAO_ESQUEMA)),
            ("Outra pasta", f"defina a variável de ambiente {persistencia.VARIAVEL_PASTA_DADOS}"),
            ("Duplicidade", "pelo conteúdo (SHA-256), nunca pelo nome; gera aviso e não "
                            "bloqueia o processamento"),
            ("Atualização", "migrações automáticas com cópia de segurança; dados nunca "
                            "apagados"),
        ]),
        ("Log de processamento", [
            ("Nome do arquivo", f"{relatorio.PREFIXO_LOG}AAAAMMDD_HHMMSS.csv"),
            ("Local", "na pasta processada"),
            ("Separador do CSV", relatorio.SEPARADOR_CSV),
            ("Colunas", ", ".join(relatorio.CABECALHO)),
        ]),
    ]


COLUNAS_REGRAS = [("nome", "Regra", 170), ("pasta", "Pasta", 190), ("arquivo", "Arquivo", 190),
                  ("consolidado", "Consolidado", 160), ("exemplo", "Exemplo", 260),
                  ("situacao", "Situação", 90)]
EM_USO = "● em uso"


class PainelNomenclatura(tk.Frame):
    """Lista de regras com as ações. Mudanças valem para as PRÓXIMAS análises."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.BRANCO)
        self.columnconfigure(0, weight=1)
        titulo_secao(self, "Regras de nomenclatura", "configuracoes").grid(
            row=0, column=0, columnspan=2, sticky="w")
        tk.Label(self, text="Definem a pasta e o nome dos arquivos gerados. A regra padrão é a "
                            "original do SPTA e não pode ser alterada. Uma nova regra só vale "
                            "depois de ativada, a partir da próxima análise; arquivos já "
                            "processados nunca são renomeados.",
                 bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"),
                 anchor="w", justify="left", wraplength=px(900)).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(px(4), px(10)))
        acoes = tk.Frame(self, bg=tema.BRANCO)
        acoes.grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, px(8)))
        self._botao_nova = Botao(acoes, "Nova regra", self.nova, icone="adicionar",
                                 fundo_externo=tema.BRANCO, altura=28)
        self._botao_editar = Botao(acoes, "Alterar", self.editar, icone="editar",
                                   fundo_externo=tema.BRANCO, altura=28)
        self._botao_excluir = Botao(acoes, "Excluir", self.excluir, icone="excluir",
                                    variante="perigo", fundo_externo=tema.BRANCO, altura=28)
        self._botao_ativar = Botao(acoes, "Usar esta regra", self.ativar, icone="ativar",
                                   variante="primario", fundo_externo=tema.BRANCO, altura=28)
        for indice, botao in enumerate((self._botao_nova, self._botao_editar,
                                        self._botao_excluir, self._botao_ativar)):
            botao.pack(side="left", padx=(0 if indice == 0 else px(8), 0))
        self._grade = grade(self, COLUNAS_REGRAS, altura=4, linha=3)
        self._grade.tag_configure("ativa", foreground=tema.AZUL_TEXTO)
        self._grade.bind("<<TreeviewSelect>>", lambda _e: self._atualizar_botoes())
        self._grade.bind("<Double-1>", lambda _e: self.editar())
        self._aviso = tk.Label(self, bg=tema.BRANCO, fg=tema.VERMELHO, font=tema.fonte("pequeno"),
                               anchor="w")
        self._aviso.grid(row=5, column=0, columnspan=2, sticky="w")
        self._regras: dict[str, nomenclatura.RegraNomenclatura] = {}
        self._ativa: int | None = None
        self.atualizar()

    @staticmethod
    def _chave(regra: nomenclatura.RegraNomenclatura) -> str:
        return "padrao" if regra.id is None else str(regra.id)

    def atualizar(self, selecionar: str | None = None) -> None:
        try:
            regras = nomenclatura.listar_regras()
            self._ativa = nomenclatura.id_regra_ativa()
        except Exception as erro:  # noqa: BLE001
            self._aviso.configure(text=f"Banco local indisponível: {erro}")
            regras = [nomenclatura.REGRA_PADRAO]
        else:
            self._aviso.configure(text="")
        selecionar = selecionar or next(iter(self._grade.selection()), None)
        self._grade.delete(*self._grade.get_children())
        self._regras = {}
        for regra in regras:
            chave = self._chave(regra)
            self._regras[chave] = regra
            ativa = regra.id == self._ativa
            self._grade.insert("", "end", iid=chave, tags=("ativa",) if ativa else (), values=(
                regra.nome, regra.pasta, regra.arquivo, regra.consolidado,
                nomenclatura.exemplo(regra), EM_USO if ativa else ""))
        if selecionar not in self._regras:
            selecionar = self._chave(next((r for r in regras if r.id == self._ativa),
                                          nomenclatura.REGRA_PADRAO))
        self._grade.selection_set(selecionar)
        self._atualizar_botoes()

    def selecionada(self) -> nomenclatura.RegraNomenclatura | None:
        chave = next(iter(self._grade.selection()), None)
        return self._regras.get(chave) if chave else None

    def _atualizar_botoes(self) -> None:
        regra = self.selecionada()
        personalizada = regra is not None and not regra.padrao
        self._botao_editar.habilitar(personalizada)
        self._botao_excluir.habilitar(personalizada and regra.id != self._ativa)
        self._botao_ativar.habilitar(regra is not None and regra.id != self._ativa)

    def nova(self) -> None:
        base = self.selecionada() or nomenclatura.REGRA_PADRAO
        modelo = nomenclatura.RegraNomenclatura("", base.pasta, base.arquivo, base.consolidado)
        salva = editor_regra.editar_regra(self, modelo)
        if salva is not None:
            self.atualizar(self._chave(salva))

    def editar(self) -> None:
        regra = self.selecionada()
        if regra is None or regra.padrao:
            return
        salva = editor_regra.editar_regra(self, regra)
        if salva is not None:
            self.atualizar(self._chave(salva))
            if salva.id == self._ativa:
                messagebox.showinfo("SPTA", "A regra alterada está em uso: vale a partir da "
                                            "próxima análise. Reanalise a lista atual antes "
                                            "de processar.")

    def excluir(self) -> None:
        regra = self.selecionada()
        if regra is None or regra.padrao:
            return
        if not messagebox.askyesno("SPTA", f"Excluir a regra {regra.nome!r}?\n\n"
                                           f"O histórico continua mostrando o nome da regra "
                                           f"usada em cada execução."):
            return
        try:
            nomenclatura.excluir_regra(regra.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível excluir:\n\n{erro}")
        self.atualizar()

    def ativar(self) -> None:
        regra = self.selecionada()
        if regra is None or regra.id == self._ativa:
            return
        if not messagebox.askyesno(
                "SPTA", f"Usar a regra {regra.nome!r}?\n\nOs próximos arquivos serão gerados "
                        f"assim:\n{nomenclatura.exemplo(regra)}\n\nVale a partir da próxima "
                        f"análise. Arquivos já processados não são renomeados."):
            return
        try:
            nomenclatura.ativar_regra(regra.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível ativar a regra:\n\n{erro}")
        self.atualizar(self._chave(regra))


class PaginaConfiguracoes(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        conteudo = area.conteudo
        cabecalho_pagina(conteudo, "Configurações",
                         "Regras de nomenclatura e parâmetros em uso pelo SPTA. Os "
                         "parâmetros abaixo das regras são definidos no código (consulta).").pack(
            fill="x", padx=px(MARGEM_PAGINA), pady=(px(24), px(16)))
        cartao = Cartao(conteudo)
        cartao.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
        self.nomenclatura = PainelNomenclatura(cartao.conteudo)
        self.nomenclatura.pack(fill="x")
        for grupo, itens in configuracoes_atuais():
            cartao = Cartao(conteudo)
            cartao.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
            corpo = cartao.conteudo
            corpo.columnconfigure(1, weight=1)
            titulo_secao(corpo, grupo, "configuracoes").grid(row=0, column=0, columnspan=2,
                                                             sticky="w", pady=(0, px(8)))
            for linha, (nome, valor) in enumerate(itens, start=1):
                tk.Label(corpo, text=nome, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                         font=tema.fonte("texto"), anchor="w").grid(
                    row=linha, column=0, sticky="w", pady=px(5), padx=(0, px(24)))
                tk.Label(corpo, text=valor, bg=tema.BRANCO, fg=tema.TEXTO,
                         font=tema.fonte("texto"), anchor="w", justify="left",
                         wraplength=px(700)).grid(row=linha, column=1, sticky="w")
