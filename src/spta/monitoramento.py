"""=================================================================================================
 *  SPTA | monitoramento — detecta arquivos .RET novos em pastas configuradas pelo usuário
 *  Monitor   → pasta, banco, layouts aceitos, intervalo e ação; criado SEMPRE pausado
 *  Ações     → DETECTAR (só lista, não abre o arquivo) | ANALISAR (prévia, sem alterar nada) |
 *              PREPARAR (prévia + marca os aptos para levar ao Processamento)
 *  Automático → processar sem o usuário está DESABILITADO (PROCESSAMENTO_AUTOMATICO_DISPONIVEL);
 *              o SPTA nunca move, copia ou apaga arquivos a partir do monitoramento
 *  Mecanismo → uma thread que DORME até a próxima verificação (Event.wait com prazo); cada
 *              verificação só lista a pasta (stat). Funciona também em unidades de rede/VAN,
 *              onde notificações do sistema não são confiáveis.
 *  Estável   → arquivo só é considerado depois de ESTABILIDADE_SEGUNDOS sem mudar (evita pegar
 *              arquivo ainda sendo copiado); se mudar depois, é detectado de novo.
 *  ============================================================================================ """
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from spta import eventos, persistencia
from spta.arquivos import eh_arquivo_de_entrada, esta_em_pasta_organizada, listar_arquivos
from spta.bancos import BANCOS, Banco, banco_por_codigo
from spta.relatorio import PREFIXO_LOG

PROCESSAMENTO_AUTOMATICO_DISPONIVEL = False
MOTIVO_SEM_AUTOMATICO = ("Processamento automático desabilitado: o SPTA nunca processa sozinho. "
                         "Os arquivos detectados são conferidos e processados por você.")

DETECTAR, ANALISAR, PREPARAR = "DETECTAR", "ANALISAR", "PREPARAR"
ROTULOS_ACAO = {DETECTAR: "Somente detectar", ANALISAR: "Detectar e analisar",
                PREPARAR: "Detectar, analisar e preparar"}
INTERVALOS = {30: "30 segundos", 60: "1 minuto", 300: "5 minutos", 900: "15 minutos",
              1800: "30 minutos", 3600: "1 hora"}
INTERVALO_PADRAO = 300
ESTABILIDADE_SEGUNDOS = 10
ESPERA_APOS_FALHA = 60

# situação de cada arquivo visto por um monitor
AGUARDANDO, DETECTADO, ANALISADO, PRONTO = "AGUARDANDO", "DETECTADO", "ANALISADO", "PRONTO"
DISPENSADO, SAIU, PROCESSADO = "DISPENSADO", "SAIU", "PROCESSADO"
ROTULOS_SITUACAO = {AGUARDANDO: "Aguardando cópia terminar", DETECTADO: "Novo",
                    ANALISADO: "Analisado", PRONTO: "Pronto para processar",
                    DISPENSADO: "Dispensado", SAIU: "Saiu da pasta", PROCESSADO: "Processado"}
PENDENTES = (DETECTADO, ANALISADO, PRONTO)
NA_PASTA = (AGUARDANDO, DETECTADO, ANALISADO, PRONTO, DISPENSADO)
FORA_DO_LAYOUT = "FORA DO LAYOUT"


@dataclass(frozen=True)
class Monitor:
    nome: str
    pasta: str
    banco: str
    layouts: tuple[str, ...] = ()  # vazio = todos os layouts do banco
    incluir_subpastas: bool = False
    intervalo: int = INTERVALO_PADRAO
    acao: str = DETECTAR
    ativo: bool = False
    processar_automaticamente: bool = False
    id: int | None = None
    ultima_verificacao: str = ""
    ultimo_erro: str = ""

    @property
    def rotulo_acao(self) -> str:
        return ROTULOS_ACAO.get(self.acao, self.acao)

    @property
    def rotulo_intervalo(self) -> str:
        return INTERVALOS.get(self.intervalo, f"{self.intervalo} s")

    @property
    def rotulo_layouts(self) -> str:
        return ", ".join(self.layouts) or "todos"

    @property
    def banco_obj(self) -> Banco:
        return banco_por_codigo(self.banco)


