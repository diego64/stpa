"""=================================================================================================
 *  SPTA | historico — histórico persistente dos processamentos (banco local SQLite)
 *  Execução → um clique em Processar: ID único, data/hora, usuário, estação, banco, pastas,
 *             contadores, situação e logs CSV gerados
 *  Arquivo  → cada item do plano COMO REALMENTE TERMINOU (status depois do executor):
 *             origem, destino, layout, agência/conta, ação, avisos, erro e SHA-256
 *  Ordem    → a execução é gravada ANTES de mexer nos arquivos (EM_ANDAMENTO); os arquivos e
 *             a situação final DEPOIS. Se o SPTA cair no meio, a execução fica registrada como
 *             interrompida em vez de sumir.
 *  Status   → os nomes do enum Status (MOVIDO, COPIADO, IGNORADO, ERRO, PRONTO, BLOQUEADO)
 *             e DESFEITO (arquivo devolvido ao caminho original por spta.desfazer)
 *  Desfazer → vira uma NOVA execução (tipo DESFAZER, execucao_origem = a desfeita); os
 *             registros originais ganham desfeito_em/desfeito_por e nunca são apagados
 *  Processo → BANCARIO (extratos .RET) ou PDF (renomeação de PDF por spta.renomeacao); o
 *             arquivo de PDF guarda empresa, contrato, medição e nota fiscal
 *  ============================================================================================ """
from __future__ import annotations

import platform
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from spta import __version__, persistencia, valores
from spta.dominio import ItemPlano, Status
from spta.eventos import agora, usuario_atual

TAMANHO_PAGINA = 50
SEPARADOR_AVISOS = " | "
SEPARADOR_RAIZES = "\n"
SEPARADOR_CONTAS = ", "  # coluna contas_cobertas

# Situação da execução
EM_ANDAMENTO, CONCLUIDA, COM_ERROS, FALHOU = "EM_ANDAMENTO", "CONCLUIDA", "COM_ERROS", "FALHOU"
ROTULOS_SITUACAO = {EM_ANDAMENTO: "Interrompida", CONCLUIDA: "Concluída",
                    COM_ERROS: "Concluída com erros", FALHOU: "Falhou"}

# Tipo de execução
PROCESSAMENTO, DESFAZER = "PROCESSAMENTO", "DESFAZER"
ROTULOS_TIPO = {PROCESSAMENTO: "Processamento", DESFAZER: "Desfazer"}

# Processo (qual funcionalidade gerou a execução)
PROCESSO_BANCARIO, PROCESSO_PDF, PROCESSO_ARQUIVO = "BANCARIO", "PDF", "ARQUIVO"
ROTULOS_PROCESSO = {PROCESSO_BANCARIO: "Arquivos bancários", PROCESSO_PDF: "Renomear PDF",
                    PROCESSO_ARQUIVO: "Arquivamento"}

# Status de arquivo (nomes do enum Status + DESFEITO)
DESFEITO = "DESFEITO"
ARQUIVADO = "ARQUIVADO"  # guardado num zip (fora de STATUS_CONCLUIDOS: não é "já processado")
ROTULOS_STATUS = {Status.MOVIDO.name: "Processado", Status.COPIADO.name: "Copiado",
                  Status.IGNORADO.name: "Ignorado", Status.ERRO.name: "Erro",
                  Status.PRONTO.name: "Não executado", Status.BLOQUEADO.name: "Bloqueado",
                  DESFEITO: "Desfeito", ARQUIVADO: "Arquivado"}
STATUS_CONCLUIDOS = (Status.MOVIDO.name, Status.COPIADO.name)

# Ação planejada para o arquivo
ACAO_MOVER, ACAO_COPIAR, ACAO_NENHUMA = "mover", "copiar", "nenhuma"
ACAO_DESFAZER = "desfazer"
ACAO_ARQUIVAR = "arquivar"  # desfeita extraindo do zip de volta ao caminho original
ACAO_RENOMEAR = "renomear"  # desfeita como "mover de volta" (mesma pasta, nome original)
LAYOUT_PDF = "PDF"


