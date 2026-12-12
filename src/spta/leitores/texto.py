"""=================================================================================================
 *  SPTA | Leitor TEXTO — Extrato em texto livre (internet banking / Autoatendimento BB)
 *  Conta e agência → procuradas por expressões regulares no texto
 *  Data            → a data mais frequente do arquivo
 *  Obs: sempre gera aviso para conferir a data, pois o texto não tem posições fixas.
 *  ============================================================================================ """
from __future__ import annotations

import re
from datetime import date

from spta.dominio import ContaBancaria, Extrato
from spta.formatacao import data_mais_frequente, formatar_agencia, formatar_conta

LAYOUT = "TEXTO"
TRECHO_BUSCA_BANCO = 5000

RE_BANCO_DO_BRASIL = re.compile(r"banco\s+do\s+brasil|\bBB\b|\b001\b", re.I)
RE_AGENCIA = re.compile(
    r"ag[eê]ncia\s*(?:n[º°o.]*)?\s*[:\-]?\s*(\d{1,5})(?:\s*-\s*([\dxX]))?", re.I)
RE_CONTA = re.compile(
    r"conta(?:\s+corrente)?\s*(?:n[º°o.]*)?\s*[:\-]?\s*(\d[\d.]{0,14})(?:\s*-\s*([\dxX]))?", re.I)
RE_DATA = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")


def _conta(conteudo: str) -> ContaBancaria | None:
    achou_agencia, achou_conta = RE_AGENCIA.search(conteudo), RE_CONTA.search(conteudo)
    if not (achou_agencia and achou_conta):
        return None
    agencia = formatar_agencia(achou_agencia.group(1), achou_agencia.group(2) or "")
    conta = formatar_conta(achou_conta.group(1).replace(".", ""), achou_conta.group(2) or "")
    return ContaBancaria(agencia, conta) if agencia and conta else None


def _datas(conteudo: str) -> list[date]:
    datas = []
    for dia, mes, ano in RE_DATA.findall(conteudo):
        try:
            datas.append(date(int(ano), int(mes), int(dia)))
        except ValueError:
            continue
    return datas


def ler(conteudo: str) -> Extrato | None:
    if not RE_BANCO_DO_BRASIL.search(conteudo[:TRECHO_BUSCA_BANCO]):
        return None
    conta, datas = _conta(conteudo), _datas(conteudo)
    if conta is None or not datas:
        return None

    # Extrato diário: a data mais frequente é o dia do movimento.
    avisos = ["layout texto: conferir data"]
    if len(set(datas)) > 1:
        avisos.append(f"{len(set(datas))} datas distintas no arquivo")
    return Extrato(LAYOUT, (conta,), data_mais_frequente(datas), tuple(avisos))