@dataclass(frozen=True)
class ArquivoMonitorado:
    id: int
    monitor_id: int
    monitor_nome: str
    caminho: str
    tamanho: int
    situacao: str
    detectado_em: str
    layout: str
    validacao: str
    resumo: str
    duplicado: bool
    banco: str

    @property
    def nome(self) -> str:
        return Path(self.caminho).name

    @property
    def rotulo_situacao(self) -> str:
        return ROTULOS_SITUACAO.get(self.situacao, self.situacao)


@dataclass
class ResultadoVerificacao:
    monitor_id: int
    novos: int = 0
    analisados: int = 0
    prontos: int = 0
    sairam: int = 0
    erro: str = ""

    @property
    def mudou(self) -> bool:
        return bool(self.novos or self.analisados or self.sairam or self.erro)


# =========================================================================== cadastro
def _monitor(linha) -> Monitor:
    return Monitor(nome=linha["nome"], pasta=linha["pasta"], banco=linha["banco"],
                   layouts=tuple(x for x in linha["layouts"].split(",") if x),
                   incluir_subpastas=bool(linha["incluir_subpastas"]),
                   intervalo=linha["intervalo_seg"], acao=linha["acao"],
                   ativo=bool(linha["ativo"]),
                   processar_automaticamente=bool(linha["processar_automaticamente"]),
                   id=linha["id"], ultima_verificacao=linha["ultima_verificacao"],
                   ultimo_erro=linha["ultimo_erro"])


def listar_monitores() -> list[Monitor]:
    with persistencia.conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM monitores ORDER BY nome COLLATE NOCASE").fetchall()
    return [_monitor(linha) for linha in linhas]


def obter_monitor(monitor_id: int) -> Monitor | None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT * FROM monitores WHERE id = ?", (monitor_id,)).fetchone()
    return _monitor(linha) if linha else None


def validar_monitor(monitor: Monitor) -> list[str]:
    erros: list[str] = []
    if not monitor.nome.strip():
        erros.append("Nome: informe um nome")
    if not monitor.pasta.strip():
        erros.append("Pasta: informe a pasta a monitorar")
    elif not Path(monitor.pasta).is_dir():
        erros.append(f"Pasta: não encontrada ({monitor.pasta})")
    banco = next((b for b in BANCOS if b.codigo == monitor.banco), None)
    if banco is None:
        erros.append("Banco: escolha um banco")
    else:
        if monitor.acao != DETECTAR and not banco.tem_formato:
            erros.append(f"Banco: {banco.nome} ainda não tem formato cadastrado; "
                         f"só é possível \"{ROTULOS_ACAO[DETECTAR]}\"")
        estranhos = [x for x in monitor.layouts if x not in banco.layouts]
        if estranhos:
            erros.append(f"Layouts: não existem para {banco.nome}: {', '.join(estranhos)}")
    if monitor.acao not in ROTULOS_ACAO:
        erros.append("Ação: escolha uma ação")
    if monitor.intervalo not in INTERVALOS:
        erros.append("Intervalo: escolha um intervalo da lista")
    if monitor.processar_automaticamente and not PROCESSAMENTO_AUTOMATICO_DISPONIVEL:
        erros.append(MOTIVO_SEM_AUTOMATICO)
    return erros


