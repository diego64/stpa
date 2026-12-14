"""=================================================================================================
 *  SPTA | notificacao — resumo do dia (processamentos, erros, extratos faltando) por e-mail/Teams
 *  Resumo     → montar_resumo: execuções das últimas ``horas`` + pendencias.verificar +
 *               saldos que não emendam (valores.conferir_continuidade, últimos 15 dias)
 *  Config     → <pasta de dados>/notificacao.json (exemplo em CONFIG_EXEMPLO); sem o arquivo,
 *               o resumo só é mostrado, nada é enviado
 *  E-mail     → smtplib (STARTTLS, SSL ou sem segurança - esta só sem login, para a senha
 *               nunca trafegar aberta); a SENHA nunca fica no JSON: vem do
 *               Gerenciador de Credenciais do Windows (cmdkey /generic:SPTA/SMTP ...) ou da
 *               variável SPTA_SMTP_SENHA
 *  Teams      → webhook de um fluxo do Workflows ("quando uma solicitação de webhook for
 *               recebida"): cartão adaptável com o mesmo texto
 *  Obs: só biblioteca padrão. Cada envio (ok ou falha) vira um evento "notificacao".
 *  ============================================================================================ """
from __future__ import annotations

import ctypes
import json
import os
import smtplib
import ssl
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.message import EmailMessage

from spta import eventos, historico, pendencias, persistencia, valores

NOME_CONFIG = "notificacao.json"
DIAS_CONFERENCIA_SALDO = 15  # o resumo confere a continuidade dos saldos destes dias
CREDENCIAL_PADRAO = "SPTA/SMTP"
VARIAVEL_SENHA = "SPTA_SMTP_SENHA"
TEMPO_LIMITE_S = 30
MAXIMO_ITENS_LISTA = 20
SEM_SEGURANCA = "nenhuma"
SEGURANCAS_EMAIL = ("starttls", "ssl", SEM_SEGURANCA)
CONFIG_EXEMPLO = {
    "email": {"servidor": "smtp.office365.com", "porta": 587, "seguranca": "starttls",
              "usuario": "automacao@empresa.com.br", "remetente": "automacao@empresa.com.br",
              "destinatarios": ["financeiro@empresa.com.br"], "credencial": CREDENCIAL_PADRAO},
    "teams": {"webhook": "https://...logic.azure.com/workflows/..."},
    "enviar_sem_novidade": True,
}


# =========================================================================== resumo
@dataclass
class Resumo:
    gerado_em: datetime
    horas: int
    execucoes: int = 0
    processados: int = 0
    copiados: int = 0
    ignorados: int = 0
    erros: int = 0
    bloqueados: int = 0
    arquivos_com_problema: list[str] = field(default_factory=list)
    eventos_de_erro: list[str] = field(default_factory=list)
    pendencias: pendencias.ResultadoPendencias | None = None
    divergencias_saldo: list[str] = field(default_factory=list)

    @property
    def alertas(self) -> int:
        faltando = len(self.pendencias.pendencias) if self.pendencias else 0
        return (self.erros + self.bloqueados + len(self.eventos_de_erro) + faltando
                + len(self.divergencias_saldo))

    @property
    def tem_novidade(self) -> bool:
        return bool(self.execucoes or self.alertas)

    @property
    def assunto(self) -> str:
        situacao = f"{self.alertas} alerta(s)" if self.alertas else "OK"
        return f"SPTA · Resumo {self.gerado_em:%d/%m/%Y %H:%M} · {situacao}"

    def linhas(self) -> list[str]:
        texto = [f"Últimas {self.horas} h (até {self.gerado_em:%d/%m/%Y %H:%M})", "",
                 f"Processamentos: {self.execucoes}",
                 f"  Arquivos processados: {self.processados}  (cópias: {self.copiados})",
                 f"  Ignorados: {self.ignorados}",
                 f"  Erros: {self.erros}   Bloqueados: {self.bloqueados}"]
        if self.arquivos_com_problema:
            texto += ["", "Arquivos com erro ou bloqueados:",
                      *(f"  - {a}" for a in self.arquivos_com_problema)]
        if self.eventos_de_erro:
            texto += ["", "Erros registrados:", *(f"  - {e}" for e in self.eventos_de_erro)]
        if self.pendencias is not None:
            texto += ["", f"Extratos: {self.pendencias.resumo}",
                      *(f"  - {p}" for p in self.pendencias.pendencias[:MAXIMO_ITENS_LISTA])]
            if len(self.pendencias.pendencias) > MAXIMO_ITENS_LISTA:
                texto.append(f"  ... e mais {len(self.pendencias.pendencias) - MAXIMO_ITENS_LISTA}")
        if self.divergencias_saldo:
            texto += ["", f"Saldos que não emendam ({DIAS_CONFERENCIA_SALDO} dias):",
                      *(f"  - {d}" for d in self.divergencias_saldo[:MAXIMO_ITENS_LISTA])]
        return texto

    @property
    def texto(self) -> str:
        return "\n".join(self.linhas())


