"""=================================================================================================
 *  SPTA | Leitor CNAB240 — Extrato para Conciliação Bancária (BB, banco 001)
 *  Posições (1-based) usadas:
 *      Header arquivo (tipo 0): 053-057 agência | 058 DV | 059-070 conta | 071 DV
 *                               144-151 data de geração (DDMMAAAA)
 *      Header lote   (tipo 1): mesmas posições de agência/conta | 143-150 data saldo inicial
 *      Detalhe seg. E(tipo 3): 143-150 data do lançamento
 *      Trailer lote  (tipo 5): 143-150 data saldo final
 *      Valores (FEBRABAN)    : 151-168 valor (2 decimais) | 169 D/C — saldo inicial no header
 *                              do lote, saldo final no trailer do lote, lançamento no seg. E
 *                              (177-201 histórico | 202-240 documento)
 *  Data de referência → data do saldo inicial do lote
 *  Movimento          → conta cujo lote não tem nenhum detalhe segmento E = sem movimento
 *  ler_do_banco       → mesma leitura para outro banco (código COMPE), para bancos FEBRABAN
 *  ============================================================================================ """
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from spta.dominio import ContaBancaria, Extrato, Lancamento, SaldoConta
from spta.formatacao import data_ddmmaaaa, data_mais_frequente, formatar_agencia, formatar_conta
from spta.leitores._comum import (
    AVISO_VARIOS_DIAS,
    adicionar_sem_repetir,
    aviso_varias_contas,
    sem_movimento,
    valor_em_centavos,
)

LAYOUT = "CNAB240"
TAMANHO_HEADER = 240
TAMANHO_MINIMO_REGISTRO = 150
CODIGO_BANCO = "001"

BANCO = slice(0, 3)
LOTE = slice(3, 7)
TIPO_REGISTRO = 7
SEGMENTO = 13
AGENCIA, DV_AGENCIA = slice(52, 57), 57
CONTA, DV_CONTA = slice(58, 70), 70
DATA_REGISTRO = slice(142, 150)
DATA_GERACAO_HEADER = slice(143, 151)

TIPO_HEADER_LOTE, TIPO_DETALHE, TIPO_TRAILER_LOTE = "1", "3", "5"
SEGMENTO_EXTRATO = "E"
VALOR = slice(150, 168)       # 151-168: saldo (header/trailer do lote) ou lançamento (seg. E)
SINAL = 168                   # 169: D = débito/devedor, C = crédito/credor
HISTORICO = slice(176, 201)   # 177-201: descrição do lançamento (seg. E)
DOCUMENTO = slice(201, 240)   # 202-240: número do documento (seg. E)


@dataclass
class _Coleta:
    contas: list[ContaBancaria] = field(default_factory=list)
    datas_saldo_inicial: list[date] = field(default_factory=list)
    datas_lancamento: list[date] = field(default_factory=list)
    datas_saldo_final: list[date] = field(default_factory=list)
    conta_do_lote: dict[str, ContaBancaria] = field(default_factory=dict)
    com_movimento: set[ContaBancaria] = field(default_factory=set)
    saldo_inicial: dict[ContaBancaria, Decimal] = field(default_factory=dict)
    saldo_final: dict[ContaBancaria, tuple[Decimal, date | None]] = field(default_factory=dict)
    lancamentos: list[Lancamento] = field(default_factory=list)

    def saldos(self) -> tuple[SaldoConta, ...]:
        return tuple(SaldoConta(conta, self.saldo_inicial.get(conta),
                                *self.saldo_final.get(conta, (None, None)))
                     for conta in self.contas
                     if conta in self.saldo_inicial or conta in self.saldo_final)


def _valor(linha: str) -> Decimal | None:
    return valor_em_centavos(linha[VALOR], negativo=linha[SINAL:SINAL + 1] == "D")


LeitorDeConta = Callable[[str], ContaBancaria | None]


def eh_header_do_banco(linha: str, codigo_banco: str) -> bool:
    return (len(linha) >= TAMANHO_HEADER and linha[BANCO] == codigo_banco
            and linha[LOTE] == "0000" and linha[TIPO_REGISTRO] == "0")


