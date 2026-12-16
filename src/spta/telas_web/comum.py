"""=================================================================================================
 *  SPTA | telas_web/comum — peças comuns das telas web
 *  Diálogos  → dialogo_pasta, dialogo_abrir, dialogo_salvar (janelas do Windows pelo pywebview)
 *  Windows   → abrir_local (Explorer com o arquivo selecionado) e abrir_arquivo (programa
 *              padrão), os mesmos usados pela interface Tkinter
 *  Período   → periodo(): "Todo o período | Hoje | 7 dias | 30 dias | Personalizado", com a
 *              mesma regra da tela antiga (interface/paginas/_consulta)
 *  Tarefa    → TarefaEmSegundoPlano: processamento/renomeação longos rodam numa thread e a
 *              tela consulta o progresso (a janela não congela)
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import os
import sys
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

# Tipos de diálogo do pywebview (webview.FileDialog), sem importar o pywebview aqui
DIALOGO_ARQUIVOS, DIALOGO_PASTA, DIALOGO_SALVAR = 10, 20, 30
FORMATO_DATA = "%d/%m/%Y"
FORMATO_DATA_HORA = "%d/%m/%Y %H:%M:%S"


def data_hora(valor: datetime | None) -> str:
    return valor.strftime(FORMATO_DATA_HORA) if valor else "—"


def texto_data(valor: date | None) -> str:
    return valor.strftime(FORMATO_DATA) if valor else ""


def periodo(nome: str, de: str = "", ate: str = "") -> tuple[date | None, date | None]:
    """(início, fim) do período escolhido. Datas personalizadas inválidas → ValueError."""
    from spta.interface.paginas._consulta import intervalo_do_periodo

    return intervalo_do_periodo(nome or "Todo o período", de or "", ate or "")


def opcoes_periodo() -> dict[str, Any]:
    """Nomes dos períodos e as datas De/Até que cada um preenche (como na tela antiga)."""
    from spta.interface.paginas._consulta import PERIODOS, PERSONALIZADO, intervalo_do_periodo

    datas = {}
    for nome in PERIODOS:
        if nome != PERSONALIZADO:
            inicio, fim = intervalo_do_periodo(nome)
            datas[nome] = [texto_data(inicio), texto_data(fim)]
    return {"periodos": list(PERIODOS), "personalizado": PERSONALIZADO, "datas": datas}


def _primeiro(escolha: Any) -> str:
    if not escolha:
        return ""
    if isinstance(escolha, (list, tuple)):
        return str(escolha[0]) if escolha else ""
    return str(escolha)


class TarefaEmSegundoPlano:
    """Uma tarefa por vez; o resultado (ou o erro) fica guardado até a tela ler."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self.resultado: Any = None
        self.erro: BaseException | None = None

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def iniciar(self, funcao) -> bool:
        if self.rodando:
            return False
        self.resultado, self.erro = None, None

        def executar() -> None:
            try:
                self.resultado = funcao()
            except BaseException as erro:  # noqa: BLE001 - a tela mostra o erro
                self.erro = erro

        self._thread = threading.Thread(target=executar, name="spta-web-tarefa", daemon=True)
        self._thread.start()
        return True

    def esperar(self, segundos: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(segundos)


class Comum:
    """Diálogos e ações do Windows usados por várias telas."""

    _janela: Any = None

    # ------------------------------------------------------------------ diálogos
    def dialogo_pasta(self, titulo: str = "") -> str:
        """Caminho da pasta escolhida ('' se cancelar)."""
        if self._janela is None:
            return ""
        return _primeiro(self._janela.create_file_dialog(DIALOGO_PASTA))

    def dialogo_abrir(self, tipos: list[str] | None = None,
                      multiplos: bool = False) -> list[str]:
        """Arquivos escolhidos ([] se cancelar). tipos: ["Descrição (*.a;*.b)", ...]."""
        if self._janela is None:
            return []
        escolha = self._janela.create_file_dialog(DIALOGO_ARQUIVOS, allow_multiple=multiplos,
                                                  file_types=tuple(tipos or ()))
        if not escolha:
            return []
        return [str(c) for c in (escolha if isinstance(escolha, (list, tuple)) else [escolha])]

    def dialogo_salvar(self, nome: str, tipos: list[str] | None = None) -> str:
        """Destino escolhido ('' se cancelar); o Windows pede confirmação para substituir."""
        if self._janela is None:
            return ""
        return _primeiro(self._janela.create_file_dialog(
            DIALOGO_SALVAR, save_filename=nome, file_types=tuple(tipos or ())))

    # ------------------------------------------------------------------ Windows
    def abrir_local(self, caminho: str) -> bool:
        """Explorer com o arquivo selecionado (ou a pasta aberta)."""
        from spta.interface import sistema

        return sistema.abrir_local(Path(caminho))

    def abrir_arquivo(self, caminho: str) -> dict[str, str]:
        """Abre no programa padrão do Windows (Excel, leitor de PDF...)."""
        alvo = Path(caminho)
        if not alvo.exists():
            return {"erro": f"Arquivo não encontrado:\n{alvo}"}
        if sys.platform == "win32":
            try:
                os.startfile(alvo)  # noqa: S606 - programa padrão do Windows
            except OSError as erro:
                return {"erro": f"Não foi possível abrir: {erro}"}
        return {}

    def periodos(self) -> dict[str, Any]:
        return opcoes_periodo()

    # ------------------------------------------------------------------ tema e estado
    def tema_obter(self) -> str:
        """'claro' ou 'escuro': o mesmo tema salvo pela janela antiga."""
        from spta import preferencias

        try:
            nome = preferencias.obter("aparencia.tema", "claro")
        except Exception:  # noqa: BLE001
            return "claro"
        return nome if nome in ("claro", "escuro") else "claro"

    def tema_definir(self, nome: str) -> None:
        from spta import preferencias

        if nome in ("claro", "escuro"):
            with contextlib.suppress(Exception):
                preferencias.definir("aparencia.tema", nome)

    def ocupado(self) -> bool:
        """Processamento ou renomeação em andamento (a janela não fecha)."""
        return any(t.rodando for t in (getattr(self, "_tarefa_proc", None),
                                       getattr(self, "_tarefa_pdf", None)) if t is not None)
