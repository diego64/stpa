"""=================================================================================================
 *  SPTA | paginas/agendamento — tarefas do SPTA no Agendador de Tarefas do Windows
 *  Situação  → organização dos extratos e resumo diário: estado, última e próxima execução
 *  Ações     → executar agora, pausar/retomar, atualizar
 *  Registrar → pasta EDI (ou de extratos), horários e resumo; usa registrar_tarefa.ps1
 *  Obs: consultas e ações rodam em segundo plano (PowerShell); a janela não congela.
 *       Rodar sem ninguém logado (-MesmoDeslogado) continua só pelo script.
 *  ============================================================================================ """
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path, PureWindowsPath
from tkinter import filedialog, messagebox, ttk

from spta import agendamento
from spta.interface import tema
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.tarefas import ExecutorEmSegundoPlano
from spta.interface.tema import px

_RE_ALVO = re.compile(r'--cli "([^"]+)" --banco (\w+)')
FORMATO_DATA = "%d/%m/%Y %H:%M"


def descrever_argumentos(argumentos: list[str]) -> list[str]:
    """Argumentos da tarefa em texto curto: a pasta de cada ação e o banco entre parênteses."""
    linhas = []
    for texto in argumentos:
        if achado := _RE_ALVO.search(texto):
            linhas.append(f"{achado.group(1)}  ({achado.group(2)})")
        else:
            linhas.append(texto)
    return linhas


def pasta_registrada(argumentos: list[str]) -> str:
    """Pasta para o formulário: a EDI quando as ações apontam para EDI/COMPE/EXTRATO."""
    # Argumentos vêm do Agendador do Windows: separador '\' em qualquer SO (testes no Linux)
    pastas = [PureWindowsPath(a.group(1)) for t in argumentos if (a := _RE_ALVO.search(t))]
    if not pastas:
        return ""
    if all(p.name.upper() == "EXTRATO" and p.parent.name in agendamento.CODIGOS_BANCO_EDI
           for p in pastas):
        return str(pastas[0].parent.parent)
    return str(pastas[0])


def _quando(valor) -> str:
    return valor.strftime(FORMATO_DATA) if valor else "—"


class QuadroTarefa(tk.Frame):
    """Situação de uma tarefa com os botões Executar agora e Pausar/Retomar."""

    def __init__(self, master: tk.Misc, titulo: str, explicacao: str, pagina: PaginaAgendamento,
                 nome_tarefa: str) -> None:
        super().__init__(master, bg=tema.BRANCO)
        self._pagina, self._nome = pagina, nome_tarefa
        self._info: agendamento.InfoTarefa | None = None
        self.columnconfigure(1, weight=1)
        titulo_secao(self, titulo, "agendamento").grid(row=0, column=0, columnspan=2,
                                                       sticky="w")
        tk.Label(self, text=explicacao, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                 font=tema.fonte("pequeno"), anchor="w", justify="left",
                 wraplength=px(900)).grid(row=1, column=0, columnspan=2, sticky="w",
                                          pady=(px(4), px(8)))
        self._valores: dict[str, tk.Label] = {}
        for linha, (chave, rotulo) in enumerate((("estado", "Situação"),
                                                 ("ultima", "Última execução"),
                                                 ("proxima", "Próxima execução"),
                                                 ("acoes", "Executa")), start=2):
            tk.Label(self, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                     font=tema.fonte("texto"), anchor="nw").grid(
                row=linha, column=0, sticky="nw", pady=px(4), padx=(0, px(24)))
            valor = tk.Label(self, text="—", bg=tema.BRANCO, fg=tema.TEXTO,
                             font=tema.fonte("mono" if chave == "acoes" else "texto"),
                             anchor="w", justify="left", wraplength=px(760))
            valor.grid(row=linha, column=1, sticky="w", pady=px(4))
            self._valores[chave] = valor
        botoes = tk.Frame(self, bg=tema.BRANCO)
        botoes.grid(row=6, column=0, columnspan=2, sticky="w", pady=(px(8), 0))
        self._botao_executar = Botao(botoes, "Executar agora", self._executar, icone="iniciar",
                                     fundo_externo=tema.BRANCO, altura=28)
        self._botao_pausar = Botao(botoes, "Pausar", self._pausar_ou_retomar, icone="pausar",
                                   fundo_externo=tema.BRANCO, altura=28)
        self._botao_executar.pack(side="left")
        self._botao_pausar.pack(side="left", padx=(px(8), 0))
        self.mostrar(None)

    def mostrar(self, info: agendamento.InfoTarefa | None) -> None:
        self._info = info
        existe = bool(info and info.existe)
        if info is None:
            self._valores["estado"].configure(text="consultando…", fg=tema.TEXTO_SECUNDARIO)
        else:
            cor = (tema.VERMELHO if info.falhou else tema.LARANJA if info.pausada
                   else tema.VERDE if existe else tema.TEXTO_SECUNDARIO)
            self._valores["estado"].configure(text=info.rotulo_estado, fg=cor)
        self._valores["ultima"].configure(
            text=(f"{_quando(info.ultima_execucao)} · {info.rotulo_resultado}"
                  if existe else "—"),
            fg=tema.VERMELHO if info and info.falhou else tema.TEXTO)
        self._valores["proxima"].configure(text=_quando(info.proxima_execucao) if existe else "—")
        self._valores["acoes"].configure(
            text="\n".join(descrever_argumentos(info.argumentos)) if existe else "—")
        self._botao_executar.habilitar(existe)
        self._botao_pausar.habilitar(existe)
        pausada = bool(info and info.pausada)
        self._botao_pausar.definir_texto("Retomar" if pausada else "Pausar",
                                         "iniciar" if pausada else "pausar")

    def _executar(self) -> None:
        self._pagina.acao(lambda: agendamento.executar_agora(self._nome),
                          f"Tarefa '{self._nome}' iniciada.")

    def _pausar_ou_retomar(self) -> None:
        if self._info and self._info.pausada:
            self._pagina.acao(lambda: agendamento.retomar(self._nome),
                              f"Tarefa '{self._nome}' retomada.")
        else:
            self._pagina.acao(lambda: agendamento.pausar(self._nome),
                              f"Tarefa '{self._nome}' pausada: não roda até ser retomada.")