def salvar_monitor(monitor: Monitor) -> Monitor:
    """Cria (sempre PAUSADO) ou altera. ValueError com os motivos se for inválido."""
    monitor = replace(monitor, nome=monitor.nome.strip(),
                      pasta=os.path.normpath(monitor.pasta.strip()) if monitor.pasta.strip()
                      else "")
    erros = validar_monitor(monitor)
    if erros:
        raise ValueError("\n".join(erros))
    momento, usuario = eventos.agora(), eventos.usuario_atual()
    campos = (monitor.nome, monitor.pasta, monitor.banco, ",".join(monitor.layouts),
              int(monitor.incluir_subpastas), monitor.intervalo, monitor.acao)
    with persistencia.conectar() as conexao:
        if conexao.execute("SELECT 1 FROM monitores WHERE nome = ? COLLATE NOCASE AND id IS NOT ?",
                           (monitor.nome, monitor.id)).fetchone():
            raise ValueError(f"Nome: já existe um monitor chamado {monitor.nome!r}")
        if monitor.id is None:
            cursor = conexao.execute(
                "INSERT INTO monitores (nome, pasta, banco, layouts, incluir_subpastas, "
                "intervalo_seg, acao, ativo, processar_automaticamente, criado_em, alterado_em, "
                "usuario) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?)",
                (*campos, momento, momento, usuario))
            monitor = replace(monitor, id=cursor.lastrowid, ativo=False)
            acao = "criado"
        else:
            if not conexao.execute(
                    "UPDATE monitores SET nome = ?, pasta = ?, banco = ?, layouts = ?, "
                    "incluir_subpastas = ?, intervalo_seg = ?, acao = ?, alterado_em = ?, "
                    "usuario = ? WHERE id = ?", (*campos, momento, usuario, monitor.id)).rowcount:
                raise ValueError("o monitor não existe mais")
            acao = "alterado"
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"monitor {acao}: {monitor.nome} ({monitor.rotulo_acao}, a cada "
                      f"{monitor.rotulo_intervalo})", arquivo=monitor.pasta,
                      acao=f"monitor {acao}", resultado="ok")
    return obter_monitor(monitor.id) or monitor


def definir_ativo(monitor_id: int, ativo: bool) -> None:
    monitor = obter_monitor(monitor_id)
    if monitor is None:
        raise ValueError("o monitor não existe mais")
    if ativo:
        erros = validar_monitor(monitor)
        if erros:
            raise ValueError("\n".join(erros))
    with persistencia.conectar() as conexao:
        conexao.execute("UPDATE monitores SET ativo = ?, ultimo_erro = '' WHERE id = ?",
                        (int(ativo), monitor_id))
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"monitor {'ativado' if ativo else 'pausado'}: {monitor.nome}",
                      arquivo=monitor.pasta, acao="monitor ativado" if ativo else "monitor pausado",
                      resultado="ok")


def excluir_monitor(monitor_id: int) -> None:
    """Apaga o monitor e a lista do que ele detectou (os arquivos na pasta não são tocados)."""
    monitor = obter_monitor(monitor_id)
    with persistencia.conectar() as conexao:
        conexao.execute("DELETE FROM monitor_arquivos WHERE monitor_id = ?", (monitor_id,))
        conexao.execute("DELETE FROM monitores WHERE id = ?", (monitor_id,))
    if monitor:
        eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                          f"monitor excluído: {monitor.nome}", arquivo=monitor.pasta,
                          acao="monitor excluído", resultado="ok")


# =========================================================================== consulta
def arquivos_detectados(monitor_id: int | None = None, apenas_pendentes: bool = True,
                        limite: int = 500) -> list[ArquivoMonitorado]:
    condicoes, valores = [], []
    if monitor_id is not None:
        condicoes.append("a.monitor_id = ?")
        valores.append(monitor_id)
    situacoes = PENDENTES if apenas_pendentes else (*PENDENTES, AGUARDANDO, DISPENSADO, SAIU,
                                                    PROCESSADO)
    condicoes.append(f"a.situacao IN ({','.join('?' * len(situacoes))})")
    valores += situacoes
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT a.*, m.nome AS monitor_nome, m.banco FROM monitor_arquivos a "
            "JOIN monitores m ON m.id = a.monitor_id WHERE " + " AND ".join(condicoes)
            + " ORDER BY a.atualizado_em DESC, a.id DESC LIMIT ?", [*valores, limite]).fetchall()
    return [ArquivoMonitorado(r["id"], r["monitor_id"], r["monitor_nome"], r["caminho"],
                              r["tamanho"], r["situacao"], r["detectado_em"], r["layout"],
                              r["validacao"], r["resumo"], bool(r["duplicado"]), r["banco"])
            for r in linhas]


def pendentes_por_monitor() -> dict[int, int]:
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            f"SELECT monitor_id, count(*) FROM monitor_arquivos WHERE situacao IN "
            f"({','.join('?' * len(PENDENTES))}) GROUP BY monitor_id", PENDENTES).fetchall()
    return {r[0]: r[1] for r in linhas}


