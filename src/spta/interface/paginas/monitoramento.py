"""=================================================================================================
 *  SPTA | paginas/monitoramento — pastas monitoradas e arquivos detectados
 *  Monitores → criar, alterar, excluir, ativar/pausar e verificar agora
 *  Detectados → abrir em Arquivos bancários (você confere e confirma) ou dispensar
 *  Regra     → nada é processado a partir daqui; o processamento automático está desabilitado
 *  Atualização → a tela consulta ServicoMonitoramento.versao (barato) e só relê o banco quando
 *                houve verificação nova
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox

from spta import monitoramento
from spta.bancos import banco_por_codigo
from spta.interface import tema
from spta.interface.componentes import editor_monitor
from spta.interface.componentes.botao import Botao
from spta.interface.componentes.cartao import Cartao
from spta.interface.componentes.dica import associar_dica
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, titulo_secao
from spta.interface.paginas._consulta import combo, grade, rotulo
from spta.interface.tema import px

INTERVALO_VIGIA_MS = 1500
MOSTRAR_PENDENTES, MOSTRAR_TODOS = "Pendentes", "Todos (últimos 500)"
COLUNAS_MONITORES = [("nome", "Monitor", 150), ("pasta", "Pasta", 260), ("banco", "Banco", 120),
                     ("layouts", "Layouts", 110), ("intervalo", "Intervalo", 90),
                     ("acao", "Ação", 190), ("situacao", "Situação", 120),
                     ("verificacao", "Última verificação", 140), ("pendentes", "Pendentes", 80)]
COLUNAS_ARQUIVOS = [("detectado", "Detectado em", 140), ("monitor", "Monitor", 130),
                    ("arquivo", "Arquivo", 230), ("tamanho", "Tamanho", 80),
                    ("layout", "Layout", 80), ("validacao", "Validação", 110),
                    ("situacao", "Situação", 160), ("resumo", "Observações", 320)]


def _data(texto: str) -> str:
    """2026-12-03T15:17:07 → 03/12/2026 15:17:07"""
    if len(texto) < 19:
        return texto
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]} {texto[11:19]}"


def _tamanho(octetos: int) -> str:
    return f"{octetos / 1024:.1f} KB" if octetos >= 1024 else f"{octetos} B"


class PaginaMonitoramento(tk.Frame):
    def __init__(self, master: tk.Misc, servico: monitoramento.ServicoMonitoramento,
                 levar_ao_processamento: Callable[[str, list[str]], bool],
                 ao_mudar_pendentes: Callable[[int], None] | None = None) -> None:
        super().__init__(master, bg=tema.FUNDO)
        self._servico = servico
        self._levar = levar_ao_processamento
        self._ao_mudar_pendentes = ao_mudar_pendentes
        self._versao_vista = -1
        self._monitores: dict[str, monitoramento.Monitor] = {}
        self._arquivos: dict[str, monitoramento.ArquivoMonitorado] = {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=2)
        self.rowconfigure(3, weight=3)

        cabecalho = cabecalho_pagina(self, "Monitoramento de pastas",
                                     "Detecta extratos .RET novos nas pastas configuradas "
                                     "enquanto o SPTA está aberto. Nada é processado sozinho.")
        cabecalho.grid(row=0, column=0, sticky="ew", padx=px(MARGEM_PAGINA),
                       pady=(px(16), px(10)))
        self._botao_verificar = Botao(cabecalho.acoes, "Verificar agora", self.verificar_agora,
                                      icone="reanalisar")
        self._botao_verificar.pack(side="right")
        self._aviso = tk.Label(self, bg=tema.FUNDO, fg=tema.TEXTO_SECUNDARIO,
                               font=tema.fonte("pequeno"), anchor="w", justify="left",
                               text=monitoramento.MOTIVO_SEM_AUTOMATICO)
        self._aviso.grid(row=1, column=0, sticky="ew", padx=px(MARGEM_PAGINA), pady=(0, px(8)))
        self._criar_monitores()
        self._criar_arquivos()
        self.atualizar()
        self.after(INTERVALO_VIGIA_MS, self._vigiar)

    # --- montagem ------------------------------------------------------------ #
    def _criar_monitores(self) -> None:
        cartao = Cartao(self)
        cartao.grid(row=2, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(12)))
        corpo = cartao.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(1, weight=1)
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(8)))
        titulo_secao(topo, "Pastas monitoradas", "monitor").pack(side="left")
        self._botao_ativar = Botao(topo, "Ativar", self.alternar_ativo, icone="iniciar",
                                   variante="primario", fundo_externo=tema.BRANCO, altura=28)
        self._botao_excluir = Botao(topo, "Excluir", self.excluir, icone="excluir",
                                    variante="perigo", fundo_externo=tema.BRANCO, altura=28)
        self._botao_alterar = Botao(topo, "Alterar", self.alterar, icone="editar",
                                    fundo_externo=tema.BRANCO, altura=28)
        self._botao_novo = Botao(topo, "Novo monitor", self.novo, icone="adicionar",
                                 fundo_externo=tema.BRANCO, altura=28)
        for botao in (self._botao_ativar, self._botao_excluir, self._botao_alterar,
                      self._botao_novo):
            botao.pack(side="right", padx=(px(8), 0))
        self._grade_monitores = grade(corpo, COLUNAS_MONITORES, altura=4, linha=1)
        self._grade_monitores.bind("<<TreeviewSelect>>", lambda _e: self._ao_selecionar())
        self._grade_monitores.bind("<Double-1>", lambda _e: self.alterar())

    def _criar_arquivos(self) -> None:
        cartao = Cartao(self)
        cartao.grid(row=3, column=0, sticky="nsew", padx=px(MARGEM_PAGINA), pady=(0, px(16)))
        corpo = cartao.conteudo
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(1, weight=1)
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, px(8)))
        titulo_secao(topo, "Arquivos detectados", "arquivo").pack(side="left")
        self._mostrar = tk.StringVar(self, MOSTRAR_PENDENTES)
        rotulo(topo, "Mostrar", tema.BRANCO).pack(side="left", padx=(px(20), px(6)))
        combo(topo, self._mostrar, (MOSTRAR_PENDENTES, MOSTRAR_TODOS), 18,
              self._carregar_arquivos).pack(side="left")
        self._botao_levar = Botao(topo, "Abrir em Arquivos bancários", self.levar_ao_processamento,
                                  icone="processar", variante="primario",
                                  fundo_externo=tema.BRANCO, altura=28)
        self._botao_levar.pack(side="right")
        associar_dica(self._botao_levar,
                      lambda: "Abre os arquivos selecionados (ou todos os pendentes do monitor "
                              "selecionado) na tela Arquivos bancários. Lá você confere e clica "
                              "em Processar.")
        self._botao_dispensar = Botao(topo, "Dispensar", self.dispensar, icone="fechar",
                                      fundo_externo=tema.BRANCO, altura=28)
        self._botao_dispensar.pack(side="right", padx=(0, px(8)))
        associar_dica(self._botao_dispensar,
                      lambda: "Tira da lista de pendentes. O arquivo não é alterado; se mudar, "
                              "volta a aparecer.")
        self._grade_arquivos = grade(corpo, COLUNAS_ARQUIVOS, altura=8, linha=1)
        self._grade_arquivos.configure(selectmode="extended")
        self._grade_arquivos.tag_configure("pronto", foreground=tema.VERDE)

    # --- dados --------------------------------------------------------------- #
    def _vigiar(self) -> None:
        """Só relê o banco quando o serviço fez uma verificação nova."""
        if not self.winfo_exists():
            return
        if self._servico.versao != self._versao_vista:
            self.atualizar()
        self.after(INTERVALO_VIGIA_MS, self._vigiar)

    def atualizar(self) -> None:
        self._versao_vista = self._servico.versao
        selecionado = self._selecionado_id()
        try:
            monitores = monitoramento.listar_monitores()
            pendentes = monitoramento.pendentes_por_monitor()
        except Exception as erro:  # noqa: BLE001
            self._aviso.configure(text=f"Banco local indisponível: {erro}", fg=tema.VERMELHO)
            return
        arvore = self._grade_monitores
        arvore.delete(*arvore.get_children())
        self._monitores = {}
        for monitor in monitores:
            chave = str(monitor.id)
            self._monitores[chave] = monitor
            if monitor.ultimo_erro:
                situacao, tags = "Erro", ("erro",)
            elif monitor.ativo:
                situacao, tags = "● Ativo", ("pronto",)
            else:
                situacao, tags = "Pausado", ("neutro",)
            arvore.insert("", "end", iid=chave, tags=tags, values=(
                monitor.nome, monitor.pasta, monitor.banco_obj.nome, monitor.rotulo_layouts,
                monitor.rotulo_intervalo, monitor.rotulo_acao, situacao,
                _data(monitor.ultima_verificacao) or "—", pendentes.get(monitor.id, 0)))
        arvore.tag_configure("pronto", foreground=tema.VERDE)
        if not (selecionado and str(selecionado) in self._monitores) and self._monitores:
            selecionado = next(iter(self._monitores))  # sempre um monitor selecionado
        if selecionado:
            arvore.selection_set(str(selecionado))
        self._carregar_arquivos()
        self._atualizar_botoes()
        if self._ao_mudar_pendentes:
            self._ao_mudar_pendentes(sum(pendentes.values()))

    def _carregar_arquivos(self) -> None:
        try:
            arquivos = monitoramento.arquivos_detectados(
                apenas_pendentes=self._mostrar.get() == MOSTRAR_PENDENTES)
        except Exception:  # noqa: BLE001
            arquivos = []
        arvore = self._grade_arquivos
        marcados = set(arvore.selection())
        arvore.delete(*arvore.get_children())
        self._arquivos = {}
        for arquivo in arquivos:
            chave = str(arquivo.id)
            self._arquivos[chave] = arquivo
            if arquivo.situacao not in monitoramento.PENDENTES:
                tags = ("neutro",)
            elif arquivo.validacao in ("BLOQUEADO", monitoramento.FORA_DO_LAYOUT):
                tags = ("erro",)
            elif arquivo.validacao == "AVISO" or arquivo.duplicado:
                tags = ("aviso",)
            elif arquivo.situacao == monitoramento.PRONTO:
                tags = ("pronto",)
            else:
                tags = ()
            arvore.insert("", "end", iid=chave, tags=tags, values=(
                _data(arquivo.detectado_em) or "—", arquivo.monitor_nome, arquivo.nome,
                _tamanho(arquivo.tamanho), arquivo.layout or "—", arquivo.validacao or "—",
                arquivo.rotulo_situacao,
                " | ".join(filter(None, ["conteúdo já visto (duplicado)" if arquivo.duplicado
                                         else "", arquivo.resumo]))))
        arvore.selection_set([c for c in marcados if c in self._arquivos])
        self._atualizar_botoes()

    def _selecionado_id(self) -> int | None:
        chave = next(iter(self._grade_monitores.selection()), None)
        return int(chave) if chave else None

    def selecionado(self) -> monitoramento.Monitor | None:
        chave = next(iter(self._grade_monitores.selection()), None)
        return self._monitores.get(chave) if chave else None

    def _ao_selecionar(self) -> None:
        self._atualizar_botoes()

    def _atualizar_botoes(self) -> None:
        monitor = self.selecionado()
        for botao in (self._botao_alterar, self._botao_excluir, self._botao_ativar,
                      self._botao_verificar):
            botao.habilitar(monitor is not None)
        if monitor is not None:
            self._botao_ativar.definir_texto("Pausar" if monitor.ativo else "Ativar",
                                             "pausar" if monitor.ativo else "iniciar")
        tem_arquivos = bool(self._arquivos)
        self._botao_levar.habilitar(tem_arquivos)
        self._botao_dispensar.habilitar(bool(self._grade_arquivos.selection()) or tem_arquivos)

    # --- ações: monitores ---------------------------------------------------- #
    def novo(self) -> None:
        salvo = editor_monitor.editar_monitor(self, None)
        if salvo is not None:
            self.atualizar()
            self._grade_monitores.selection_set(str(salvo.id))
            self._atualizar_botoes()

    def alterar(self) -> None:
        monitor = self.selecionado()
        if monitor is None:
            return
        if editor_monitor.editar_monitor(self, monitor) is not None:
            self._servico.recarregar()
            self.atualizar()

    def excluir(self) -> None:
        monitor = self.selecionado()
        if monitor is None:
            return
        if not messagebox.askyesno("SPTA", f"Excluir o monitor {monitor.nome!r}?\n\nA lista do "
                                           f"que ele detectou também é apagada. A pasta e os "
                                           f"arquivos não são alterados."):
            return
        try:
            monitoramento.excluir_monitor(monitor.id)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível excluir:\n\n{erro}")
        self._servico.recarregar()
        self.atualizar()

    def alternar_ativo(self) -> None:
        monitor = self.selecionado()
        if monitor is None:
            return
        if not monitor.ativo and not messagebox.askyesno(
                "SPTA", f"Ativar o monitor {monitor.nome!r}?\n\nPasta: {monitor.pasta}\n"
                        f"Verificação: a cada {monitor.rotulo_intervalo}, enquanto o SPTA "
                        f"estiver aberto.\nAção: {monitor.rotulo_acao}.\n\nNenhum arquivo será "
                        f"movido, copiado ou apagado pelo monitoramento."):
            return
        try:
            monitoramento.definir_ativo(monitor.id, not monitor.ativo)
        except Exception as erro:  # noqa: BLE001
            messagebox.showerror("SPTA", f"Não foi possível alterar o monitor:\n\n{erro}")
            return
        self._servico.recarregar()
        self.atualizar()

    def verificar_agora(self) -> None:
        monitor = self.selecionado()
        if monitor is not None:
            self._servico.verificar_agora(monitor.id)

    # --- ações: arquivos ----------------------------------------------------- #
    def _alvos(self) -> list[monitoramento.ArquivoMonitorado]:
        selecionados = [self._arquivos[c] for c in self._grade_arquivos.selection()
                        if c in self._arquivos]
        if selecionados:
            return selecionados
        monitor = self.selecionado()
        return [a for a in self._arquivos.values()
                if a.situacao in monitoramento.PENDENTES
                and (monitor is None or a.monitor_id == monitor.id)]

    def levar_ao_processamento(self) -> None:
        alvos = [a for a in self._alvos() if a.situacao in monitoramento.PENDENTES]
        if not alvos:
            messagebox.showinfo("SPTA", "Nenhum arquivo pendente selecionado.")
            return
        bancos = {a.banco for a in alvos}
        if len(bancos) > 1:
            messagebox.showerror("SPTA", "Os arquivos são de bancos diferentes. Selecione "
                                         "arquivos de um único banco (ou um monitor).")
            return
        existentes = [a.caminho for a in alvos if Path(a.caminho).is_file()]
        sumidos = len(alvos) - len(existentes)
        if not existentes:
            messagebox.showerror("SPTA", "Os arquivos não estão mais na pasta.")
            self._servico.recarregar()
            return
        banco = banco_por_codigo(bancos.pop())
        if not banco.tem_formato:
            messagebox.showerror("SPTA", f"{banco.nome}: formato do arquivo ainda não "
                                         f"cadastrado; não é possível processar.")
            return
        if sumidos:
            messagebox.showwarning("SPTA", f"{sumidos} arquivo(s) não estão mais na pasta e "
                                           f"ficaram de fora.")
        self._levar(banco.codigo, existentes)

    def dispensar(self) -> None:
        alvos = self._alvos()
        if not alvos:
            return
        if not messagebox.askyesno("SPTA", f"Dispensar {len(alvos)} arquivo(s) da lista de "
                                           f"pendentes?\n\nOs arquivos não são alterados."):
            return
        monitoramento.dispensar(a.id for a in alvos)
        self.atualizar()
