"""=================================================================================================
 *  SPTA | formatacao — conversão dos campos de texto dos layouts bancários
 *  Datas   → data_ddmmaaaa / data_ddmmaa (ano de 2 dígitos com pivô) / data_mais_frequente
 *  Contas  → formatar_agencia / formatar_conta (sem zeros à esquerda, com DV)
 *  ============================================================================================ """
from __future__ import annotations

from collections import Counter
from datetime import date

ANO_PIVO_DOIS_DIGITOS = 70  # AA >= 70 -> 19AA; AA < 70 -> 20AA


def _criar_data(ano: int, mes: int, dia: int) -> date | None:
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def data_ddmmaaaa(texto: str) -> date | None:
    texto = texto.strip()
    if len(texto) != 8 or not texto.isdigit() or int(texto) == 0:
        return None
    return _criar_data(int(texto[4:8]), int(texto[2:4]), int(texto[0:2]))


def data_ddmmaa(texto: str) -> date | None:
    texto = texto.strip()
    if len(texto) != 6 or not texto.isdigit() or int(texto) == 0:
        return None
    aa = int(texto[4:6])
    ano = 1900 + aa if aa >= ANO_PIVO_DOIS_DIGITOS else 2000 + aa
    return _criar_data(ano, int(texto[2:4]), int(texto[0:2]))


def data_mais_frequente(datas: list[date]) -> date:
    return Counter(datas).most_common(1)[0][0]


def _com_dv(numero: str, dv: str) -> str:
    """DV vem do conteúdo do arquivo e pode ir para o nome/pasta ({DV} na nomenclatura):
    só 1 dígito ou letra (ex.: X); qualquer outro texto (barras, ponto etc.) é descartado."""
    dv = dv.strip().upper()
    if not (len(dv) == 1 and dv.isascii() and dv.isalnum()):
        return numero
    return f"{numero}-{dv}"


def formatar_agencia(numero: str, dv: str = "") -> str:
    """'03001', '9' -> '3001-9'. Retorna '' se o número não for válido."""
    numero = numero.strip()
    if not numero.isdigit():
        return ""
    return _com_dv(str(int(numero)).zfill(4), dv)


def formatar_conta(numero: str, dv: str = "") -> str:
    """'000000007001', '0' -> '7001-0'. Retorna '' se o número não for válido."""
    numero = numero.strip()
    if not numero.isdigit():
        return ""
    return _com_dv(numero.lstrip("0") or "0", dv)
