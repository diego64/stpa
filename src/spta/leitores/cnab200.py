"""=================================================================================================
 *  SPTA | Leitor CNAB200 — Extrato Eletrônico BB (arquivos DEBnnn....RET, 200 posições)
 *  Posições (1-based) usadas:
 *      Header  (tipo 0): contém "EXTRATO" e "BANCO DO BRASIL", seguido da data (DDMMAA)
 *      Detalhe (tipo 1): 018-021 agência | 023-040 conta | 041 DV conta
 *                        042 natureza: 0 = saldo anterior, 1 = lançamento, 2 = saldo final
 *                        081-086 data (DDMMAA)
 *                        087-104 valor (2 decimais) | 105 sinal do saldo (C/D, naturezas 0 e 2)
 *                        043-045 categoria do lançamento: 1xx = débito, 2xx = crédito
 *                        050-074 histórico | 075-080 documento
 *  Valores → conferidos nos arquivos reais: saldo anterior + lançamentos = saldo final
 *      Trailer (tipo 9)
 *  Data de referência → data do saldo final (dia do movimento)
 *  Movimento          → conta sem nenhum detalhe de natureza 1 (lançamento) = sem movimento
 *  Obs: um arquivo pode trazer várias contas (um bloco saldo anterior/final por conta).
 *  ============================================================================================ """
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from spta.dominio import ContaBancaria, Extrato, Lancamento, SaldoConta
from spta.formatacao import data_ddmmaa, data_mais_frequente, formatar_conta
from spta.leitores._comum import (
    AVISO_VARIOS_DIAS,
    adicionar_sem_repetir,
    aviso_varias_contas,
    sem_movimento,
    valor_em_centavos,
)

LAYOUT = "CNAB200"
MARCA_EXTRATO = "EXTRATO"
MARCA_BANCO = "BANCO DO BRASIL"
INICIO_HEADER_COM_MARCA = 40
TAMANHO_DATA_CURTA = 6

TIPO_REGISTRO = 0
TIPO_HEADER, TIPO_DETALHE = "0", "1"
AGENCIA = slice(17, 21)
CONTA, DV_CONTA = slice(22, 40), 40
NATUREZA = 41
DATA = slice(80, 86)
TAMANHO_MINIMO_DETALHE = DATA.stop

NATUREZA_LANCAMENTO, NATUREZA_SALDO_FINAL = "1", "2"


NATUREZA_SALDO_ANTERIOR = "0"
VALOR = slice(86, 104)        # 087-104, 2 decimais implícitos
SINAL_SALDO = 104             # 105: C = credor, D = devedor (só nos saldos)
CATEGORIA = slice(42, 45)     # 043-045: 1xx = débito, 2xx = crédito (lançamentos)
HISTORICO = slice(49, 74)     # 050-074: descrição do lançamento
DOCUMENTO = slice(74, 80)     # 075-080
CATEGORIA_DEBITO, CATEGORIA_CREDITO = "1", "2"


@dataclass
class _Coleta:
    contas: list[ContaBancaria] = field(default_factory=list)
    datas_saldo_final: list[date] = field(default_factory=list)
    datas_lancamento: list[date] = field(default_factory=list)
    com_movimento: set[ContaBancaria] = field(default_factory=set)
    saldo_anterior: dict[ContaBancaria, Decimal] = field(default_factory=dict)
    saldo_final: dict[ContaBancaria, tuple[Decimal, date | None]] = field(default_factory=dict)
    lancamentos: list[Lancamento] = field(default_factory=list)

    def saldos(self) -> tuple[SaldoConta, ...]:
        return tuple(SaldoConta(conta, self.saldo_anterior.get(conta),
                                *self.saldo_final.get(conta, (None, None)))
                     for conta in self.contas
                     if conta in self.saldo_anterior or conta in self.saldo_final)