def novo_id() -> str:
    """Ex.: 20261203-144512-9F3A21C7 (ordenável pela data e único)."""
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8].upper()}"


def estacao_atual() -> str:
    return platform.node()


# =========================================================================== gravação
@dataclass(frozen=True)
class ItemExecutado:
    """Um item do plano já executado, com o que só se sabe antes de mexer no disco."""

    raiz: Path
    item: ItemPlano
    acao: str
    tamanho: int | None = None


def iniciar_execucao(execucao_id: str, banco_codigo: str, banco_nome: str,
                     raizes: Iterable[Path], tipo: str = PROCESSAMENTO,
                     execucao_origem: str | None = None, regra_nomenclatura: str = "",
                     processo: str = PROCESSO_BANCARIO) -> None:
    with persistencia.conectar() as conexao:
        conexao.execute(
            "INSERT INTO execucoes (id, tipo, iniciada_em, usuario, estacao, banco, banco_nome, "
            "raizes, situacao, versao_app, execucao_origem, regra_nomenclatura, processo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (execucao_id, tipo, agora(), usuario_atual(), estacao_atual(), banco_codigo,
             banco_nome, SEPARADOR_RAIZES.join(map(str, raizes)), EM_ANDAMENTO, __version__,
             execucao_origem, regra_nomenclatura, processo))


def _linha_arquivo(execucao_id: str, ordem: int, registro: ItemExecutado) -> tuple:
    item = registro.item
    conta = item.conta
    return (execucao_id, ordem, str(registro.raiz), item.origem.name, str(item.origem),
            item.destino.name if item.destino else "", str(item.destino or ""), item.layout,
            conta.agencia if conta else "", conta.numero if conta else "", item.status.name,
            registro.acao, SEPARADOR_AVISOS.join(item.avisos),
            item.detalhe if item.com_erro or item.bloqueado else "", item.hash_sha256,
            registro.tamanho,
            int(bool(item.duplicidade)),
            item.data_conteudo.isoformat() if item.data_conteudo else "",
            SEPARADOR_CONTAS.join(c.numero for c in item.contas_cobertas))


