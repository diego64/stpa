"""=================================================================================================
 *  SPTA | main_web — abre a interface web (pywebview) com ui/index.html
 *  Janela   → "Padronização de Arquivos", abre sempre maximizada (ao restaurar: 1280x800;
 *             mínimo 1000x640), fundo escuro desde o primeiro quadro
 *             (sem piscar branco enquanto a página carrega)
 *  Ponte    → spta.ponte_web.Api (as 12 telas, spta.telas_web) vira window.pywebview.api no
 *             JavaScript; ao carregar a página, liga o arrastar e soltar com caminho completo
 *  Serviços → o monitoramento de pastas roda enquanto a janela está aberta (como na antiga);
 *             a janela não fecha no meio de um processamento ou renomeação
 *  Linha de comando → main_web.py --cli PASTA (e os demais argumentos) = spta.app: o mesmo do
 *             SPTA.exe, para a tarefa agendada funcionar com o SPTA-Web.exe
 *  Barra    → a nativa do Windows (redimensionar pelas bordas, encaixe, minimizar pela barra de
 *             tarefas), pintada com o grafite da referência no Windows 11 (DWM). Sem moldura
 *             (frameless) o pywebview 6.2 perde o redimensionamento e o encaixe no Windows
 *  Uso      → python main_web.py   (precisa do pywebview: python -m pip install pywebview)
 *  Autoteste → main_web.py --autoteste RELATORIO.json: abre, confere fontes locais, menu, que
 *             TODO recurso veio do servidor local (nada da internet) e abre as 12 telas (título
 *             certo, sem erro de JavaScript nem janela de falha), grava o relatório e fecha.
 *             Código de saída 0 = tudo certo (usado também no executável SPTA-Web.exe)
 *  Obs: a interface antiga continua igual (iniciar_spta.py / python -m spta / spta).
 *       No Windows usa o WebView2 (Edge), que já vem no Windows 10 e 11.
 *  ============================================================================================ """
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from typing import Any

from spta import __version__
from spta.ponte_web import TITULO_JANELA, Api, ligar_arrastar_soltar, pasta_ui

LARGURA, ALTURA = 1280, 800
LARGURA_MINIMA, ALTURA_MINIMA = 1000, 640
COR_FUNDO = "#0F1211"  # --side de docs/referencia/padronizacao.html
COR_TITULO = "#FFFFFF"

# Atributos do DWM (Windows 11): cor da borda, do fundo e do texto da barra de título
_DWM_BORDA, _DWM_LEGENDA, _DWM_TEXTO = 34, 35, 36


def _colorref(cor: str) -> int:
    """'#RRGGBB' → COLORREF do Windows (0x00BBGGRR)."""
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return r | (g << 8) | (b << 16)


def pintar_barra_windows(hwnd: int, fundo: str = COR_FUNDO, texto: str = COR_TITULO) -> bool:
    """Barra de título nativa com as cores da referência. False fora do Windows 11 (sem efeito)."""
    if sys.platform != "win32" or not hwnd:
        return False
    import ctypes

    dwm = ctypes.windll.dwmapi
    resultados = []
    for atributo, cor in ((_DWM_LEGENDA, fundo), (_DWM_BORDA, fundo), (_DWM_TEXTO, texto)):
        valor = ctypes.c_uint(_colorref(cor))
        resultados.append(dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), atributo,
                                                    ctypes.byref(valor), ctypes.sizeof(valor)))
    return all(r == 0 for r in resultados)


def _hwnd(janela: Any) -> int:
    try:
        return int(janela.native.Handle.ToInt64())
    except Exception:  # noqa: BLE001 - outra plataforma/backend: segue com a barra padrão
        return 0


_AUTOTESTE_JS = """(async () => {
  const erros = [];
  window.addEventListener('error', e => erros.push(String(e.message)));
  window.addEventListener('unhandledrejection', e => erros.push(String(e.reason)));
  await Promise.all([400, 500, 600, 700, 800].map(p => document.fonts.load(p + ' 15px Inter')));
  const telas = {};
  for (const nome of [...document.querySelectorAll('.nav')].map(b => b.dataset.n)) {
    abrirTela(nome);
    await new Promise(r => setTimeout(r, 1500));
    const h1 = document.querySelector('#view h1');
    const falha = document.querySelector('.mdl');
    telas[nome] = (h1 ? h1.textContent : '') + (falha ? ' + falha' : '');
    if (falha) erros.push(nome + ': ' + falha.innerText);
    while (JANELAS.length) JANELAS[JANELAS.length - 1](null);
  }
  abrirTela('Arquivos bancários');
  const recursos = performance.getEntriesByType('resource').map(r => r.name);
  window.__autoteste = JSON.stringify({telas, erros,
    url: location.href, titulo: document.title,
    fontes: [400, 500, 600, 700, 800].map(p => document.fonts.check(p + ' 15px Inter')),
    menu: document.querySelectorAll('.nav').length,
    recursos, externos: recursos.filter(u => !u.startsWith(location.origin)),
    ponte: !!(window.pywebview && window.pywebview.api)});
})()"""