class PaginaAgendamento(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._executor = ExecutorEmSegundoPlano(self)
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        conteudo = area.conteudo
        cabecalho = cabecalho_pagina(
            conteudo, "Agendamento",
            "Tarefas do SPTA no Agendador de Tarefas do Windows: organização automática dos "
            "extratos e resumo diário por e-mail/Teams.")
        cabecalho.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(px(24), px(16)))
        self._botao_atualizar = Botao(cabecalho.acoes, "Atualizar", self.atualizar,
                                      icone="reanalisar")
        self._botao_atualizar.pack(side="right")

        self._mensagem = tk.Label(conteudo, text="", bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                                  font=tema.fonte("texto"), anchor="w", justify="left",
                                  wraplength=px(900))
        self._mensagem.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(10)))

        self._quadros: dict[str, QuadroTarefa] = {}
        for nome, titulo, explicacao in (
                (agendamento.TAREFA_PRINCIPAL, "Organização dos extratos",
                 "Roda o SPTA sem janela, no intervalo configurado, e move só o que estiver "
                 "PRONTO. Cada pasta é processada com o seu banco."),
                (agendamento.TAREFA_RESUMO, "Resumo diário",
                 "Uma vez por dia: processamentos, erros e extratos faltando, enviados pelos "
                 "canais de notificacao.json (veja a Ajuda/README).")):
            cartao = Cartao(conteudo)
            cartao.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
            quadro = QuadroTarefa(cartao.conteudo, titulo, explicacao, self, nome)
            quadro.pack(fill="x")
            self._quadros[nome] = quadro

        cartao = Cartao(conteudo)
        cartao.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
        self._montar_formulario(cartao.conteudo)

    # ===================================================================== formulário
    def _montar_formulario(self, pai: tk.Frame) -> None:
        pai.columnconfigure(0, weight=1)
        titulo_secao(pai, "Registrar ou alterar", "editar").grid(row=0, column=0, sticky="w")
        tk.Label(pai, text="Informe a pasta EDI (com 001\\EXTRATO, 341\\EXTRATO... dentro) ou "
                           "uma pasta de extratos. Registrar de novo substitui a tarefa atual.",
                 bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno"),
                 anchor="w", justify="left", wraplength=px(900)).grid(
            row=1, column=0, sticky="w", pady=(px(4), px(8)))

        self._pasta = tk.StringVar()
        self._pasta.trace_add("write", lambda *_: self._descrever_pasta())
        linha_pasta = tk.Frame(pai, bg=tema.BRANCO)
        linha_pasta.grid(row=2, column=0, sticky="ew")
        linha_pasta.columnconfigure(0, weight=1)
        ttk.Entry(linha_pasta, textvariable=self._pasta, style="SPTA.TEntry",
                  font=tema.fonte("texto")).grid(row=0, column=0, sticky="ew")
        Botao(linha_pasta, "Selecionar…", self._escolher_pasta, icone="pasta",
              fundo_externo=tema.BRANCO, altura=28).grid(row=0, column=1, padx=(px(8), 0))
        self._tipo_pasta = tk.Label(pai, text="", bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                                    font=tema.fonte("pequeno"), anchor="w")
        self._tipo_pasta.grid(row=3, column=0, sticky="w", pady=(px(2), px(8)))

        horarios = tk.Frame(pai, bg=tema.BRANCO)
        horarios.grid(row=4, column=0, sticky="w")
        self._campos = {"inicio": tk.StringVar(value="07:30"),
                        "intervalo": tk.StringVar(value="30"),
                        "fim": tk.StringVar(), "resumo": tk.StringVar(value="18:00")}
        for coluna, (chave, rotulo) in enumerate((("inicio", "Início (HH:MM)"),
                                                  ("intervalo", "Intervalo (min)"),
                                                  ("fim", "Fim (opcional)"),
                                                  ("resumo", "Resumo às (opcional)"))):
            tk.Label(horarios, text=rotulo, bg=tema.BRANCO, fg=tema.TEXTO,
                     font=tema.fonte("texto_negrito"), anchor="w").grid(
                row=0, column=coluna, sticky="w", padx=(0 if coluna == 0 else px(16), 0))
            ttk.Entry(horarios, textvariable=self._campos[chave], style="SPTA.TEntry",
                      font=tema.fonte("texto"), width=10).grid(
                row=1, column=coluna, sticky="w", padx=(0 if coluna == 0 else px(16), 0),
                pady=(px(2), 0))

        botoes = tk.Frame(pai, bg=tema.BRANCO)
        botoes.grid(row=5, column=0, sticky="w", pady=(px(14), 0))
        self._botao_registrar = Botao(botoes, "Registrar", self._registrar, icone="ativar",
                                      variante="primario", fundo_externo=tema.BRANCO, altura=28)
        self._botao_remover = Botao(botoes, "Remover tarefas", self._remover, icone="excluir",
                                    variante="perigo", fundo_externo=tema.BRANCO, altura=28)
        self._botao_registrar.pack(side="left")
        self._botao_remover.pack(side="left", padx=(px(8), 0))

    def _escolher_pasta(self) -> None:
        if pasta := filedialog.askdirectory(parent=self, title="Pasta EDI ou pasta dos extratos"):
            self._pasta.set(str(Path(pasta)))

    def _descrever_pasta(self) -> None:
        texto = self._pasta.get().strip().strip('"')
        if not texto:
            descricao = ""
        elif not Path(texto).is_dir():
            descricao = "pasta não encontrada"
        elif agendamento.eh_pasta_edi(Path(texto)):
            codigos = [c for c in agendamento.CODIGOS_BANCO_EDI
                       if (Path(texto) / c / "EXTRATO").is_dir()]
            descricao = f"pasta EDI: processa {', '.join(c + '/EXTRATO' for c in codigos)}"
        else:
            descricao = "pasta de extratos (banco BB)"
        self._tipo_pasta.configure(text=descricao)

    def _parametros(self) -> agendamento.Parametros | None:
        try:
            intervalo = int(self._campos["intervalo"].get().strip())
        except ValueError:
            messagebox.showerror("SPTA", "O intervalo deve ser um número de minutos.",
                                 parent=self)
            return None
        return agendamento.Parametros(self._pasta.get(), self._campos["inicio"].get(),
                                      intervalo, self._campos["fim"].get(),
                                      self._campos["resumo"].get())

    def _registrar(self) -> None:
        parametros = self._parametros()
        if parametros is None:
            return
        if erros := agendamento.validar(parametros):
            messagebox.showerror("SPTA", "\n".join(erros), parent=self)
            return
        self.acao(lambda: agendamento.registrar(parametros), "Tarefa registrada.")

    def _remover(self) -> None:
        if messagebox.askyesno("SPTA", "Remover as tarefas do SPTA do Agendador?\n\nOs extratos "
                                       "deixam de ser organizados automaticamente.", parent=self):
            self.acao(agendamento.remover, "Tarefas removidas.")

    # ===================================================================== consulta e ações
    def _ocupado(self, ocupado: bool) -> None:
        for botao in (self._botao_atualizar, self._botao_registrar, self._botao_remover):
            botao.habilitar(not ocupado)

    def _avisar(self, texto: str, erro: bool = False) -> None:
        self._mensagem.configure(text=texto, fg=tema.VERMELHO if erro else tema.TEXTO_SECUNDARIO)

    def atualizar(self) -> None:
        nomes = list(self._quadros)
        for quadro in self._quadros.values():
            quadro.mostrar(None)

        def concluir(infos: list[agendamento.InfoTarefa]) -> None:
            self._ocupado(False)
            for info in infos:
                self._quadros[info.nome].mostrar(info)
            if not self._pasta.get() and infos[0].existe:
                self._pasta.set(pasta_registrada(infos[0].argumentos))

        def falhar(erro: BaseException) -> None:
            self._ocupado(False)
            self._avisar(f"Não foi possível consultar o Agendador de Tarefas: {erro}", erro=True)

        if self._executor.executar(lambda: [agendamento.consultar(n) for n in nomes],
                                   concluir, falhar):
            self._ocupado(True)

    def acao(self, tarefa, sucesso: str) -> None:
        """Roda uma ação do agendador em segundo plano e atualiza a página no fim."""
        def concluir(resultado: agendamento.Resultado) -> None:
            self._ocupado(False)
            if resultado.ok:
                self._avisar(sucesso)
            else:
                self._avisar(f"Falhou: {resultado.saida or 'sem detalhes'}", erro=True)
            self.atualizar()

        def falhar(erro: BaseException) -> None:
            self._ocupado(False)
            self._avisar(f"Falhou: {erro}", erro=True)

        if self._executor.executar(tarefa, concluir, falhar):
            self._ocupado(True)
            self._avisar("Aguarde…")