def concluir_execucao(execucao_id: str, registros: Sequence[ItemExecutado],
                      logs_csv: Iterable[Path], com_aviso: int) -> str:
    """Grava os arquivos e a situação final; devolve a situação."""
    itens = [r.item for r in registros]
    contagem = {status: sum(1 for i in itens if i.status is status) for status in Status}
    situacao = COM_ERROS if contagem[Status.ERRO] or contagem[Status.BLOQUEADO] else CONCLUIDA
    with persistencia.conectar() as conexao:
        conexao.executemany(
            "INSERT INTO arquivos (execucao_id, ordem, raiz, nome_original, caminho_original, "
            "nome_final, caminho_final, layout, agencia, conta, status, acao, avisos, erro, "
            "hash_sha256, tamanho, duplicado, data_conteudo, contas_cobertas) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [_linha_arquivo(execucao_id, ordem, r) for ordem, r in enumerate(registros)])
        # saldos e lançamentos dos itens concluídos, na mesma transação do histórico; uma falha
        # aqui desfaz SÓ os valores (savepoint): o histórico dos arquivos movidos é gravado
        conexao.execute("SAVEPOINT valores")
        try:
            valores.gravar_execucao(conexao, execucao_id, itens)
        except Exception as erro:  # noqa: BLE001
            conexao.execute("ROLLBACK TO valores")
            falha_valores = f"valores dos extratos não gravados: {erro}"
        else:
            falha_valores = ""
        conexao.execute("RELEASE valores")
        conexao.execute(
            "UPDATE execucoes SET concluida_em = ?, situacao = ?, total = ?, processados = ?, "
            "copiados = ?, ignorados = ?, erros = ?, com_aviso = ?, duplicados = ?, "
            "logs_csv = ?, bloqueados = ? WHERE id = ?",
            (agora(), situacao, len(itens), contagem[Status.MOVIDO], contagem[Status.COPIADO],
             contagem[Status.IGNORADO], contagem[Status.ERRO], com_aviso,
             sum(1 for i in itens if i.duplicidade),
             SEPARADOR_RAIZES.join(map(str, logs_csv)), contagem[Status.BLOQUEADO],
             execucao_id))
    if falha_valores:  # depois do commit: o evento abre outra conexão
        from spta import eventos

        eventos.registrar(eventos.WARNING, eventos.AVISO, falha_valores,
                          execucao_id=execucao_id, acao="gravar valores")
    return situacao


@dataclass(frozen=True)
class ArquivoDesfeito:
    """Resultado de devolver um arquivo processado ao caminho original."""

    registro: RegistroArquivo   # o registro da execução que está sendo desfeita
    sucesso: bool
    erro: str = ""


def concluir_desfazer(execucao_id: str, origem_id: str,
                      resultados: Sequence[ArquivoDesfeito]) -> str:
    """Grava os arquivos do "desfazer" e marca os registros originais que voltaram."""
    momento = agora()
    erros = sum(1 for r in resultados if not r.sucesso)
    situacao = COM_ERROS if erros else CONCLUIDA
    with persistencia.conectar() as conexao:
        conexao.executemany(
            "INSERT INTO arquivos (execucao_id, ordem, raiz, nome_original, caminho_original, "
            "nome_final, caminho_final, layout, agencia, conta, status, acao, avisos, erro, "
            "hash_sha256, tamanho, empresa, contrato, medicao, nota_fiscal) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(execucao_id, ordem, r.registro.raiz, r.registro.nome_final,
              r.registro.caminho_final, r.registro.nome_original, r.registro.caminho_original,
              r.registro.layout, r.registro.agencia, r.registro.conta,
              DESFEITO if r.sucesso else Status.ERRO.name, ACAO_DESFAZER,
              f"desfaz {origem_id}", r.erro, r.registro.hash_sha256 or None,
              r.registro.tamanho, r.registro.empresa, r.registro.contrato, r.registro.medicao,
              r.registro.nota_fiscal) for ordem, r in enumerate(resultados)])
        conexao.executemany(
            "UPDATE arquivos SET desfeito_em = ?, desfeito_por = ? WHERE id = ?",
            [(momento, execucao_id, r.registro.id) for r in resultados if r.sucesso])
        conexao.execute(
            "UPDATE execucoes SET concluida_em = ?, situacao = ?, total = ?, processados = ?, "
            "erros = ? WHERE id = ?",
            (momento, situacao, len(resultados), len(resultados) - erros, erros, execucao_id))
    return situacao


@dataclass(frozen=True)
class PdfRenomeado:
    """Um PDF da renomeação como REALMENTE terminou (status = nome do enum Status)."""

    origem: Path
    destino: Path | None
    status: str
    empresa: str = ""
    contrato: str = ""
    medicao: str = ""
    nota_fiscal: str = ""
    avisos: tuple[str, ...] = ()
    erro: str = ""
    hash_sha256: str | None = None
    tamanho: int | None = None
    duplicado: bool = False


def concluir_renomeacao(execucao_id: str, registros: Sequence[PdfRenomeado]) -> str:
    """Grava os PDFs e a situação final da execução de renomeação; devolve a situação."""
    contagem = Counter(r.status for r in registros)
    erros = contagem[Status.ERRO.name]
    bloqueados = contagem[Status.BLOQUEADO.name]
    situacao = COM_ERROS if erros or bloqueados else CONCLUIDA
    with persistencia.conectar() as conexao:
        conexao.executemany(
            "INSERT INTO arquivos (execucao_id, ordem, raiz, nome_original, caminho_original, "
            "nome_final, caminho_final, layout, status, acao, avisos, erro, hash_sha256, "
            "tamanho, duplicado, empresa, contrato, medicao, nota_fiscal) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(execucao_id, ordem, str(r.origem.parent), r.origem.name, str(r.origem),
              r.destino.name if r.destino else "", str(r.destino or ""), LAYOUT_PDF, r.status,
              ACAO_RENOMEAR if r.status == Status.MOVIDO.name else ACAO_NENHUMA,
              SEPARADOR_AVISOS.join(r.avisos), r.erro, r.hash_sha256, r.tamanho,
              int(r.duplicado), r.empresa, r.contrato, r.medicao, r.nota_fiscal)
             for ordem, r in enumerate(registros)])
        conexao.execute(
            "UPDATE execucoes SET concluida_em = ?, situacao = ?, total = ?, processados = ?, "
            "ignorados = ?, erros = ?, com_aviso = ?, duplicados = ?, bloqueados = ? "
            "WHERE id = ?",
            (agora(), situacao, len(registros), contagem[Status.MOVIDO.name],
             contagem[Status.IGNORADO.name], erros,
             sum(1 for r in registros if r.status == Status.MOVIDO.name and r.avisos),
             sum(1 for r in registros if r.duplicado), bloqueados, execucao_id))
    return situacao


