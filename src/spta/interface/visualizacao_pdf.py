"""=================================================================================================
 *  SPTA | interface/visualizacao_pdf — 1ª página do PDF como imagem e texto (opcional)
 *  Biblioteca → pypdfium2 (Apache-2.0/BSD-3, opcional). Sem ela, disponivel() é False e a tela
 *               mostra uma mensagem com o botão "Abrir PDF"; nada mais muda. É carregada só
 *               na 1ª visualização (~130 ms a menos na abertura do SPTA)
 *  renderizar → imagem PPM (o tk.PhotoImage lê direto, sem Pillow) na largura pedida
 *  texto      → texto da 1ª página (para sugerir NF, contrato e CNPJ)
 *  Cache      → as últimas visualizações (chave: caminho, data de alteração, tamanho, largura)
 *  Fila       → Trabalhador: uma thread só para o PDF; só o pedido mais recente interessa
 *               (os anteriores são descartados). O Tk só é usado na thread da interface: o
 *               resultado é lido por after()
 *  Erros      → PDF protegido por senha, danificado ou sem páginas viram mensagem amigável
 *  ============================================================================================ """
from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

_NAO_CARREGADA = object()
# Dependência opcional, carregada só na 1ª visualização (custa ~130 ms; fora da abertura).
_pdfium = _NAO_CARREGADA


def _biblioteca():
    """pypdfium2, ou None se não estiver instalada (qualquer falha de importação)."""
    global _pdfium
    if _pdfium is _NAO_CARREGADA:
        try:
            import pypdfium2
        except Exception:  # noqa: BLE001 - qualquer falha de importação = sem visualização
            pypdfium2 = None
        _pdfium = pypdfium2
    return _pdfium

LIMITE_CACHE = 24
LIMITE_TEXTO = 20_000
MENSAGEM_SEM_BIBLIOTECA = ("A visualização precisa do componente opcional pypdfium2, que não "
                           "está instalado. Use \"Abrir PDF\" para ver o arquivo.")


def disponivel() -> bool:
    return _biblioteca() is not None


@dataclass(frozen=True)
class Visualizacao:
    ppm: bytes = b""
    largura: int = 0
    altura: int = 0
    paginas: int = 0
    texto: str = ""
    erro: str = ""


def _mensagem(erro: BaseException) -> str:
    texto = str(erro).lower()
    if "password" in texto or "senha" in texto:
        return "PDF protegido por senha: não é possível visualizar aqui."
    if "format" in texto or "corrupt" in texto or "damaged" in texto or "data" in texto:
        return "O PDF parece danificado ou não é um PDF válido."
    if isinstance(erro, OSError):
        return f"Não foi possível abrir o arquivo: {erro}"
    return f"Não foi possível visualizar o PDF: {erro}"


def _para_ppm(bitmap) -> tuple[bytes, int, int]:
    largura, altura, passo = bitmap.width, bitmap.height, bitmap.stride
    dados = memoryview(bitmap.buffer).cast("B")
    linha = largura * 3
    if passo == linha:
        corpo = bytes(dados[:linha * altura])
    else:
        corpo = b"".join(bytes(dados[y * passo:y * passo + linha]) for y in range(altura))
    return f"P6 {largura} {altura} 255\n".encode("ascii") + corpo, largura, altura


def gerar(caminho: Path, largura: int, com_texto: bool = True) -> Visualizacao:
    """Renderiza a 1ª página na largura dada (pixels). Roda fora da thread da interface."""
    pdfium = _biblioteca()
    if pdfium is None:
        return Visualizacao(erro=MENSAGEM_SEM_BIBLIOTECA)
    documento = None
    try:
        documento = pdfium.PdfDocument(str(caminho))
        paginas = len(documento)
        if not paginas:
            return Visualizacao(erro="O PDF não tem páginas.")
        pagina = documento[0]
        largura_pt = pagina.get_width() or 1
        escala = max(0.05, min(4.0, largura / largura_pt))
        bitmap = pagina.render(scale=escala, rev_byteorder=True)
        ppm, w, h = _para_ppm(bitmap)
        texto = ""
        if com_texto:
            pagina_texto = pagina.get_textpage()
            texto = pagina_texto.get_text_range()[:LIMITE_TEXTO]
            pagina_texto.close()
        bitmap.close()
        pagina.close()
        return Visualizacao(ppm, w, h, paginas, texto)
    except Exception as erro:  # noqa: BLE001 - PDF protegido/danificado não derruba a tela
        return Visualizacao(erro=_mensagem(erro))
    finally:
        if documento is not None:
            documento.close()


def _chave(caminho: Path, largura: int) -> tuple | None:
    try:
        info = caminho.stat()
    except OSError:
        return None
    return (str(caminho).casefold(), info.st_mtime_ns, info.st_size, largura)


class Trabalhador:
    """Gera visualizações numa thread própria, com cache; entrega na thread do Tk."""

    def __init__(self, agendar: Callable[[int, Callable[[], None]], object]) -> None:
        self._agendar = agendar  # ex.: widget.after
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="spta-pdf")
        self._cache: OrderedDict[tuple, Visualizacao] = OrderedDict()
        self._trava = threading.Lock()
        self._pedido = 0

    def pedir(self, caminho: Path, largura: int,
              entregar: Callable[[Visualizacao], None]) -> bool:
        """Pede a visualização; True se veio do cache (``entregar`` já foi chamado)."""
        self._pedido += 1
        numero = self._pedido
        chave = _chave(caminho, largura)
        with self._trava:
            pronta = self._cache.get(chave) if chave else None
        if pronta is not None:
            entregar(pronta)
            return True
        futuro = self._pool.submit(self._gerar, caminho, largura, chave, numero)
        self._acompanhar(futuro, numero, entregar)
        return False

    def _gerar(self, caminho: Path, largura: int, chave: tuple | None,
               numero: int) -> Visualizacao | None:
        if numero != self._pedido:  # já pediram outro: não gasta tempo com este
            return None
        resultado = gerar(caminho, largura)
        if chave is not None and not resultado.erro:
            with self._trava:
                self._cache[chave] = resultado
                self._cache.move_to_end(chave)
                while len(self._cache) > LIMITE_CACHE:
                    self._cache.popitem(last=False)
        return resultado

    def _acompanhar(self, futuro: Future, numero: int,
                    entregar: Callable[[Visualizacao], None]) -> None:
        def conferir() -> None:
            if not futuro.done():
                self._agendar(60, conferir)
                return
            resultado = futuro.result()
            if resultado is not None and numero == self._pedido:
                entregar(resultado)
        self._agendar(60, conferir)

    def encerrar(self) -> None:
        self._pedido += 1
        self._pool.shutdown(wait=False, cancel_futures=True)