def conta_padrao_febraban(linha: str) -> ContaBancaria | None:
    agencia = formatar_agencia(linha[AGENCIA], linha[DV_AGENCIA])
    conta = formatar_conta(linha[CONTA], linha[DV_CONTA])
    return ContaBancaria(agencia, conta) if agencia and conta else None


def _coletar(linhas: list[str], codigo_banco: str, ler_conta: LeitorDeConta) -> _Coleta:
    coleta = _Coleta()
    for linha in linhas:
        if len(linha) < TAMANHO_MINIMO_REGISTRO or linha[BANCO] != codigo_banco:
            continue
        tipo, data = linha[TIPO_REGISTRO], data_ddmmaaaa(linha[DATA_REGISTRO])
        if tipo == TIPO_HEADER_LOTE:
            if conta := ler_conta(linha):
                adicionar_sem_repetir(coleta.contas, conta)
                coleta.conta_do_lote[linha[LOTE]] = conta
                if (valor := _valor(linha)) is not None:
                    coleta.saldo_inicial[conta] = valor
            if data:
                coleta.datas_saldo_inicial.append(data)
        elif tipo == TIPO_DETALHE and linha[SEGMENTO] == SEGMENTO_EXTRATO:
            if conta := coleta.conta_do_lote.get(linha[LOTE]):
                coleta.com_movimento.add(conta)
                if (valor := _valor(linha)) is not None and linha[SINAL:SINAL + 1] in ("C", "D"):
                    coleta.lancamentos.append(Lancamento(conta, data, valor,
                                                         linha[HISTORICO].strip(),
                                                         linha[DOCUMENTO].strip()))
            if data:
                coleta.datas_lancamento.append(data)
        elif tipo == TIPO_TRAILER_LOTE:
            conta = coleta.conta_do_lote.get(linha[LOTE])
            if conta and (valor := _valor(linha)) is not None:
                coleta.saldo_final[conta] = (valor, data)
            if data:
                coleta.datas_saldo_final.append(data)
    return coleta


def _data_referencia(coleta: _Coleta, header: str) -> tuple[date | None, list[str]]:
    """Prioridade: saldo inicial do lote > lançamentos > saldo final > geração."""
    if coleta.datas_saldo_inicial:
        return coleta.datas_saldo_inicial[0], []
    if coleta.datas_lancamento:
        return data_mais_frequente(coleta.datas_lancamento), []
    if coleta.datas_saldo_final:
        return coleta.datas_saldo_final[0], []
    data_geracao = data_ddmmaaaa(header[DATA_GERACAO_HEADER])
    return data_geracao, ["data obtida da geração do arquivo"]


def ler_do_banco(conteudo: str, codigo_banco: str, layout: str = LAYOUT,
                 ler_conta: LeitorDeConta = conta_padrao_febraban) -> Extrato | None:
    """Leitura CNAB240 de extrato (padrão FEBRABAN) para o banco ``codigo_banco``."""
    linhas = conteudo.splitlines()
    if not linhas or not eh_header_do_banco(linhas[0], codigo_banco):
        return None
    header = linhas[0]

    coleta = _coletar(linhas[1:], codigo_banco, ler_conta)
    if not coleta.contas:
        conta_header = ler_conta(header)
        if conta_header is None:
            return None
        coleta.contas.append(conta_header)
        if coleta.datas_lancamento:  # detalhes sem header de lote: conta do arquivo
            coleta.com_movimento.add(conta_header)

    data, avisos_data = _data_referencia(coleta, header)
    if data is None:
        return None

    avisos = aviso_varias_contas(coleta.contas) + avisos_data
    if len(set(coleta.datas_saldo_inicial)) > 1:
        avisos.append(AVISO_VARIOS_DIAS)
    return Extrato(layout, tuple(coleta.contas), data, tuple(avisos),
                   sem_movimento(coleta.contas, coleta.com_movimento),
                   coleta.saldos(), tuple(coleta.lancamentos))


def ler(conteudo: str) -> Extrato | None:
    """Extrato CNAB240 do Banco do Brasil."""
    return ler_do_banco(conteudo, CODIGO_BANCO)