def marcar_falha(execucao_id: str) -> None:
    with persistencia.conectar() as conexao:
        conexao.execute("UPDATE execucoes SET concluida_em = ?, situacao = ? WHERE id = ?",
                        (agora(), FALHOU, execucao_id))


# =========================================================================== consulta
@dataclass(frozen=True)
class Execucao:
    id: str
    tipo: str
    iniciada_em: datetime
    concluida_em: datetime | None
    usuario: str
    estacao: str
    banco: str
    banco_nome: str
    raizes: tuple[str, ...]
    situacao: str
    total: int
    processados: int
    copiados: int
    ignorados: int
    erros: int
    com_aviso: int
    duplicados: int
    logs_csv: tuple[str, ...]
    versao_app: str
    bloqueados: int = 0
    execucao_origem: str = ""
    desfeitos: int = 0          # arquivos desta execução que já foram desfeitos
    regra_nomenclatura: str = ""  # regra que gerou os nomes ("" = anterior à fase 3)
    processo: str = PROCESSO_BANCARIO

    @property
    def rotulo_tipo(self) -> str:
        return ROTULOS_TIPO.get(self.tipo, self.tipo)

    @property
    def rotulo_processo(self) -> str:
        return ROTULOS_PROCESSO.get(self.processo, self.processo)

    @property
    def rotulo_situacao(self) -> str:
        rotulo = ROTULOS_SITUACAO.get(self.situacao, self.situacao)
        if self.tipo == DESFAZER and self.execucao_origem:
            return f"{rotulo} (desfez {self.execucao_origem})"
        if self.desfeitos:
            parcial = self.desfeitos < self.processados + self.copiados
            return f"{rotulo} · desfeita{' em parte' if parcial else ''}"
        return rotulo


@dataclass(frozen=True)
class RegistroArquivo:
    id: int
    execucao_id: str
    raiz: str
    nome_original: str
    caminho_original: str
    nome_final: str
    caminho_final: str
    layout: str
    agencia: str
    conta: str
    status: str
    acao: str
    avisos: tuple[str, ...]
    erro: str
    hash_sha256: str
    tamanho: int | None
    duplicado: bool
    desfeito_em: str
    # da execução, para exibir sem outra consulta
    processado_em: datetime | None = None
    banco_nome: str = ""
    # renomeação de PDF ("" nos extratos bancários)
    empresa: str = ""
    contrato: str = ""
    medicao: str = ""
    nota_fiscal: str = ""

    @property
    def rotulo_status(self) -> str:
        if self.layout == LAYOUT_PDF and self.status == Status.MOVIDO.name:
            return "Renomeado"
        return ROTULOS_STATUS.get(self.status, self.status)


def _data(texto: str | None) -> datetime | None:
    return datetime.fromisoformat(texto) if texto else None


