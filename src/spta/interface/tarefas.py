"""=================================================================================================
 *  SPTA | interface/tarefas — tarefas demoradas fora da thread da interface
 *  executar → roda a tarefa numa thread de trabalho e entrega o resultado via after()
 *  ocupado  → verdadeiro até o resultado chegar à tela; impede processamento duplicado
 *  Obs: o Tkinter só pode ser usado na thread principal.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

INTERVALO_VERIFICACAO_MS = 60


class ExecutorEmSegundoPlano:
    def __init__(self, root: tk.Misc) -> None:
        self._root = root
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="spta")
        self._em_andamento = False

    @property
    def ocupado(self) -> bool:
        """Verdadeiro até o resultado ser entregue à interface (não só até a thread acabar)."""
        return self._em_andamento

    def executar(self, tarefa: Callable[[], Any], ao_concluir: Callable[[Any], None],
                 ao_falhar: Callable[[BaseException], None]) -> bool:
        """Retorna False (sem executar) se já houver uma tarefa em andamento."""
        if self.ocupado:
            return False
        self._em_andamento = True
        self._acompanhar(self._pool.submit(tarefa), ao_concluir, ao_falhar)
        return True

    def _acompanhar(self, futuro: Future, ao_concluir, ao_falhar) -> None:
        if not futuro.done():
            self._root.after(INTERVALO_VERIFICACAO_MS, self._acompanhar,
                             futuro, ao_concluir, ao_falhar)
            return
        self._em_andamento = False
        erro = futuro.exception()
        if erro is not None:
            ao_falhar(erro)
        else:
            ao_concluir(futuro.result())

    def encerrar(self) -> None:
        self._pool.shutdown(wait=True)
