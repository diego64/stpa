"""=================================================================================================
 *  SPTA | tests/construtores — extratos SINTÉTICOS para os testes (nenhum dado real)
 *  cnab200   → texto de um extrato BB CNAB200 (200 posições) com as contas e lançamentos dados
 *  gravar    → grava o extrato em disco (latin-1) com a data de modificação escolhida (D-1)
 *  Obs: só preenche as posições que o leitor usa; o resto da linha fica em branco.
 *  ============================================================================================ """
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

LARGURA = 200


@dataclass
class Conta:
    agencia: str = "3001"
    numero: str = "7001"
    dv: str = "0"
    lancamentos: list[int] = field(default_factory=list)  # valores em centavos (+ crédito)
    saldo_anterior: int = 0                                  # centavos


def _linha(campos: dict[int, str]) -> str:
    """campos: {posição 0-based: texto}; o resto em branco, sempre LARGURA posições."""
    linha = [" "] * LARGURA
    for inicio, texto in campos.items():
        linha[inicio:inicio + len(texto)] = list(texto)
    return "".join(linha[:LARGURA])


def _detalhe(conta: Conta, natureza: str, dia: date, valor: int = 0) -> str:
    """Saldo (natureza 0/2): sinal C/D na posição 105. Lançamento (1): categoria 1xx débito,
    2xx crédito; histórico 'LANC <valor>'."""
    campos = {0: "1", 17: conta.agencia.zfill(4), 22: conta.numero.zfill(18), 40: conta.dv,
              41: natureza, 80: f"{dia:%d%m%y}", 86: str(abs(valor)).zfill(18)}
    if natureza == "1":
        campos[42] = "104" if valor < 0 else "204"
        campos[49] = f"LANC {valor}"
    else:
        campos[104] = "D" if valor < 0 else "C"
    return _linha(campos)


def saldo_final(conta: Conta) -> int:
    return conta.saldo_anterior + sum(conta.lancamentos)


def cnab200(dia: date, contas: list[Conta]) -> str:
    """Extrato BB CNAB200 do dia ``dia``: header, por conta saldo anterior (0), lançamentos (1)
    e saldo final (2), e trailer. Saldo final = anterior + lançamentos."""
    linhas = [_linha({0: "0", 5: "EXTRATO", 40: f"BANCO DO BRASIL{dia:%d%m%y}"})]
    for conta in contas:
        linhas.append(_detalhe(conta, "0", dia, conta.saldo_anterior))
        linhas.extend(_detalhe(conta, "1", dia, valor) for valor in conta.lancamentos)
        linhas.append(_detalhe(conta, "2", dia, saldo_final(conta)))
    linhas.append(_linha({0: "9"}))
    return "\r\n".join(linhas) + "\r\n"


def _linha240(campos: dict[int, str]) -> str:
    linha = [" "] * 240
    for inicio, texto in campos.items():
        linha[inicio:inicio + len(texto)] = list(texto)
    return "".join(linha)


def cnab240(dia: date, contas: list[Conta]) -> str:
    """Extrato CNAB240 (FEBRABAN, banco 001): um lote por conta com saldo inicial (header do
    lote), lançamentos (segmento E) e saldo final (trailer do lote)."""
    def conta_campos(conta: Conta) -> dict[int, str]:
        return {52: conta.agencia.zfill(5), 57: "0", 58: conta.numero.zfill(12), 70: conta.dv}

    def valor_campos(valor: int) -> dict[int, str]:
        return {150: str(abs(valor)).zfill(18), 168: "D" if valor < 0 else "C"}

    linhas = [_linha240({0: "001", 3: "0000", 7: "0", **conta_campos(contas[0]),
                         143: f"{dia:%d%m%Y}"})]
    for numero, conta in enumerate(contas, start=1):
        lote = str(numero).zfill(4)
        linhas.append(_linha240({0: "001", 3: lote, 7: "1", **conta_campos(conta),
                                 142: f"{dia:%d%m%Y}", **valor_campos(conta.saldo_anterior)}))
        for valor in conta.lancamentos:
            linhas.append(_linha240({0: "001", 3: lote, 7: "3", 13: "E", 142: f"{dia:%d%m%Y}",
                                     **valor_campos(valor), 176: f"LANC {valor}"}))
        linhas.append(_linha240({0: "001", 3: lote, 7: "5", 142: f"{dia:%d%m%Y}",
                                 **valor_campos(saldo_final(conta))}))
    linhas.append(_linha240({0: "001", 3: "9999", 7: "9"}))
    return "\r\n".join(linhas) + "\r\n"


def gravar(pasta: Path, nome: str, conteudo: str, modificado_em: datetime) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(conteudo.encode("latin-1"))
    instante = modificado_em.timestamp()
    os.utime(caminho, (instante, instante))
    return caminho