def dispensar(ids: Iterable[int]) -> int:
    """Tira da lista de pendentes (o arquivo continua na pasta; se mudar, volta a aparecer)."""
    ids = list(ids)
    if not ids:
        return 0
    with persistencia.conectar() as conexao:
        alterados = conexao.execute(
            f"UPDATE monitor_arquivos SET situacao = ?, atualizado_em = ? WHERE id IN "
            f"({','.join('?' * len(ids))}) AND situacao IN ({','.join('?' * len(PENDENTES))})",
            [DISPENSADO, eventos.agora(), *ids, *PENDENTES]).rowcount
    return alterados


# =========================================================================== verificação
def _chave(caminho: str) -> str:
    return os.path.normcase(os.path.normpath(caminho))


def _listar(monitor: Monitor) -> dict[str, tuple[int, float]]:
    encontrados: dict[str, tuple[int, float]] = {}
    for arquivo in listar_arquivos(Path(monitor.pasta), monitor.incluir_subpastas):
        if (not eh_arquivo_de_entrada(arquivo) or arquivo.name.startswith(PREFIXO_LOG)
                or esta_em_pasta_organizada(arquivo)):
            continue
        try:
            info = arquivo.stat()
        except OSError:  # sumiu entre a listagem e o stat
            continue
        encontrados[str(arquivo)] = (info.st_size, info.st_mtime)
    return encontrados


def _processados_pelo_spta(conexao, caminhos: list[str], desde: dict[str, str]) -> set[str]:
    """Caminhos que o SPTA processou (histórico) depois de o monitor vê-los."""
    feitos: set[str] = set()
    for caminho in caminhos:
        linha = conexao.execute(
            "SELECT 1 FROM arquivos a JOIN execucoes e ON e.id = a.execucao_id "
            "WHERE a.caminho_original = ? COLLATE NOCASE AND a.status IN ('MOVIDO', 'COPIADO') "
            "AND e.iniciada_em >= ? LIMIT 1", (caminho, desde[caminho][:19])).fetchone()
        if linha:
            feitos.add(caminho)
    return feitos


def _pior_validacao(itens) -> str:
    from spta import validacao
    niveis = [i.validacao for i in itens if i.validacao]
    for nivel in (validacao.BLOQUEADO, validacao.AVISO, validacao.PRONTO):
        if nivel in niveis:
            return nivel
    return "IGNORADO"


def _resumo_da_analise(monitor: Monitor, itens) -> dict:
    from spta.dominio import Status
    layout = next((i.layout for i in itens if i.layout and i.layout != "-"), "")
    validacao = _pior_validacao(itens)
    motivos: list[str] = []
    for item in itens:
        if item.status in (Status.IGNORADO, Status.ERRO, Status.BLOQUEADO) and item.detalhe:
            motivos.append(item.detalhe)
        motivos += item.motivos_validacao
    if monitor.layouts and layout and layout not in monitor.layouts:
        validacao = FORA_DO_LAYOUT
        motivos.insert(0, f"layout {layout} não previsto neste monitor "
                          f"({monitor.rotulo_layouts})")
    apto = validacao in ("PRONTO", "AVISO")
    return {"layout": layout, "validacao": validacao,
            "resumo": " | ".join(dict.fromkeys(motivos))[:500],
            "hash_sha256": next((i.hash_sha256 for i in itens if i.hash_sha256), "") or "",
            "duplicado": int(any(i.duplicidade for i in itens)),
            "situacao": PRONTO if apto and monitor.acao == PREPARAR else ANALISADO}


def _analisar(monitor: Monitor, caminhos: list[str]) -> dict[str, dict]:
    from spta import servico
    planos = servico.analisar([Path(c) for c in caminhos], False, monitor.banco_obj)
    por_arquivo: dict[str, list] = {}
    for plano in planos:
        for item in plano.itens:
            por_arquivo.setdefault(_chave(str(item.origem)), []).append(item)
    return {c: _resumo_da_analise(monitor, por_arquivo.get(_chave(c), [])) for c in caminhos}


