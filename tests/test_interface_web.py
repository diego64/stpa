"""=================================================================================================
 *  SPTA | tests/test_interface_web — interface web (ui/ + main_web + ponte_web) fiel à referência
 *  Fidelidade → o CSS (fora as regras de fonte) e a marcação com os ícones SVG são cópia exata
 *               de docs/referencia/padronizacao.html, sem os botões "–□×" da barra; o JS
 *               mantém todas as linhas dela, exceto as alteradas de propósito (validação e drop
 *               com caminho real)
 *  Menu       → 12 itens nas seções Operação, Consultas e Sistema, logo e usuário no rodapé
 *  Offline    → nenhum arquivo de ui/ aponta para endereço externo; Inter 400 a 800 local
 *  Janela     → título e tamanhos do main_web.py; a ponte responde sem o pywebview instalado
 *  Obs: a comparação por imagem (Playwright, 1672x941) é feita à parte; aqui só o que é estável.
 *  ============================================================================================ """
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from spta import __version__
from spta.ponte_web import TITULO_JANELA, Api, pasta_ui

RAIZ = Path(__file__).resolve().parents[1]
REFERENCIA = RAIZ / "docs" / "referencia" / "padronizacao.html"
UI = pasta_ui()

pytestmark = pytest.mark.skipif(not REFERENCIA.is_file(), reason="referência visual ausente")


def _ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def _trecho(padrao: str, texto: str) -> str:
    return re.search(padrao, texto, re.DOTALL).group(1)


def test_estrutura_da_pasta_ui():
    assert UI == RAIZ / "ui"
    for relativo in ("index.html", "css/app.css", "js/app.js", "assets/fonts/OFL-Inter.txt",
                     "assets/fonts/Inter-latin.woff2", "assets/fonts/Inter-latin-ext.woff2"):
        assert (UI / relativo).is_file(), relativo


# Única diferença visual pedida: sem os botões "–□×" (a barra do Windows já tem os seus).
BOTOES_JANELA_HTML = "<span>–□×</span>"
BOTOES_JANELA_CSS = ".tb span:last-child{margin-left:auto;letter-spacing:18px;color:#bbb}"


def test_css_identico_a_referencia():
    css = _ler(UI / "css" / "app.css")
    sem_fontes = re.sub(r"^/\*.*?\*/\n|^@font-face\{[^\n]*\}\n", "", css,
                        flags=re.DOTALL | re.MULTILINE)
    referencia = _trecho(r"<style>\n(.*?)</style>", _ler(REFERENCIA))
    assert BOTOES_JANELA_CSS in referencia
    assert sem_fontes == referencia.replace(BOTOES_JANELA_CSS, "")


def test_fonte_inter_local_em_todos_os_pesos():
    css = _ler(UI / "css" / "app.css")
    regras = re.findall(r"@font-face\{[^\n]*\}", css)
    pesos = {int(p) for p in re.findall(r"font-weight:(\d+)", "".join(regras))}
    assert pesos == {400, 500, 600, 700, 800}
    for regra in regras:
        arquivo = _trecho(r'url\("\.\./([^"]+)"\)', regra)
        assert (UI / arquivo).is_file(), arquivo


def test_marcacao_e_icones_identicos_a_referencia():
    corpo_ref = _trecho(r"<body>\n(.*?)<script>\n", _ler(REFERENCIA))
    corpo_ui = _trecho(r"<body>\n(.*?)<script src=", _ler(UI / "index.html"))
    assert BOTOES_JANELA_HTML in corpo_ref and "–□×" not in corpo_ui
    assert corpo_ui == corpo_ref.replace(BOTOES_JANELA_HTML, "")
    assert len(re.findall(r"<symbol ", corpo_ui)) == 28


# Linhas do <script> da referência que mudaram de propósito (validação, drop com caminho real e
# o menu, que agora abre as telas de verdade).
JS_ALTERADO = ("function add(list){", ' p.addEventListener("drop",', '$("side").onclick=')


