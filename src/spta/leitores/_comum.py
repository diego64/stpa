"""=================================================================================================
 *  SPTA | leitores/_comum — regras compartilhadas entre os leitores de layout
 *  aviso_varias_contas  → texto do aviso de arquivo com mais de uma conta
 *  adicionar_sem_repetir → acumula contas sem duplicar, mantendo a ordem
 *  sem_movimento        → contas que não tiveram nenhum lançamento
 *  valor_em_centavos    → campo numérico com 2 decimais implícitos → Decimal
 *  ============================================================================================ """
from __future__ import annotations

from decimal import Decimal

from spta.dominio import ContaBancaria

AVISO_VARIOS_DIAS = "arquivo cobre mais de um dia; usada a 1ª data"
INICIO_AVISO_VARIAS_CONTAS = "arquivo com "


def aviso_varias_contas(contas: list[ContaBancaria]) -> list[str]:
    if len(contas) < 2:
        return []
    numeros = ", ".join(c.numero for c in contas)
    return [f"{INICIO_AVISO_VARIAS_CONTAS}{len(contas)} contas ({numeros}); uma cópia por conta"]


def adicionar_sem_repetir(contas: list[ContaBancaria], conta: ContaBancaria) -> None:
    if conta not in contas:
        contas.append(conta)


def eh_aviso_varias_contas(aviso: str) -> bool:
    return aviso.startswith(INICIO_AVISO_VARIAS_CONTAS)


def valor_em_centavos(texto: str, negativo: bool = False) -> Decimal | None:
    """'000000000000006562' → Decimal('65.62'); None se não for só dígitos."""
    texto = texto.strip()
    if not texto.isdigit():
        return None
    valor = Decimal(int(texto)).scaleb(-2)
    return -valor if negativo else valor


def sem_movimento(contas: list[ContaBancaria],
                  com_movimento: set[ContaBancaria]) -> tuple[ContaBancaria, ...]:
    return tuple(conta for conta in contas if conta not in com_movimento)