def montar_resumo(horas: int = 24, agora: datetime | None = None,
                  com_pendencias: bool = True) -> Resumo:
    agora = agora or datetime.now()
    desde = (agora - timedelta(hours=horas)).isoformat(timespec="seconds")
    resumo = Resumo(agora, horas)
    with persistencia.conectar() as conexao:
        linha = conexao.execute(
            "SELECT count(*), sum(processados), sum(copiados), sum(ignorados), sum(erros), "
            "sum(bloqueados) FROM execucoes WHERE processo = ? AND tipo = ? "
            "AND iniciada_em >= ?",
            (historico.PROCESSO_BANCARIO, historico.PROCESSAMENTO, desde)).fetchone()
        (resumo.execucoes, resumo.processados, resumo.copiados, resumo.ignorados,
         resumo.erros, resumo.bloqueados) = (int(valor or 0) for valor in linha)
        resumo.arquivos_com_problema = [
            f"{r['nome_original']} [{historico.ROTULOS_STATUS.get(r['status'], r['status'])}]"
            + (f": {r['erro']}" if r["erro"] else "")
            for r in conexao.execute(
                "SELECT a.nome_original, a.status, a.erro FROM arquivos a "
                "JOIN execucoes e ON e.id = a.execucao_id WHERE e.processo = ? "
                "AND e.iniciada_em >= ? AND a.status IN ('ERRO', 'BLOQUEADO') "
                "ORDER BY a.id LIMIT ?",
                (historico.PROCESSO_BANCARIO, desde, MAXIMO_ITENS_LISTA))]
        resumo.eventos_de_erro = [
            f"{r['momento'][11:16]} {r['mensagem'] or r['evento']}"
            for r in conexao.execute(
                "SELECT momento, evento, mensagem FROM eventos WHERE nivel = ? "
                "AND momento >= ? ORDER BY id LIMIT ?",
                (eventos.ERROR, desde, MAXIMO_ITENS_LISTA))]
    if com_pendencias:
        resumo.pendencias = pendencias.verificar(agora.date())
        resumo.divergencias_saldo = [str(d) for d in valores.conferir_continuidade(
            desde=agora.date() - timedelta(days=DIAS_CONFERENCIA_SALDO))]
    return resumo


# =========================================================================== configuração
def caminho_config():
    return persistencia.pasta_dados() / NOME_CONFIG


def carregar_config() -> dict | None:
    """Conteúdo de notificacao.json, ou None se o arquivo não existir."""
    caminho = caminho_config()
    if not caminho.exists():
        return None
    return json.loads(caminho.read_text(encoding="utf-8-sig"))


