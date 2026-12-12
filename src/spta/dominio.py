"""=================================================================================================
 *  SPTA | dominio — entidades do domínio
 *  ContaBancaria / Extrato → o que foi identificado no conteúdo (contas, data, layout)
 *  SaldoConta / Lancamento → valores do extrato (Decimal, com sinal; nunca float)
 *  ItemPlano / Status      → cada movimentação planejada e sua situação
 *  Obs: só dados e regras simples; não acessa disco nem interface.
 *  ============================================================================================ """
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path

PREFIXO_REMOVIDO_DO_NOME = "204"  # ex.: conta 204551 → arquivo 551.txt


@dataclass(frozen=True)
class ContaBancaria:
    agencia: str
    numero: str  # com DV, ex.: "7001-0"

    @property
    def numero_sem_dv(self) -> str:
        return self.numero.split("-")[0]

    @property
    def nome_arquivo(self) -> str:
        """Nome do arquivo de saída: conta sem DV e sem o prefixo 204 (204551 → 551)."""
        numero = self.numero_sem_dv
        prefixo = PREFIXO_REMOVIDO_DO_NOME
        if numero.startswith(prefixo) and len(numero) > len(prefixo):
            return numero[len(prefixo):]
        return numero

    def __str__(self) -> str:
        return f"ag {self.agencia} cc {self.numero}"


@dataclass(frozen=True)
class Lancamento:
    """Um lançamento do extrato. ``valor`` com sinal: positivo = crédito, negativo = débito."""

    conta: ContaBancaria
    data: date | None
    valor: Decimal
    descricao: str = ""
    documento: str = ""

    @property
    def natureza(self) -> str:
        return "C" if self.valor >= 0 else "D"


@dataclass(frozen=True)
class SaldoConta:
    """Saldos de uma conta no arquivo (com sinal: negativo = devedor)."""

    conta: ContaBancaria
    saldo_anterior: Decimal | None = None
    saldo_final: Decimal | None = None
    data: date | None = None  # dia do saldo final (movimento)


@dataclass(frozen=True)
class Extrato:
    """Resultado da leitura de um arquivo de extrato."""

    layout: str
    contas: tuple[ContaBancaria, ...]
    data_referencia: date
    avisos: tuple[str, ...] = ()
    contas_sem_movimento: tuple[ContaBancaria, ...] = ()  # nenhum lançamento no arquivo
    # Valores (vazios quando o layout não traz ou o leitor não lê; ex.: texto livre)
    saldos: tuple[SaldoConta, ...] = ()
    lancamentos: tuple[Lancamento, ...] = ()

    def saldo_da_conta(self, conta: ContaBancaria) -> SaldoConta | None:
        return next((s for s in self.saldos if s.conta == conta), None)

    def lancamentos_da_conta(self, conta: ContaBancaria) -> tuple[Lancamento, ...]:
        return tuple(lanc for lanc in self.lancamentos if lanc.conta == conta)

    def __post_init__(self) -> None:
        if not self.contas:
            raise ValueError("um extrato precisa de ao menos uma conta")

    @property
    def tem_varias_contas(self) -> bool:
        return len(self.contas) > 1

    def tem_movimento(self, conta: ContaBancaria) -> bool:
        return conta not in self.contas_sem_movimento

    @property
    def sem_nenhum_movimento(self) -> bool:
        return not any(self.tem_movimento(conta) for conta in self.contas)


class Status(Enum):
    PRONTO = "PRONTO"
    IGNORADO = "IGNORADO"
    ERRO = "ERRO"
    MOVIDO = "OK"
    COPIADO = "OK (cópia)"
    BLOQUEADO = "BLOQUEADO"  # validador: não deve ser processado até resolver o motivo


@dataclass
class ItemPlano:
    """Uma ação planejada: levar ``origem`` para ``destino``."""

    origem: Path
    destino: Path | None
    layout: str
    status: Status
    detalhe: str = ""
    avisos: list[str] = field(default_factory=list)
    # Rastreabilidade (não alteram o plano): conta do item, SHA-256 da origem e, se o mesmo
    # conteúdo já foi processado antes, a descrição do registro anterior.
    conta: ContaBancaria | None = None
    hash_sha256: str | None = None
    duplicidade: str = ""
    data_referencia: date | None = None
    # Data do movimento lida do CONTEÚDO (não a da pasta D-1) e todas as contas que o arquivo
    # de destino cobre (uma; ou várias no CNAB consolidado). Base do alerta de extrato faltando.
    data_conteudo: date | None = None
    contas_cobertas: tuple[ContaBancaria, ...] = ()
    extrato: Extrato | None = None  # leitura completa (valores gravados ao processar)
    # Validador (spta.validacao): "PRONTO" | "AVISO" | "BLOQUEADO" ("" = não se aplica)
    validacao: str = ""
    motivos_validacao: list[str] = field(default_factory=list)

    @property
    def pronto(self) -> bool:
        return self.status is Status.PRONTO and self.destino is not None

    @property
    def concluido(self) -> bool:
        return self.status in (Status.MOVIDO, Status.COPIADO)

    @property
    def com_erro(self) -> bool:
        return self.status is Status.ERRO

    @property
    def descricao_status(self) -> str:
        return f"{self.status.value}: {self.detalhe}" if self.detalhe else self.status.value

    @property
    def bloqueado(self) -> bool:
        return self.status is Status.BLOQUEADO

    def marcar_erro(self, motivo: object) -> None:
        self.status = Status.ERRO
        self.detalhe = str(motivo)
