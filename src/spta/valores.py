"""=================================================================================================
 *  SPTA | valores — saldos e lançamentos dos extratos no banco local (consulta e conferência)
 *  Gravar      → ao processar (historico.concluir_execucao, mesma transação) ou importando uma
 *                pasta já organizada (importar_pasta); chave (SHA-256, conta): o mesmo conteúdo
 *                nunca conta duas vezes e o mais recente substitui
 *  Válidos     → importados, ou ligados a um arquivo movido/copiado e NÃO desfeito
 *  Consultar   → saldos por conta e dia; lançamentos por texto, valor, período, conta
 *  Continuidade→ saldo final de um dia = saldo anterior do dia seguinte com extrato
 *  Obs: valores em Decimal; no SQLite como texto ("-65.62"), sem arredondamento de float.
 *  ============================================================================================ """
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from spta import persistencia
from spta.arquivos import TAMANHO_MAXIMO_EXTRATO, ler_extrato
from spta.bancos import Banco
from spta.dominio import ContaBancaria, Extrato, ItemPlano, Status
from spta.eventos import agora

EXTENSOES_IMPORTACAO = (".txt", ".ret")
LIMITE_PADRAO = 500
_CONCLUIDOS = (Status.MOVIDO.name, Status.COPIADO.name)
_VALIDO = ("(t.execucao_id IS NULL OR EXISTS (SELECT 1 FROM arquivos a "
           "WHERE a.execucao_id = t.execucao_id AND a.ordem = t.ordem "
           f"AND a.status IN {_CONCLUIDOS!r} AND a.desfeito_em IS NULL))")


def _texto(valor: Decimal | None) -> str | None:
    return None if valor is None else str(valor)


def _decimal(texto: str | None) -> Decimal | None:
    if texto is None or texto == "":
        return None
    try:
        return Decimal(texto)
    except InvalidOperation:
        return None


# =========================================================================== gravação
def _gravar_extrato(conexao: sqlite3.Connection, hash_sha256: str, banco: str,
                    extrato: Extrato, contas: Iterable[ContaBancaria], caminho: str,
                    execucao_id: str | None, ordem: int | None) -> int:
    """Grava saldos e lançamentos das ``contas``; devolve quantas contas tinham valores."""
    gravadas = 0
    for conta in contas:
        saldo = extrato.saldo_da_conta(conta)
        lancamentos = extrato.lancamentos_da_conta(conta)
        if saldo is None and not lancamentos:
            continue  # layout sem valores (ex.: texto livre)
        dia = (saldo.data if saldo and saldo.data else extrato.data_referencia).isoformat()
        conexao.execute(
            "INSERT OR REPLACE INTO saldos (hash_sha256, banco, agencia, conta, data, "
            "saldo_anterior, saldo_final, layout, caminho, execucao_id, ordem, gravado_em) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (hash_sha256, banco, conta.agencia, conta.numero, dia,
             _texto(saldo.saldo_anterior if saldo else None),
             _texto(saldo.saldo_final if saldo else None), extrato.layout, caminho,
             execucao_id, ordem, agora()))
        conexao.execute("DELETE FROM lancamentos WHERE hash_sha256 = ? AND conta = ?",
                        (hash_sha256, conta.numero))
        conexao.executemany(
            "INSERT INTO lancamentos (hash_sha256, banco, agencia, conta, data, valor, "
            "descricao, documento, caminho, execucao_id, ordem) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(hash_sha256, banco, conta.agencia, conta.numero,
              (lanc.data or extrato.data_referencia).isoformat(), str(lanc.valor),
              lanc.descricao, lanc.documento, caminho, execucao_id, ordem)
             for lanc in lancamentos])
        gravadas += 1
    return gravadas


def gravar_execucao(conexao: sqlite3.Connection, execucao_id: str,
                    itens: Sequence[ItemPlano]) -> None:
    """Valores dos itens concluídos de uma execução (``itens`` na ordem gravada em arquivos)."""
    linha = conexao.execute("SELECT banco FROM execucoes WHERE id = ?", (execucao_id,)).fetchone()
    banco = linha["banco"] if linha else ""
    for ordem, item in enumerate(itens):
        if item.concluido and item.extrato is not None and item.hash_sha256:
            _gravar_extrato(conexao, item.hash_sha256, banco, item.extrato,
                            item.contas_cobertas, str(item.destino or ""), execucao_id, ordem)


@dataclass(frozen=True)
class ResultadoImportacao:
    arquivos_lidos: int
    reconhecidos: int
    contas_gravadas: int


def importar_pasta(pasta: Path, banco: Banco) -> ResultadoImportacao:
    """Lê os extratos já organizados (.txt e .RET, com subpastas) e grava os valores.
    Não altera nenhum arquivo. Pode ser repetido: o mesmo conteúdo substitui o anterior."""
    lidos = reconhecidos = gravadas = 0
    for caminho in sorted(pasta.rglob("*")):
        if not caminho.is_file() or caminho.suffix.lower() not in EXTENSOES_IMPORTACAO:
            continue
        if caminho.stat().st_size > TAMANHO_MAXIMO_EXTRATO:
            continue
        lidos += 1
        leitura = ler_extrato(caminho)
        extrato = banco.identificar(leitura.conteudo) if leitura.conteudo else None
        if extrato is None or not leitura.sha256:
            continue
        reconhecidos += 1
        with persistencia.conectar() as conexao:
            gravadas += _gravar_extrato(conexao, leitura.sha256, banco.codigo, extrato,
                                        extrato.contas, str(caminho), None, None)
    return ResultadoImportacao(lidos, reconhecidos, gravadas)


