"""=================================================================================================
 *  SPTA | tools/compare_ui.py — compara a interface nova (ui/index.html) com a referência visual
 *  Páginas   → ui/index.html × docs/referencia/padronizacao.html, servidas por um servidor local
 *              (as duas pelo mesmo endereço, como o pywebview serve a ui/)
 *  Tamanhos  → 1672x941 e 1280x720 (ou --tamanhos LxA ...), temas claro e escuro
 *  Saída     → em --saida (padrão tools/saida/, fora do git), por tamanho e tema:
 *              lado_a_lado_<tema>_<LxA>.png (referência | ui | diff) e diff_<tema>_<LxA>.png
 *  Diferença → pixelmatch (limiar 0,1, sem contar antisserrilhado): % de pixels diferentes na
 *              tela toda e por área (barra, menu, conteúdo, rodapé). Acima de --limite (1%) é
 *              listado e o script termina com código 1
 *  Uso       → python tools/compare_ui.py [--tamanhos 1672x941 1280x720] [--limite 1]
 *  Requisitos → python -m pip install playwright pixelmatch pillow (ferramenta de
 *              desenvolvimento, não vai no executável). Usa o Edge do Windows; sem ele, o
 *              Chromium do Playwright (python -m playwright install chromium)
 *  Obs: a referência carrega a Inter do Google Fonts, então a comparação precisa de internet;
 *       a ui/ não (fontes locais).
 *  ============================================================================================ """
from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops
from pixelmatch.contrib.PIL import pixelmatch
from playwright.sync_api import Browser, sync_playwright

RAIZ = Path(__file__).resolve().parents[1]
PAGINAS = {"referencia": "docs/referencia/padronizacao.html", "ui": "ui/index.html"}
TEMAS = {"claro": "light", "escuro": "dark"}
TAMANHOS_PADRAO = ("1672x941", "1280x720")
# Áreas da tela, pelos seletores da referência (a ui/ tem a mesma estrutura)
AREAS = {"barra": ".tb", "menu": "aside", "conteudo": "main", "rodape": ".foot"}


@dataclass
class Resultado:
    tema: str
    tamanho: str
    percentual: float
    areas: dict[str, float]


def _servir(raiz: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

    servidor = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Silencioso, directory=str(raiz)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}"


def _navegador(playwright) -> Browser:
    try:
        return playwright.chromium.launch(channel="msedge")
    except Exception:  # noqa: BLE001 - sem Edge: o Chromium do Playwright
        return playwright.chromium.launch()


def _capturar(navegador: Browser, url: str, largura: int, altura: int, tema: str,
              destino: Path) -> dict[str, tuple[int, int, int, int]]:
    contexto = navegador.new_context(viewport={"width": largura, "height": altura},
                                     device_scale_factor=1, color_scheme=tema)
    pagina = contexto.new_page()
    pagina.goto(url, wait_until="networkidle")
    pagina.evaluate("document.fonts.ready")
    pagina.wait_for_timeout(300)
    pagina.screenshot(path=str(destino))
    caixas = pagina.evaluate("""(areas) => Object.fromEntries(
      Object.entries(areas).map(([nome, sel]) => {
        const r = document.querySelector(sel)?.getBoundingClientRect();
        return [nome, r ? [r.left, r.top, r.right, r.bottom].map(Math.round) : null];
    }))""", AREAS)
    contexto.close()
    return caixas


def _percentual(mascara: Image.Image, caixa: tuple[int, int, int, int]) -> float:
    esquerda, topo, direita, base = (max(0, v) for v in caixa)
    direita, base = min(direita, mascara.width), min(base, mascara.height)
    if direita <= esquerda or base <= topo:
        return 0.0
    recorte = mascara.crop((esquerda, topo, direita, base))
    diferentes = sum(recorte.histogram()[1:])
    return 100 * diferentes / (recorte.width * recorte.height)


def comparar(tamanhos: list[str], saida: Path) -> list[Resultado]:
    saida.mkdir(parents=True, exist_ok=True)
    servidor, base = _servir(RAIZ)
    resultados = []
    try:
        with sync_playwright() as playwright:
            navegador = _navegador(playwright)
            for tamanho in tamanhos:
                largura, altura = (int(v) for v in tamanho.lower().split("x"))
                for tema, esquema in TEMAS.items():
                    arquivos, caixas = {}, {}
                    for nome, caminho in PAGINAS.items():
                        arquivos[nome] = saida / f"{nome}_{tema}_{tamanho}.png"
                        caixas[nome] = _capturar(navegador, f"{base}/{caminho}", largura, altura,
                                                 esquema, arquivos[nome])
                    referencia = Image.open(arquivos["referencia"]).convert("RGBA")
                    nova = Image.open(arquivos["ui"]).convert("RGBA")
                    diff = Image.new("RGBA", referencia.size)
                    diferentes = pixelmatch(referencia, nova, diff, threshold=0.1)
                    diff.save(saida / f"diff_{tema}_{tamanho}.png")
                    # máscara só com os pixels marcados em vermelho pelo pixelmatch
                    vermelho, verde, azul, _alfa = diff.split()
                    mascara = ImageChops.multiply(
                        vermelho.point(lambda v: 255 if v == 255 else 0),
                        ImageChops.lighter(verde, azul).point(lambda v: 255 if v == 0 else 0))
                    areas = {nome: round(_percentual(mascara, caixa), 3)
                             for nome, caixa in caixas["referencia"].items() if caixa}
                    lado = Image.new("RGB", (largura * 3, altura), "white")
                    for i, imagem in enumerate((referencia, nova, diff)):
                        lado.paste(imagem.convert("RGB"), (largura * i, 0))
                    lado.save(saida / f"lado_a_lado_{tema}_{tamanho}.png")
                    resultados.append(Resultado(tema, tamanho,
                                                round(100 * diferentes / (largura * altura), 3),
                                                areas))
            navegador.close()
    finally:
        servidor.shutdown()
    return resultados


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1].strip(" *"))
    parser.add_argument("--tamanhos", nargs="+", default=list(TAMANHOS_PADRAO))
    parser.add_argument("--limite", type=float, default=1.0, help="%% máximo de diferença")
    parser.add_argument("--saida", type=Path, default=RAIZ / "tools" / "saida")
    args = parser.parse_args(argumentos)
    resultados = comparar(args.tamanhos, args.saida)
    acima = []
    for r in resultados:
        situacao = "OK" if r.percentual < args.limite else "ACIMA DO LIMITE"
        areas = ", ".join(f"{nome} {valor}%" for nome, valor in r.areas.items())
        print(f"{r.tamanho:>9} {r.tema:<7} {r.percentual:6.3f}%  {situacao}  ({areas})")
        if r.percentual >= args.limite:
            acima.append(r)
    print(f"\nImagens em {args.saida}")
    if acima:
        print(f"{len(acima)} comparação(ões) com diferença de {args.limite}% ou mais.")
        return 1
    print(f"Todas abaixo de {args.limite}%.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
