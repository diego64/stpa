"""=================================================================================================
 *  SPTA | executor — aplica o plano: move (uma conta) ou copia (várias contas)
 *  executar(raiz, plano) → realiza os itens prontos e grava o log CSV da execução
 *  Uma conta            → move o arquivo para o destino
 *  Várias contas        → uma cópia idêntica por conta; o original só é apagado se TODAS as
 *                         cópias forem conferidas por SHA-256
 *  Progresso/cancelamento (opcionais) → ao_progredir(feitos, total, nome) após cada arquivo de
 *                         origem; cancelado() é consultado ANTES de cada arquivo: um arquivo
 *                         nunca é interrompido no meio (todas as cópias ou nenhuma). Os itens
 *                         não iniciados continuam PRONTO e o log registra o estado real
 *  Obs: nunca sobrescreve um arquivo existente.
 *  ============================================================================================ """
from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from spta.arquivos import calcular_sha256
from spta.dominio import ItemPlano, Status
from spta.relatorio import gravar_log


def _agrupar_por_origem(plano: list[ItemPlano]) -> dict[Path, list[ItemPlano]]:
    grupos: dict[Path, list[ItemPlano]] = {}
    for item in plano:
        if item.pronto:
            grupos.setdefault(item.origem, []).append(item)
    return grupos


def _preparar_destino(destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        raise FileExistsError(destino)


def _mover(item: ItemPlano) -> None:
    try:
        _preparar_destino(item.destino)
        shutil.move(item.origem, item.destino)
        item.status = Status.MOVIDO
    except OSError as erro:
        item.marcar_erro(erro)


def _copiar_conferindo(item: ItemPlano, hash_origem: str) -> None:
    try:
        _preparar_destino(item.destino)
        shutil.copy2(item.origem, item.destino)
        if calcular_sha256(item.destino) != hash_origem:
            raise OSError("cópia difere do original")
        item.status = Status.COPIADO
    except OSError as erro:
        item.marcar_erro(erro)


def _remover_original(origem: Path, itens: list[ItemPlano]) -> None:
    try:
        origem.unlink()
    except OSError as erro:
        for item in itens:
            item.avisos.append(f"original não removido: {erro}")


def _copiar_para_cada_conta(origem: Path, itens: list[ItemPlano]) -> None:
    try:
        hash_origem = calcular_sha256(origem)
    except OSError as erro:
        for item in itens:
            item.marcar_erro(erro)
        return

    for item in itens:
        _copiar_conferindo(item, hash_origem)

    if all(item.concluido for item in itens):
        _remover_original(origem, itens)
    else:
        for item in itens:
            item.avisos.append("original mantido (falha em alguma cópia)")


AoProgredir = Callable[[int, int, str], None]


def executar(raiz: Path, plano: list[ItemPlano], ao_progredir: AoProgredir | None = None,
             cancelado: Callable[[], bool] | None = None) -> Path:
    """Aplica o plano (atualizando o status de cada item) e retorna o caminho do log."""
    grupos = _agrupar_por_origem(plano)
    for feitos, (origem, itens) in enumerate(grupos.items(), start=1):
        if cancelado is not None and cancelado():
            break
        if len(itens) == 1:
            _mover(itens[0])
        else:
            _copiar_para_cada_conta(origem, itens)
        if ao_progredir is not None:
            ao_progredir(feitos, len(grupos), origem.name)
    return gravar_log(raiz, plano)
