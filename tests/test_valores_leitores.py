"""=================================================================================================
 *  SPTA | tests/test_valores_leitores — saldos e lançamentos lidos dos layouts CNAB200 e CNAB240
 *  Regra conferida → saldo anterior + lançamentos = saldo final (Decimal, sinal correto)
 *  ============================================================================================ """
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from construtores import Conta, cnab200, cnab240
from spta.leitores import cnab200 as leitor200
from spta.leitores import cnab240 as leitor240
from spta.leitores._comum import valor_em_centavos

DIA = date(2026, 12, 3)


@pytest.mark.parametrize(("gerar", "ler"), [(cnab200, leitor200.ler), (cnab240, leitor240.ler)])
def test_saldos_e_lancamentos_fecham(gerar, ler):
    contas = [Conta(numero="7001", dv="0", saldo_anterior=100_000, lancamentos=[-6562, 58452]),
              Conta(numero="11404", dv="4", saldo_anterior=-2_500, lancamentos=[])]
    extrato = ler(gerar(DIA, contas))
    assert extrato is not None
    a, b = extrato.contas
    saldo_a = extrato.saldo_da_conta(a)
    assert saldo_a.saldo_anterior == Decimal("1000.00")
    assert saldo_a.saldo_final == Decimal("1518.90")
    assert [lanc.valor for lanc in extrato.lancamentos_da_conta(a)] == [Decimal("-65.62"),
                                                                       Decimal("584.52")]
    assert [lanc.natureza for lanc in extrato.lancamentos_da_conta(a)] == ["D", "C"]
    assert extrato.lancamentos_da_conta(a)[0].descricao == "LANC -6562"
    saldo_b = extrato.saldo_da_conta(b)
    assert saldo_b.saldo_anterior == saldo_b.saldo_final == Decimal("-25.00")
    assert extrato.lancamentos_da_conta(b) == ()
    assert saldo_a.data == DIA


def test_valor_em_centavos():
    assert valor_em_centavos("000000000000006562") == Decimal("65.62")
    assert valor_em_centavos("000000000000006562", negativo=True) == Decimal("-65.62")
    assert valor_em_centavos("00000000000000ABCD") is None
    assert valor_em_centavos("") is None