def _execucao(linha) -> Execucao:
    return Execucao(
        id=linha["id"], tipo=linha["tipo"],
        iniciada_em=datetime.fromisoformat(linha["iniciada_em"]),
        concluida_em=_data(linha["concluida_em"]), usuario=linha["usuario"],
        estacao=linha["estacao"], banco=linha["banco"], banco_nome=linha["banco_nome"],
        raizes=tuple(r for r in linha["raizes"].split(SEPARADOR_RAIZES) if r),
        situacao=linha["situacao"], total=linha["total"], processados=linha["processados"],
        copiados=linha["copiados"], ignorados=linha["ignorados"], erros=linha["erros"],
        com_aviso=linha["com_aviso"], duplicados=linha["duplicados"],
        logs_csv=tuple(r for r in linha["logs_csv"].split(SEPARADOR_RAIZES) if r),
        versao_app=linha["versao_app"], bloqueados=linha["bloqueados"],
        execucao_origem=linha["execucao_origem"] or "", desfeitos=linha["desfeitos"],
        regra_nomenclatura=linha["regra_nomenclatura"], processo=linha["processo"])


_COLUNAS_EXECUCAO = ("e.*, (SELECT count(*) FROM arquivos d WHERE d.execucao_id = e.id "
                     "AND d.desfeito_em IS NOT NULL) AS desfeitos")


def _arquivo(linha) -> RegistroArquivo:
    chaves = linha.keys()
    return RegistroArquivo(
        id=linha["id"], execucao_id=linha["execucao_id"], raiz=linha["raiz"],
        nome_original=linha["nome_original"], caminho_original=linha["caminho_original"],
        nome_final=linha["nome_final"], caminho_final=linha["caminho_final"],
        layout=linha["layout"], agencia=linha["agencia"], conta=linha["conta"],
        status=linha["status"], acao=linha["acao"],
        avisos=tuple(a for a in linha["avisos"].split(SEPARADOR_AVISOS) if a),
        erro=linha["erro"], hash_sha256=linha["hash_sha256"] or "", tamanho=linha["tamanho"],
        duplicado=bool(linha["duplicado"]), desfeito_em=linha["desfeito_em"] or "",
        processado_em=_data(linha["iniciada_em"]) if "iniciada_em" in chaves else None,
        banco_nome=linha["banco_nome"] if "banco_nome" in chaves else "",
        empresa=linha["empresa"], contrato=linha["contrato"], medicao=linha["medicao"],
        nota_fiscal=linha["nota_fiscal"])


@dataclass(frozen=True)
class FiltroHistorico:
    texto: str = ""
    inicio: date | None = None   # inclusive
    fim: date | None = None      # inclusive
    banco: str = ""              # código do banco; "" = todos
    layout: str = ""             # "" = todos
    status: str = ""             # nome do status do arquivo; "" = todos
    processo: str = ""           # PROCESSO_BANCARIO | PROCESSO_PDF; "" = todos


def _condicoes(filtro: FiltroHistorico) -> tuple[str, list]:
    partes, valores = [], []
    if filtro.processo:
        partes.append("e.processo = ?")
        valores.append(filtro.processo)
    if filtro.inicio:
        partes.append("e.iniciada_em >= ?")
        valores.append(filtro.inicio.isoformat())
    if filtro.fim:
        partes.append("e.iniciada_em < ?")
        valores.append((filtro.fim + timedelta(days=1)).isoformat())
    if filtro.banco:
        partes.append("e.banco = ?")
        valores.append(filtro.banco)
    if filtro.layout or filtro.status:
        sub, sub_valores = ["a.execucao_id = e.id"], []
        if filtro.layout:
            sub.append("a.layout = ?")
            sub_valores.append(filtro.layout)
        if filtro.status:
            sub.append("a.status = ?")
            sub_valores.append(filtro.status)
        partes.append(f"EXISTS (SELECT 1 FROM arquivos a WHERE {' AND '.join(sub)})")
        valores.extend(sub_valores)
    if termo := filtro.texto.strip():
        like = f"%{termo}%"
        partes.append(
            "(e.id LIKE ? OR e.usuario LIKE ? OR e.estacao LIKE ? OR e.raizes LIKE ? OR EXISTS "
            "(SELECT 1 FROM arquivos a WHERE a.execucao_id = e.id AND (a.nome_original LIKE ? "
            "OR a.caminho_original LIKE ? OR a.nome_final LIKE ? OR a.caminho_final LIKE ? "
            "OR a.conta LIKE ? OR a.hash_sha256 LIKE ? OR a.empresa LIKE ? "
            "OR a.contrato LIKE ? OR a.nota_fiscal LIKE ?)))")
        valores.extend([like] * 13)
    return (" WHERE " + " AND ".join(partes)) if partes else "", valores