def ler_credencial(alvo: str) -> str | None:
    """Senha de uma credencial genérica do Gerenciador de Credenciais do Windows
    (criada com: cmdkey /generic:<alvo> /user:<usuário> /pass). None se não existir."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Credencial(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
                    ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                    ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR)]

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi32.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.POINTER(ctypes.POINTER(Credencial))]
    advapi32.CredReadW.restype = wintypes.BOOL
    advapi32.CredFree.argtypes = [ctypes.c_void_p]
    ponteiro = ctypes.POINTER(Credencial)()
    if not advapi32.CredReadW(alvo, 1, 0, ctypes.byref(ponteiro)):  # 1 = CRED_TYPE_GENERIC
        return None
    try:
        credencial = ponteiro.contents
        bruto = ctypes.string_at(credencial.CredentialBlob, credencial.CredentialBlobSize)
        return bruto.decode("utf-16-le")
    finally:
        advapi32.CredFree(ponteiro)


def _senha(config_email: dict) -> str | None:
    return (ler_credencial(config_email.get("credencial", CREDENCIAL_PADRAO))
            or os.environ.get(VARIAVEL_SENHA))


# =========================================================================== envio
def enviar_email(config_email: dict, resumo: Resumo) -> None:
    mensagem = EmailMessage()
    mensagem["Subject"] = resumo.assunto
    mensagem["From"] = config_email.get("remetente") or config_email.get("usuario")
    mensagem["To"] = ", ".join(config_email["destinatarios"])
    mensagem.set_content(resumo.texto)

    servidor, porta = config_email["servidor"], int(config_email.get("porta", 587))
    seguranca = str(config_email.get("seguranca", "starttls")).strip().lower()
    if seguranca not in SEGURANCAS_EMAIL:  # valor digitado errado não pode cair em texto puro
        raise ValueError(f"seguranca do e-mail inválida: {seguranca!r} "
                         f"(use {', '.join(SEGURANCAS_EMAIL)})")
    if seguranca == SEM_SEGURANCA and config_email.get("usuario"):
        raise ValueError("login com seguranca 'nenhuma' enviaria a senha sem criptografia: "
                         "use starttls/ssl ou um relay interno sem usuário")
    contexto = ssl.create_default_context()
    if seguranca == "ssl":
        conexao = smtplib.SMTP_SSL(servidor, porta, timeout=TEMPO_LIMITE_S, context=contexto)
    else:
        conexao = smtplib.SMTP(servidor, porta, timeout=TEMPO_LIMITE_S)
    with conexao:
        if seguranca == "starttls":
            conexao.starttls(context=contexto)
        if usuario := config_email.get("usuario"):
            senha = _senha(config_email)
            if not senha:
                raise RuntimeError(
                    f"senha do e-mail não encontrada: crie a credencial com "
                    f"cmdkey /generic:{config_email.get('credencial', CREDENCIAL_PADRAO)} "
                    f"/user:{usuario} /pass")
            conexao.login(usuario, senha)
        conexao.send_message(mensagem)


def carga_teams(resumo: Resumo) -> dict:
    """Mensagem com cartão adaptável (aceita pelos fluxos de webhook do Teams)."""
    corpo = [{"type": "TextBlock", "text": resumo.assunto, "weight": "Bolder", "size": "Medium",
              "wrap": True,
              "color": "Attention" if resumo.alertas else "Good"}]
    corpo += [{"type": "TextBlock", "text": linha or " ", "wrap": True, "spacing": "None"}
              for linha in resumo.linhas()]
    return {"type": "message", "text": resumo.assunto, "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive",
        "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard", "version": "1.4", "body": corpo}}]}


def enviar_teams(webhook: str, resumo: Resumo) -> None:
    if not webhook.lower().startswith("https://"):
        raise ValueError("o webhook do Teams precisa começar com https://")
    requisicao = urllib.request.Request(
        webhook, data=json.dumps(carga_teams(resumo)).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requisicao, timeout=TEMPO_LIMITE_S) as resposta:
        if resposta.status >= 300:
            raise RuntimeError(f"Teams respondeu HTTP {resposta.status}")


@dataclass(frozen=True)
class ResultadoEnvio:
    canal: str
    ok: bool
    mensagem: str


def enviar(resumo: Resumo, config: dict | None = None) -> list[ResultadoEnvio]:
    """Envia pelos canais configurados. Sem configuração (ou sem novidade e
    enviar_sem_novidade=false) não envia nada. Cada tentativa vira um evento."""
    config = carregar_config() if config is None else config
    if not config:
        return []
    if not resumo.tem_novidade and not config.get("enviar_sem_novidade", True):
        return []
    canais = []
    if config.get("email"):
        canais.append(("e-mail", lambda: enviar_email(config["email"], resumo)))
    if (config.get("teams") or {}).get("webhook"):
        canais.append(("Teams", lambda: enviar_teams(config["teams"]["webhook"], resumo)))

    resultados = []
    for canal, acao in canais:
        try:
            acao()
            resultados.append(ResultadoEnvio(canal, True, f"resumo enviado por {canal}"))
        except Exception as erro:  # noqa: BLE001 - falha de envio não derruba a tarefa
            resultados.append(ResultadoEnvio(canal, False, f"falha ao enviar por {canal}: {erro}"))
    for r in resultados:
        eventos.registrar(eventos.INFO if r.ok else eventos.ERROR, eventos.NOTIFICACAO,
                          f"{r.mensagem} ({resumo.assunto})", acao="enviar resumo",
                          resultado="enviado" if r.ok else "falhou")
    return resultados