def _valores(coleta: _Coleta, conta: ContaBancaria, linha: str, data: date | None) -> None:
    """Saldos (natureza 0 e 2, sinal na posição 105) e lançamentos (natureza 1, débito ou
    crédito pela categoria). Campo inválido é ignorado: a organização não depende dele."""
    natureza = linha[NATUREZA]
    if natureza in (NATUREZA_SALDO_ANTERIOR, NATUREZA_SALDO_FINAL):
        valor = valor_em_centavos(linha[VALOR], negativo=linha[SINAL_SALDO] == "D")
        if valor is None:
            return
        if natureza == NATUREZA_SALDO_ANTERIOR:
            coleta.saldo_anterior[conta] = valor
        else:
            coleta.saldo_final[conta] = (valor, data)
    elif natureza == NATUREZA_LANCAMENTO:
        tipo = linha[CATEGORIA][:1]
        valor = valor_em_centavos(linha[VALOR], negativo=tipo == CATEGORIA_DEBITO)
        if valor is not None and tipo in (CATEGORIA_DEBITO, CATEGORIA_CREDITO):
            coleta.lancamentos.append(Lancamento(conta, data, valor, linha[HISTORICO].strip(),
                                                 linha[DOCUMENTO].strip()))


def _eh_header_bb(linha: str) -> bool:
    return (linha[:1] == TIPO_HEADER and MARCA_EXTRATO in linha[:INICIO_HEADER_COM_MARCA]
            and MARCA_BANCO in linha)


def _conta_do_detalhe(linha: str) -> ContaBancaria | None:
    agencia = linha[AGENCIA].strip()
    conta = formatar_conta(linha[CONTA], linha[DV_CONTA])
    return ContaBancaria(agencia.zfill(4), conta) if agencia.isdigit() and conta else None


def _coletar(linhas: list[str]) -> _Coleta:
    coleta = _Coleta()
    for linha in linhas:
        if len(linha) < TAMANHO_MINIMO_DETALHE or linha[TIPO_REGISTRO] != TIPO_DETALHE:
            continue
        data = data_ddmmaa(linha[DATA])
        if conta := _conta_do_detalhe(linha):
            adicionar_sem_repetir(coleta.contas, conta)
            if linha[NATUREZA] == NATUREZA_LANCAMENTO:
                coleta.com_movimento.add(conta)
            _valores(coleta, conta, linha, data)
        if data and linha[NATUREZA] == NATUREZA_SALDO_FINAL:
            coleta.datas_saldo_final.append(data)
        elif data and linha[NATUREZA] == NATUREZA_LANCAMENTO:
            coleta.datas_lancamento.append(data)
    return coleta


def _data_do_header(header: str) -> date | None:
    inicio = header.find(MARCA_BANCO)
    if inicio < 0:
        return None
    inicio += len(MARCA_BANCO)
    return data_ddmmaa(header[inicio:inicio + TAMANHO_DATA_CURTA])


def _data_referencia(coleta: _Coleta, header: str) -> tuple[date | None, list[str]]:
    """Prioridade: saldo final (dia do movimento) > lançamentos > data do header."""
    if coleta.datas_saldo_final:
        return coleta.datas_saldo_final[0], []
    if coleta.datas_lancamento:
        return data_mais_frequente(coleta.datas_lancamento), []
    return _data_do_header(header), ["data obtida do header do arquivo"]


def ler(conteudo: str) -> Extrato | None:
    linhas = conteudo.splitlines()
    if not linhas or not _eh_header_bb(linhas[0]):
        return None

    coleta = _coletar(linhas[1:])
    if not coleta.contas:
        return None
    data, avisos_data = _data_referencia(coleta, linhas[0])
    if data is None:
        return None

    avisos = aviso_varias_contas(coleta.contas) + avisos_data
    if len(set(coleta.datas_saldo_final)) > 1:
        avisos.append(AVISO_VARIOS_DIAS)
    return Extrato(LAYOUT, tuple(coleta.contas), data, tuple(avisos),
                   sem_movimento(coleta.contas, coleta.com_movimento),
                   coleta.saldos(), tuple(coleta.lancamentos))