def buscar_execucoes(filtro: FiltroHistorico = FiltroHistorico(), pagina: int = 0,
                     tamanho: int = TAMANHO_PAGINA) -> tuple[list[Execucao], int]:
    """(execuções da página, total que atende ao filtro), da mais recente para a mais antiga."""
    onde, valores = _condicoes(filtro)
    with persistencia.conectar() as conexao:
        total = conexao.execute(f"SELECT count(*) FROM execucoes e{onde}", valores).fetchone()[0]
        linhas = conexao.execute(
            f"SELECT {_COLUNAS_EXECUCAO} FROM execucoes e{onde} "
            f"ORDER BY e.iniciada_em DESC, e.rowid DESC "
            f"LIMIT ? OFFSET ?", [*valores, tamanho, pagina * tamanho]).fetchall()
    return [_execucao(linha) for linha in linhas], total


def obter_execucao(execucao_id: str) -> Execucao | None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute(f"SELECT {_COLUNAS_EXECUCAO} FROM execucoes e WHERE e.id = ?",
                                (execucao_id,)).fetchone()
    return _execucao(linha) if linha else None


def arquivos_da_execucao(execucao_id: str) -> list[RegistroArquivo]:
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT a.*, e.iniciada_em, e.banco_nome FROM arquivos a "
            "JOIN execucoes e ON e.id = a.execucao_id WHERE a.execucao_id = ? ORDER BY a.ordem",
            (execucao_id,)).fetchall()
    return [_arquivo(linha) for linha in linhas]


def opcoes_de_filtro() -> tuple[list[str], list[str]]:
    """(bancos, layouts) que aparecem no histórico, para preencher os filtros."""
    with persistencia.conectar() as conexao:
        bancos = [r[0] for r in conexao.execute(
            "SELECT DISTINCT banco FROM execucoes WHERE banco <> '' ORDER BY banco")]
        layouts = [r[0] for r in conexao.execute(
            "SELECT DISTINCT layout FROM arquivos WHERE layout NOT IN ('', '-') ORDER BY layout")]
    return bancos, layouts


TAMANHO_LOTE_CONSULTA = 500  # limite seguro de parâmetros por consulta no SQLite


def empresas_e_contratos(limite: int = 3000) -> list[tuple[str, str]]:
    """(empresa, contrato) dos PDFs já registrados, do mais recente para o mais antigo
    (sugestões do autocompletar na tela Renomear PDF)."""
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT empresa, contrato FROM arquivos WHERE empresa <> '' "
            "ORDER BY rowid DESC LIMIT ?", (limite,)).fetchall()
    return [(empresa or "", contrato or "") for empresa, contrato in linhas]


def processamentos_anteriores(hashes: Iterable[str]) -> dict[str, RegistroArquivo]:
    """Para cada SHA-256, o processamento CONCLUÍDO mais recente com o mesmo conteúdo
    (movido ou copiado e não desfeito). Hashes nunca processados ficam de fora."""
    pendentes = sorted({h for h in hashes if h})
    encontrados: dict[str, RegistroArquivo] = {}
    with persistencia.conectar() as conexao:
        for inicio in range(0, len(pendentes), TAMANHO_LOTE_CONSULTA):
            lote = pendentes[inicio:inicio + TAMANHO_LOTE_CONSULTA]
            marcadores = ", ".join("?" * len(lote))
            for linha in conexao.execute(
                    f"SELECT a.*, e.iniciada_em, e.banco_nome FROM arquivos a "
                    f"JOIN execucoes e ON e.id = a.execucao_id "
                    f"WHERE a.hash_sha256 IN ({marcadores}) AND a.status IN (?, ?) "
                    f"AND a.desfeito_em IS NULL "
                    f"ORDER BY e.iniciada_em DESC, e.rowid DESC, a.id DESC",
                    [*lote, *STATUS_CONCLUIDOS]):
                encontrados.setdefault(linha["hash_sha256"], _arquivo(linha))
    return encontrados
