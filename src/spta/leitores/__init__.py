"""=================================================================================================
 *  SPTA | leitores — identificação do layout do extrato
 *  identificar_extrato → testa os LEITORES (modelo do BB) em ordem; devolve o 1º reconhecido
 *  Novo layout         → crie um módulo com LAYOUT e ler(conteudo) -> Extrato | None e
 *                        inclua-o nos leitores do banco em spta/bancos.py
 *  Obs: cada leitor devolve None quando o conteúdo não é do seu layout.
 *  ============================================================================================ """
from __future__ import annotations

from collections.abc import Callable

from spta.dominio import Extrato
from spta.leitores import cnab200, cnab240, texto

LeitorExtrato = Callable[[str], Extrato | None]

# Ordem importa: layouts posicionais (mais rígidos) antes do texto livre.
LEITORES: tuple[LeitorExtrato, ...] = (cnab240.ler, cnab200.ler, texto.ler)


def identificar_extrato(conteudo: str) -> Extrato | None:
    for ler in LEITORES:
        if extrato := ler(conteudo):
            return extrato
    return None