def _avaliar_autoteste(relatorio: dict) -> bool:
    return (relatorio.get("titulo") == TITULO_JANELA and all(relatorio.get("fontes", []))
            and len(relatorio.get("fontes", [])) == 5 and relatorio.get("menu") == 12
            and not relatorio.get("externos") and bool(relatorio.get("recursos"))
            and str(relatorio.get("url", "")).startswith("http://127.0.0.1")
            and len(relatorio.get("telas", {})) == 12 and not relatorio.get("erros")
            and all(nome == titulo for nome, titulo in relatorio["telas"].items()))


def _autoteste(janela: Any, destino: Path, resultado: list[bool]) -> None:
    relatorio: dict = {}
    try:
        janela.evaluate_js(_AUTOTESTE_JS)
        for _ in range(450):  # até 45 s (abre as 12 telas)
            texto = janela.evaluate_js("window.__autoteste || ''")
            if texto:
                relatorio = json.loads(texto)
                break
            threading.Event().wait(0.1)
        relatorio["ok"] = _avaliar_autoteste(relatorio)
    except Exception as erro:  # noqa: BLE001 - o relatório diz o que falhou
        relatorio = {"ok": False, "erro": repr(erro)}
    destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=1), encoding="utf-8")
    resultado.append(relatorio["ok"])
    janela.destroy()


def _pode_fechar(janela: Any, api: Api) -> bool:
    """Como a janela antiga: não fecha no meio de um processamento ou renomeação."""
    if not api.ocupado():
        return True
    janela.evaluate_js("window.sptaAviso && window.sptaAviso('Aguarde o término da operação "
                       "em andamento antes de fechar o SPTA.')")
    return False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    autoteste = Path(argv[argv.index("--autoteste") + 1]) if "--autoteste" in argv else None
    if argv and not autoteste:
        # --cli, --resumo, --pendencias...: o mesmo comportamento do SPTA.exe (a tarefa do
        # Agendador registrada pela interface web usa este executável)
        from spta.app import main as main_spta

        return main_spta(argv)
    try:
        import webview
    except ImportError:
        print("pywebview não instalado: python -m pip install pywebview", file=sys.stderr)
        return 1
    pagina = pasta_ui() / "index.html"
    if not pagina.is_file():
        print(f"Interface não encontrada: {pagina}", file=sys.stderr)
        return 1
    from spta import eventos, monitoramento

    eventos.registrar(eventos.INFO, eventos.APLICACAO_INICIO, f"SPTA {__version__} (web)",
                      acao="iniciar")
    api = Api()
    servico_monitor = monitoramento.ServicoMonitoramento()
    api.definir_servico_monitor(servico_monitor)
    janela = webview.create_window(TITULO_JANELA, url=str(pagina), js_api=api,
                                   width=LARGURA, height=ALTURA,
                                   min_size=(LARGURA_MINIMA, ALTURA_MINIMA), maximized=True,
                                   background_color=COR_FUNDO, text_select=False)
    api.definir_janela(janela)  # diálogos de pasta/arquivos
    janela.events.shown += lambda: pintar_barra_windows(_hwnd(janela))
    janela.events.loaded += lambda: ligar_arrastar_soltar(janela, api)  # arrastar e soltar
    janela.events.closing += lambda: _pode_fechar(janela, api)
    servico_monitor.iniciar()
    resultado: list[bool] = []
    if autoteste:
        janela.events.loaded += lambda: threading.Thread(
            target=_autoteste, args=(janela, autoteste, resultado), daemon=True).start()
    try:
        webview.start()
    finally:
        servico_monitor.parar()
    return 0 if not autoteste or resultado == [True] else 1


if __name__ == "__main__":
    sys.exit(main())