# =========================================================================== consulta
@dataclass(frozen=True)
class RegistroSaldo:
    banco: str
    agencia: str
    conta: str
    data: date
    saldo_anterior: Decimal | None
    saldo_final: Decimal | None
    caminho: str


@dataclass(frozen=True)
class RegistroLancamento:
    id: int  # identificador no banco local (FITID do OFX)
    banco: str
    agencia: str
    conta: str
    data: date
    valor: Decimal
    descricao: str
    documento: str
    caminho: str


def _filtros(desde: date | None, ate: date | None, banco: str | None,
             conta: str | None) -> tuple[str, list]:
    condicoes, parametros = [_VALIDO], []
    for sql, valor in (("t.data >= ?", desde and desde.isoformat()),
                       ("t.data <= ?", ate and ate.isoformat()),
                       ("t.banco = ?", banco), ("t.conta = ?", conta)):
        if valor:
            condicoes.append(sql)
            parametros.append(valor)
    return " AND ".join(condicoes), parametros


def consultar_saldos(desde: date | None = None, ate: date | None = None,
                     banco: str | None = None, conta: str | None = None) -> list[RegistroSaldo]:
    """Um registro por conta e dia (o gravado por último, se o dia veio em mais de um arquivo),
    em ordem de banco, conta e data."""
    onde, parametros = _filtros(desde, ate, banco, conta)
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            f"SELECT * FROM saldos t WHERE {onde} ORDER BY t.banco, t.conta, t.data, t.id",
            parametros).fetchall()
    por_dia: dict[tuple[str, str, str], RegistroSaldo] = {}
    for linha in linhas:
        por_dia[(linha["banco"], linha["conta"], linha["data"])] = RegistroSaldo(
            linha["banco"], linha["agencia"], linha["conta"], date.fromisoformat(linha["data"]),
            _decimal(linha["saldo_anterior"]), _decimal(linha["saldo_final"]), linha["caminho"])
    return list(por_dia.values())


def consultar_lancamentos(texto: str = "", valor: Decimal | None = None,
                          desde: date | None = None, ate: date | None = None,
                          banco: str | None = None, conta: str | None = None,
                          limite: int = LIMITE_PADRAO) -> list[RegistroLancamento]:
    """``texto``: parte da descrição ou do documento (sem diferenciar maiúsculas).
    ``valor``: o valor absoluto (65.62 acha débito e crédito de 65,62)."""
    onde, parametros = _filtros(desde, ate, banco, conta)
    if texto.strip():
        onde += " AND (t.descricao LIKE ? OR t.documento LIKE ?)"
        parametros += [f"%{texto.strip()}%"] * 2
    if valor is not None:
        onde += " AND t.valor IN (?, ?)"
        parametros += [str(abs(valor)), str(-abs(valor))]
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            f"SELECT * FROM lancamentos t WHERE {onde} ORDER BY t.data DESC, t.banco, t.conta, "
            f"t.id LIMIT ?", [*parametros, limite]).fetchall()
    return [RegistroLancamento(linha["id"], linha["banco"], linha["agencia"], linha["conta"],
                               date.fromisoformat(linha["data"]), Decimal(linha["valor"]),
                               linha["descricao"], linha["documento"], linha["caminho"])
            for linha in linhas]


# =========================================================================== continuidade
@dataclass(frozen=True)
class Divergencia:
    banco: str
    conta: str
    dia_anterior: date
    saldo_final_anterior: Decimal
    dia: date
    saldo_anterior: Decimal

    @property
    def diferenca(self) -> Decimal:
        return self.saldo_anterior - self.saldo_final_anterior

    def __str__(self) -> str:
        return (f"conta {self.conta} ({self.banco}): saldo final de {self.dia_anterior:%d/%m/%Y} "
                f"= {formatar_valor(self.saldo_final_anterior)}, mas o saldo anterior de "
                f"{self.dia:%d/%m/%Y} = {formatar_valor(self.saldo_anterior)} "
                f"(diferença {formatar_valor(self.diferenca)})")


def conferir_continuidade(desde: date | None = None, ate: date | None = None,
                          banco: str | None = None) -> list[Divergencia]:
    """Compara cada dia com o dia anterior COM extrato da mesma conta. Um extrato faltando no
    meio aparece aqui quando houve movimento nesse dia (o saldo não emenda)."""
    divergencias: list[Divergencia] = []
    anterior: RegistroSaldo | None = None
    for registro in consultar_saldos(desde, ate, banco):
        mesma_conta = anterior is not None and (anterior.banco, anterior.conta) == (
            registro.banco, registro.conta)
        if (mesma_conta and anterior.saldo_final is not None
                and registro.saldo_anterior is not None
                and anterior.saldo_final != registro.saldo_anterior):
            divergencias.append(Divergencia(registro.banco, registro.conta, anterior.data,
                                            anterior.saldo_final, registro.data,
                                            registro.saldo_anterior))
        anterior = registro
    return divergencias


def formatar_valor(valor: Decimal | None) -> str:
    """Decimal('-1234.5') → '-1.234,50' (padrão brasileiro)."""
    if valor is None:
        return "—"
    texto = f"{valor:,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")