def test_js_mantem_a_referencia():
    """Todas as linhas da referência, na mesma ordem, exceto as alteradas de propósito
    (inclui o realce da dropzone: dragenter/dragover/dragleave e a classe "over")."""
    js_ref = _trecho(r"<script>\n(.*?)</script>", _ler(REFERENCIA)).splitlines()
    linhas_ui = _ler(UI / "js" / "app.js").splitlines()
    alteradas = [linha for linha in js_ref if linha.startswith(JS_ALTERADO)]
    assert len(alteradas) == len(JS_ALTERADO)
    posicao = 0
    for linha in js_ref:
        if linha in alteradas:
            continue
        posicao = linhas_ui.index(linha, posicao) + 1  # ValueError = linha sumiu ou fora de ordem
    realce = [linha for linha in js_ref if 'classList.add("over")' in linha
              or 'classList.remove("over")' in linha]
    assert len(realce) == 2 and all(linha in linhas_ui for linha in realce)


def test_menu_logo_e_usuario():
    js = _ler(UI / "js" / "app.js")
    secoes = dict(re.findall(r'\["(OPERAÇÃO|CONSULTAS|SISTEMA)",\[(.*?)\]\]', js))
    itens = {secao: re.findall(r'\["([^"]+)","\w+"', bloco) for secao, bloco in secoes.items()}
    assert itens == {
        "OPERAÇÃO": ["Arquivos bancários", "Renomear PDF", "Agendamento", "Monitoramento"],
        "CONSULTAS": ["Histórico", "Lançamentos", "Contas", "Painel", "Logs"],
        "SISTEMA": ["Layouts", "Configurações", "Ajuda"],
    }
    assert '<div class="brand"><div class="lg"></div>' in js
    assert '<div class="user"><div class="av"></div><div>Operador<small>Financeiro</small>' in js


def test_tudo_offline():
    for arquivo in UI.rglob("*"):
        if arquivo.suffix in {".html", ".css", ".js"}:
            texto = _ler(arquivo)
            assert not re.search(r"(?:src|href|url)\s*[=(]\s*[\"']?(?:https?:)?//", texto), \
                arquivo.name


def test_janela_e_ponte():
    spec = importlib.util.spec_from_file_location("main_web", RAIZ / "main_web.py")
    main_web = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = main_web
    spec.loader.exec_module(main_web)
    assert TITULO_JANELA == "Padronização de Arquivos"
    assert (main_web.LARGURA, main_web.ALTURA) == (1280, 800)
    assert (main_web.LARGURA_MINIMA, main_web.ALTURA_MINIMA) == (1000, 640)
    assert Api().versao() == {"versao": __version__, "titulo": TITULO_JANELA}
    assert _trecho(r"<title>(.*?)</title>", _ler(UI / "index.html")) == TITULO_JANELA


def test_cor_da_barra_do_windows():
    spec = importlib.util.spec_from_file_location("main_web", RAIZ / "main_web.py")
    main_web = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = main_web
    spec.loader.exec_module(main_web)
    assert main_web._colorref("#0F1211") == 0x0011120F  # COLORREF = 0x00BBGGRR
    assert main_web.pintar_barra_windows(0) is False   # sem janela: não faz nada


def test_autoteste_reprova_recurso_externo():
    spec = importlib.util.spec_from_file_location("main_web", RAIZ / "main_web.py")
    main_web = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = main_web
    spec.loader.exec_module(main_web)
    bom = {"titulo": TITULO_JANELA, "fontes": [True] * 5, "menu": 12, "externos": [],
           "recursos": ["http://127.0.0.1:1/css/app.css"], "url": "http://127.0.0.1:1/index.html",
           "telas": {n: n for n in ("Arquivos bancários", "Renomear PDF", "Agendamento",
                                    "Monitoramento", "Histórico", "Lançamentos", "Contas",
                                    "Painel", "Logs", "Layouts", "Configurações", "Ajuda")},
           "erros": []}
    assert main_web._avaliar_autoteste(bom)
    assert not main_web._avaliar_autoteste({**bom, "erros": ["TypeError: x"]})
    assert not main_web._avaliar_autoteste(
        {**bom, "telas": {**bom["telas"], "Painel": "Painel + falha"}})
    assert not main_web._avaliar_autoteste({**bom, "externos": ["https://fonts.googleapis.com/x"]})
    assert not main_web._avaliar_autoteste({**bom, "fontes": [True, False, True, True, True]})