def verificar(monitor: Monitor, agora: float | None = None) -> ResultadoVerificacao:
    """Uma verificação da pasta. Só lê (stat; e o conteúdo, se a ação for analisar)."""
    agora = time.time() if agora is None else agora
    resultado = ResultadoVerificacao(monitor.id)
    momento = eventos.agora()
    try:
        if not Path(monitor.pasta).is_dir():
            raise FileNotFoundError(f"pasta inacessível: {monitor.pasta}")
        encontrados = _listar(monitor)
    except OSError as erro:
        resultado.erro = str(erro)
        if monitor.ultimo_erro != resultado.erro:  # registra só quando o estado muda
            eventos.registrar(eventos.WARNING, eventos.MONITOR_ERRO,
                              f"{monitor.nome}: {resultado.erro}", arquivo=monitor.pasta,
                              acao="monitorar", resultado="erro")
        with persistencia.conectar() as conexao:
            conexao.execute("UPDATE monitores SET ultima_verificacao = ?, ultimo_erro = ? "
                            "WHERE id = ?", (momento, resultado.erro, monitor.id))
        return resultado

    with persistencia.conectar() as conexao:
        registros = {_chave(r["caminho"]): r for r in conexao.execute(
            "SELECT * FROM monitor_arquivos WHERE monitor_id = ?", (monitor.id,)).fetchall()}
        detectados: list[str] = []
        for caminho, (tamanho, modificado) in encontrados.items():
            anterior = registros.get(_chave(caminho))
            estavel = agora - modificado >= ESTABILIDADE_SEGUNDOS
            mudou = (anterior is None or anterior["tamanho"] != tamanho
                     or anterior["modificado"] != modificado
                     or anterior["situacao"] in (SAIU, PROCESSADO))
            if mudou:
                situacao = DETECTADO if estavel else AGUARDANDO
                conexao.execute(
                    "INSERT INTO monitor_arquivos (monitor_id, caminho, tamanho, modificado, "
                    "visto_em, detectado_em, situacao, atualizado_em) VALUES (?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(monitor_id, caminho) DO UPDATE SET tamanho = excluded.tamanho, "
                    "modificado = excluded.modificado, visto_em = excluded.visto_em, "
                    "detectado_em = excluded.detectado_em, situacao = excluded.situacao, "
                    "layout = '', validacao = '', resumo = '', hash_sha256 = '', duplicado = 0, "
                    "atualizado_em = excluded.atualizado_em",
                    (monitor.id, caminho, tamanho, modificado, momento,
                     momento if estavel else "", situacao, momento))
            elif anterior["situacao"] == AGUARDANDO and estavel:
                situacao = DETECTADO
                conexao.execute("UPDATE monitor_arquivos SET situacao = ?, detectado_em = ?, "
                                "atualizado_em = ? WHERE id = ?",
                                (DETECTADO, momento, momento, anterior["id"]))
            else:
                continue
            if situacao == DETECTADO:
                detectados.append(caminho)

        presentes = {_chave(c) for c in encontrados}
        sumidos = {r["caminho"]: r["visto_em"] for chave, r in registros.items()
                   if chave not in presentes and r["situacao"] in NA_PASTA}
        processados = _processados_pelo_spta(conexao, list(sumidos), sumidos)
        for caminho in sumidos:
            conexao.execute("UPDATE monitor_arquivos SET situacao = ?, atualizado_em = ? "
                            "WHERE monitor_id = ? AND caminho = ?",
                            (PROCESSADO if caminho in processados else SAIU, momento,
                             monitor.id, caminho))
        conexao.execute("UPDATE monitores SET ultima_verificacao = ?, ultimo_erro = '' "
                        "WHERE id = ?", (momento, monitor.id))
    resultado.novos, resultado.sairam = len(detectados), len(sumidos)

    if detectados and monitor.acao in (ANALISAR, PREPARAR):
        try:
            analises = _analisar(monitor, detectados)
        except Exception as erro:  # noqa: BLE001 - a detecção continua valendo
            resultado.erro = f"análise falhou: {erro}"
            eventos.registrar(eventos.ERROR, eventos.MONITOR_ERRO,
                              f"{monitor.nome}: {resultado.erro}", arquivo=monitor.pasta,
                              acao="monitorar", resultado="erro")
        else:
            with persistencia.conectar() as conexao:
                for caminho, dados in analises.items():
                    conexao.execute(
                        "UPDATE monitor_arquivos SET layout = ?, validacao = ?, resumo = ?, "
                        "hash_sha256 = ?, duplicado = ?, situacao = ?, atualizado_em = ? "
                        "WHERE monitor_id = ? AND caminho = ? AND situacao = ?",
                        (dados["layout"], dados["validacao"], dados["resumo"],
                         dados["hash_sha256"], dados["duplicado"], dados["situacao"],
                         eventos.agora(), monitor.id, caminho, DETECTADO))
            resultado.analisados = len(analises)
            resultado.prontos = sum(1 for d in analises.values() if d["situacao"] == PRONTO)

    if resultado.novos:
        extra = (f"; {resultado.prontos} pronto(s) para processar"
                 if monitor.acao == PREPARAR else "")
        eventos.registrar(eventos.INFO, eventos.MONITOR_DETECCAO,
                          f"{monitor.nome}: {resultado.novos} arquivo(s) novo(s){extra}",
                          arquivo=monitor.pasta, acao=monitor.rotulo_acao.lower(),
                          resultado="detectado")
    return resultado


