"""=================================================================================================
 *  SPTA | ponte_web — ponte entre a interface web (ui/, pywebview) e as regras do SPTA
 *  Api        → métodos públicos viram window.pywebview.api.<nome>() no JavaScript; recebem e
 *               devolvem só tipos JSON (texto, número, lista, dicionário)
 *  Telas      → um módulo por tela em spta.telas_web (Arquivos bancários, Renomear PDF,
 *               Agendamento, Monitoramento, Histórico, Lançamentos, Contas, Painel, Logs,
 *               Layouts, Configurações e Ajuda); a Api junta todos
 *  Regras     → a ponte só CHAMA as funções existentes (servico, historico, cadastro...);
 *               leitura, validação e padronização dos arquivos bancários não mudam aqui
 *  Pasta ui/  → no código-fonte: <raiz do projeto>/ui; no executável (PyInstaller): <_MEIPASS>/ui
 *  Soltar     → ligar_arrastar_soltar(janela, api): handler de "drop" no document. O pywebview
 *               anexa o caminho completo de cada item (pywebviewFullPath); a ponte pergunta ao
 *               JS em qual zona foi o drop: "arquivos" (extratos: spta.soltos_web, devolvidos em
 *               window.sptaReceberSoltos) ou "pdf" (Renomear PDF: window.sptaReceberPdfs)
 *  Obs: não importa o pywebview no topo, para os testes rodarem sem ele.
 *  ============================================================================================ """
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from spta import __version__, soltos_web
from spta.telas_web.agendamento import Agendamento
from spta.telas_web.arquivos import Arquivos
from spta.telas_web.comum import DIALOGO_ARQUIVOS, DIALOGO_PASTA, Comum
from spta.telas_web.contas import Contas
from spta.telas_web.historico import Historico
from spta.telas_web.lancamentos import Lancamentos
from spta.telas_web.logs import Logs
from spta.telas_web.monitoramento import Monitoramento
from spta.telas_web.painel import Painel
from spta.telas_web.renomear import RenomearPdf
from spta.telas_web.sistema import Sistema

TITULO_JANELA = "Padronização de Arquivos"
__all__ = ["DIALOGO_ARQUIVOS", "DIALOGO_PASTA", "TITULO_JANELA", "Api", "ao_soltar",
           "caminhos_do_drop", "ligar_arrastar_soltar", "pasta_ui"]
_log = logging.getLogger(__name__)


def pasta_ui() -> Path:
    """Pasta com index.html, css/, js/ e assets/."""
    empacotado = getattr(sys, "_MEIPASS", None)
    if empacotado:
        return Path(empacotado) / "ui"
    return Path(__file__).resolve().parents[2] / "ui"


class Api(Comum, Arquivos, RenomearPdf, Agendamento, Monitoramento, Historico, Lancamentos,
          Contas, Painel, Logs, Sistema):
    """Exposta ao JavaScript como window.pywebview.api (só métodos públicos; recebe e devolve
    tipos JSON). A janela entra depois de criada (definir_janela), para os diálogos."""

    def __init__(self, janela: Any = None) -> None:
        self._janela = janela
        self._pastas_logs: set[Path] = set()
        self._iniciar_arquivos()
        self._iniciar_renomear()

    def definir_janela(self, janela: Any) -> None:
        self._janela = janela

    def versao(self) -> dict[str, str]:
        return {"versao": __version__, "titulo": TITULO_JANELA}


def caminhos_do_drop(evento: dict[str, Any]) -> list[str]:
    """Caminhos completos que o pywebview anexou aos itens soltos (pywebviewFullPath)."""
    arquivos = (evento.get("dataTransfer") or {}).get("files") or []
    return [f["pywebviewFullPath"] for f in arquivos
            if isinstance(f, dict) and f.get("pywebviewFullPath")]


def ao_soltar(janela: Any, evento: dict[str, Any], api: Api | None = None) -> None:
    """Handler do drop (roda numa thread do pywebview)."""
    try:
        estado = janela.evaluate_js("window.sptaEstadoDrop && window.sptaEstadoDrop()") or {}
        if not estado.get("naZona"):
            return  # solto fora da dropzone: só evita que a janela abra o arquivo
        caminhos = caminhos_do_drop(evento)
        if estado.get("zona") == "pdf":
            resposta = (api.pdf_adicionar(caminhos) if api is not None and caminhos else
                        {"aviso": "Não foi possível obter o caminho dos itens soltos. Use "
                                  "Selecionar PDF(s) ou Selecionar pasta."})
            janela.evaluate_js(f"window.sptaReceberPdfs({json.dumps(resposta)})")
            return
        if not caminhos:
            resultado = {"aceitos": [], "recusados": [],
                         "mensagem": "Não foi possível obter o caminho dos itens soltos. "
                                     "Use Selecionar pasta ou Selecionar arquivo(s)."}
        else:
            resultado = soltos_web.classificar(caminhos, bool(estado.get("sub")),
                                               estado.get("caminhos") or []).para_js()
        janela.evaluate_js(f"window.sptaReceberSoltos({json.dumps(resultado)})")
    except Exception:  # noqa: BLE001 - um drop com problema nunca derruba a janela
        _log.exception("falha ao tratar itens soltos")


def ligar_arrastar_soltar(janela: Any, api: Api | None = None) -> None:
    """Registra o drop no document. Chamar depois que a página carregar."""
    from webview.dom import DOMEventHandler

    janela.dom.document.events.drop += DOMEventHandler(
        lambda evento: ao_soltar(janela, evento, api), prevent_default=True)
