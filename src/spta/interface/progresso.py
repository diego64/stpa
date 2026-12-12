"""=================================================================================================
 *  SPTA | interface/progresso — progresso de tarefas longas, tempo restante e cancelamento
 *  Acompanhamento → ponte entre a thread de trabalho e a tela: a tarefa chama informar() e
 *                   consulta cancelado; a tela lê o retrato com ler() num after() (o Tkinter
 *                   nunca é chamado da thread de trabalho)
 *  estimar_restante / texto_restante / texto_duracao → regras puras (sem Tk), testáveis
 *  ============================================================================================ """
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

MINIMO_PARA_ESTIMAR_S = 1.5  # antes disso a média ainda é instável: "calculando..."


@dataclass(frozen=True)
class Retrato:
    feitos: int
    total: int
    arquivo: str
    decorrido: float
    cancelamento_pedido: bool

    @property
    def fracao(self) -> float:
        return min(1.0, self.feitos / self.total) if self.total else 0.0

    @property
    def restante(self) -> float | None:
        return estimar_restante(self.decorrido, self.feitos, self.total)


class Acompanhamento:
    """Thread-safe: informar()/cancelado na thread de trabalho, ler()/cancelar() na tela."""

    def __init__(self, relogio=time.monotonic) -> None:
        self._relogio = relogio
        self._inicio = relogio()
        self._trava = threading.Lock()
        self._estado = (0, 0, "")
        self._cancelar = threading.Event()

    def informar(self, feitos: int, total: int, arquivo: str) -> None:
        with self._trava:
            self._estado = (feitos, total, arquivo)

    def cancelar(self) -> None:
        self._cancelar.set()

    @property
    def cancelado(self) -> bool:
        return self._cancelar.is_set()

    def ler(self) -> Retrato:
        with self._trava:
            feitos, total, arquivo = self._estado
        return Retrato(feitos, total, arquivo, self._relogio() - self._inicio,
                       self._cancelar.is_set())


def estimar_restante(decorrido: float, feitos: int, total: int) -> float | None:
    """Segundos restantes pela média até agora; None enquanto não dá para estimar."""
    if feitos <= 0 or total <= 0 or decorrido < MINIMO_PARA_ESTIMAR_S:
        return None
    return max(0.0, decorrido / feitos * (total - feitos))


def texto_restante(segundos: float | None) -> str:
    if segundos is None:
        return "calculando o tempo restante…"
    if segundos < 10:
        return "menos de 10 s restantes"
    if segundos < 60:
        return f"cerca de {int(round(segundos / 5) * 5)} s restantes"
    minutos = round(segundos / 60)
    return f"cerca de {minutos} min restante{'s' if minutos > 1 else ''}"


def texto_duracao(segundos: float) -> str:
    segundos = int(round(segundos))
    if segundos < 60:
        return f"{segundos} s"
    minutos, resto = divmod(segundos, 60)
    if minutos < 60:
        return f"{minutos} min {resto:02d} s"
    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos:02d} min"


def milhar(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def texto_progresso(retrato: Retrato) -> str:
    """Ex.: 'Processando 120 de 1.201 · DEB001…RET · cerca de 30 s restantes'."""
    if retrato.cancelamento_pedido:
        return ("Cancelando: terminando o arquivo atual (nenhum arquivo é interrompido no "
                "meio)…")
    if not retrato.total:
        return "Conferindo os arquivos antes de organizar…"
    partes = [f"Processando {milhar(retrato.feitos)} de {milhar(retrato.total)}",
              retrato.arquivo, texto_restante(retrato.restante)]
    return " · ".join(filter(None, partes))