# =========================================================================== serviço
class ServicoMonitoramento:
    """Thread única que acorda só quando algum monitor ativo vence (ou quando pedido).
    Não usa Tkinter: a tela consulta ``versao`` para saber se precisa se atualizar."""

    def __init__(self, ao_mudar: Callable[[], None] | None = None) -> None:
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._pedidos: set[int] = set()
        self._trava = threading.Lock()
        self._proximas: dict[int, float] = {}
        self._thread: threading.Thread | None = None
        self._ao_mudar = ao_mudar
        self.versao = 0
        self.verificando: int | None = None

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def iniciar(self) -> None:
        if self.rodando:
            return
        self._parar.clear()
        self._thread = threading.Thread(target=self._executar, name="spta-monitor", daemon=True)
        self._thread.start()

    def parar(self, espera: float = 10.0) -> None:
        self._parar.set()
        self._acordar.set()
        if self._thread is not None:
            self._thread.join(timeout=espera)

    def recarregar(self) -> None:
        """Cadastro mudou: reavalia prazos (um monitor recém-ativado é verificado já)."""
        self._acordar.set()

    def verificar_agora(self, monitor_id: int) -> None:
        with self._trava:
            self._pedidos.add(monitor_id)
        self._acordar.set()

    def _avisar(self) -> None:
        self.versao += 1
        if self._ao_mudar:
            self._ao_mudar()

    def _executar(self) -> None:
        while not self._parar.is_set():
            espera: float | None = None
            try:
                monitores = listar_monitores()
            except Exception as erro:  # noqa: BLE001 - banco ocupado/indisponível: tenta depois
                eventos.registrar(eventos.ERROR, eventos.MONITOR_ERRO,
                                  f"monitoramento sem acesso ao banco local: {erro}")
                monitores, espera = [], ESPERA_APOS_FALHA
            with self._trava:
                pedidos, self._pedidos = self._pedidos, set()
            ativos = {m.id for m in monitores if m.ativo}
            self._proximas = {i: t for i, t in self._proximas.items() if i in ativos}
            for monitor in monitores:
                if self._parar.is_set():
                    return
                vencido = monitor.ativo and self._proximas.get(monitor.id, 0) <= time.monotonic()
                if not (vencido or monitor.id in pedidos):
                    continue
                self.verificando = monitor.id
                try:
                    verificar(monitor)
                except Exception as erro:  # noqa: BLE001 - um monitor não derruba os outros
                    eventos.registrar(eventos.ERROR, eventos.MONITOR_ERRO,
                                      f"{monitor.nome}: {erro}", arquivo=monitor.pasta)
                finally:
                    self.verificando = None
                if monitor.ativo:
                    self._proximas[monitor.id] = time.monotonic() + monitor.intervalo
                self._avisar()
            if self._proximas and espera is None:
                espera = max(1.0, min(self._proximas.values()) - time.monotonic())
            self._acordar.wait(timeout=espera)  # dorme: sem consumo de CPU
            self._acordar.clear()
