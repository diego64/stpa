"""=================================================================================================
 *  SPTA | eventos — logs detalhados da aplicação, gravados no banco local
 *  registrar(nivel, evento, mensagem, ...) → uma linha na tabela "eventos"
 *  Níveis   → INFO | WARNING | ERROR
 *  Conteúdo → data/hora, nível, processamento, arquivo, ação, resultado e mensagem técnica.
 *             NUNCA o conteúdo dos arquivos; apenas nomes/caminhos e o motivo.
 *  Falhas   → registrar() nunca interrompe a operação principal (um log que não grava
 *             não pode impedir nem desfazer um processamento já feito).
 *  ============================================================================================ """
from __future__ import annotations

import getpass
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from spta import persistencia

INFO, WARNING, ERROR = "INFO", "WARNING", "ERROR"
NIVEIS = (INFO, WARNING, ERROR)
TAMANHO_PAGINA = 100

# Nomes dos eventos (coluna "evento")
APLICACAO_INICIO = "aplicacao_inicio"
ANALISE_INICIO, ANALISE_FIM = "analise_inicio", "analise_fim"
PROCESSAMENTO_INICIO, PROCESSAMENTO_FIM = "processamento_inicio", "processamento_fim"
ARQUIVO_PROCESSADO, ARQUIVO_COPIADO = "arquivo_processado", "arquivo_copiado"
ARQUIVO_IGNORADO, ARQUIVO_DUPLICADO = "arquivo_ignorado", "arquivo_duplicado"
ARQUIVO_BLOQUEADO = "arquivo_bloqueado"
ARQUIVO_RENOMEADO = "arquivo_renomeado"  # renomeação de PDF
ERRO, AVISO = "erro", "aviso"
PROCESSAMENTO_DESFEITO = "processamento_desfeito"
CONFIGURACAO_ALTERADA = "configuracao_alterada"
EXPORTACAO = "exportacao"
MONITOR_DETECCAO = "monitor_deteccao"
MONITOR_ERRO = "monitor_erro"
EXTRATO_FALTANDO = "extrato_faltando"  # verificação de pendências (spta.pendencias)
NOTIFICACAO = "notificacao"  # envio do resumo (spta.notificacao)
SALDO_DIVERGENTE = "saldo_divergente"  # conferência de continuidade (spta.valores)
VALORES_IMPORTADOS = "valores_importados"  # --importar-valores
ARQUIVAMENTO = "arquivamento"  # meses antigos guardados em zip (spta.arquivamento)


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def usuario_atual() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - sem usuário identificável o registro continua
        return ""


def registrar(nivel: str, evento: str, mensagem: str = "", *, execucao_id: str | None = None,
              arquivo: str = "", acao: str = "", resultado: str = "") -> bool:
    """Grava o evento; devolve False (sem lançar exceção) se o banco não estiver disponível."""
    try:
        with persistencia.conectar() as conexao:
            conexao.execute(
                "INSERT INTO eventos (momento, nivel, evento, execucao_id, arquivo, acao, "
                "resultado, mensagem, usuario) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (agora(), nivel, evento, execucao_id, arquivo, acao, resultado, mensagem,
                 usuario_atual()))
        return True
    except Exception as erro:  # noqa: BLE001
        print(f"SPTA: evento não registrado ({evento}): {erro}", file=sys.stderr)
        return False


def registrar_varios(registros: list[dict]) -> bool:
    """Grava vários eventos numa só transação (ex.: um por arquivo processado)."""
    if not registros:
        return True
    momento, usuario = agora(), usuario_atual()
    try:
        with persistencia.conectar() as conexao:
            conexao.executemany(
                "INSERT INTO eventos (momento, nivel, evento, execucao_id, arquivo, acao, "
                "resultado, mensagem, usuario) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(momento, r["nivel"], r["evento"], r.get("execucao_id"), r.get("arquivo", ""),
                  r.get("acao", ""), r.get("resultado", ""), r.get("mensagem", ""), usuario)
                 for r in registros])
        return True
    except Exception as erro:  # noqa: BLE001
        print(f"SPTA: {len(registros)} evento(s) não registrado(s): {erro}", file=sys.stderr)
        return False


# --------------------------------------------------------------------------- consulta
@dataclass(frozen=True)
class FiltroEventos:
    texto: str = ""
    nivel: str = ""              # "" = todos
    inicio: date | None = None   # inclusive
    fim: date | None = None      # inclusive


@dataclass(frozen=True)
class Evento:
    id: int
    momento: datetime
    nivel: str
    evento: str
    execucao_id: str
    arquivo: str
    acao: str
    resultado: str
    mensagem: str
    usuario: str


def _condicoes(filtro: FiltroEventos) -> tuple[str, list]:
    partes, valores = [], []
    if filtro.nivel:
        partes.append("nivel = ?")
        valores.append(filtro.nivel)
    if filtro.inicio:
        partes.append("momento >= ?")
        valores.append(filtro.inicio.isoformat())
    if filtro.fim:
        partes.append("momento < ?")
        valores.append((filtro.fim + timedelta(days=1)).isoformat())
    if termo := filtro.texto.strip():
        partes.append("(evento LIKE ? OR arquivo LIKE ? OR mensagem LIKE ? OR acao LIKE ? "
                      "OR resultado LIKE ? OR IFNULL(execucao_id, '') LIKE ?)")
        valores.extend([f"%{termo}%"] * 6)
    return (" WHERE " + " AND ".join(partes)) if partes else "", valores


def buscar(filtro: FiltroEventos = FiltroEventos(), pagina: int = 0,
           tamanho: int = TAMANHO_PAGINA) -> tuple[list[Evento], int]:
    """(eventos da página, total que atende ao filtro), do mais recente para o mais antigo."""
    onde, valores = _condicoes(filtro)
    with persistencia.conectar() as conexao:
        total = conexao.execute(f"SELECT count(*) FROM eventos{onde}", valores).fetchone()[0]
        linhas = conexao.execute(
            f"SELECT * FROM eventos{onde} ORDER BY momento DESC, id DESC LIMIT ? OFFSET ?",
            [*valores, tamanho, pagina * tamanho]).fetchall()
    return [Evento(id=r["id"], momento=datetime.fromisoformat(r["momento"]), nivel=r["nivel"],
                   evento=r["evento"], execucao_id=r["execucao_id"] or "", arquivo=r["arquivo"],
                   acao=r["acao"], resultado=r["resultado"], mensagem=r["mensagem"],
                   usuario=r["usuario"]) for r in linhas], total
