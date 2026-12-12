"""=================================================================================================
 *  SPTA | interface/arrastar_soltar — arrastar arquivos e pastas do Explorer para a janela
 *  Como     → alvo OLE (IDropTarget) do Windows feito com ctypes, sem dependências
 *  Zonas    → registrar_zona(widget, ao_soltar, ao_destacar): o item sob o mouse é a zona
 *             (ou um filho dela); fora das zonas o cursor mostra "proibido"
 *  Destaque → ao_destacar(True/False) enquanto o arraste passa sobre a zona
 *  REGRA    → os métodos chamados pelo Windows NÃO podem usar o Tk: rodam dentro do laço de
 *             eventos do Tcl e derrubam o Python (Fatal Python error: PyEval_RestoreThread).
 *             Eles só usam Win32 e guardam o estado; um after() do Tk aplica o destaque e
 *             entrega os arquivos soltos, já no contexto seguro.
 *  Limite   → o Windows bloqueia arrastar de um programa comum para o SPTA aberto
 *             "como administrador" (UIPI); nesse caso use os botões de seleção.
 *  Obs: fora do Windows (ou se o OLE falhar) ativar() devolve None e nada muda na tela.
 *  ============================================================================================ """
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
import uuid
from collections.abc import Callable
from dataclasses import dataclass

INTERVALO_MS = 40               # frequência com que o Tk aplica o estado do arraste
S_OK = 0
E_NOINTERFACE = -2147467262     # 0x80004002
DRAGDROP_E_ALREADYREGISTERED = -2147221247  # 0x80040101
DROPEFFECT_NONE, DROPEFFECT_COPY = 0, 1
CF_HDROP, DVASPECT_CONTENT, TYMED_HGLOBAL = 15, 1, 1
_IID_IUNKNOWN = uuid.UUID("00000000-0000-0000-C000-000000000046").bytes_le
_IID_IDROPTARGET = uuid.UUID("00000122-0000-0000-C000-000000000046").bytes_le
_ATRIBUTO_ROOT = "_spta_alvo_arrastar"


@dataclass
class _Zona:
    widget: tk.Misc
    hwnd: int
    ao_soltar: Callable[[list[str]], None]
    ao_destacar: Callable[[bool], None]
    habilitada: Callable[[], bool]


def _ponto(valor: int) -> tuple[int, int]:
    """POINTL passado por valor chega como um inteiro de 64 bits (x nos 32 bits baixos)."""
    x = valor & 0xFFFFFFFF
    return (x - (1 << 32) if x >= 1 << 31 else x), valor >> 32


if sys.platform == "win32":
    from ctypes import wintypes

    _HRESULT = ctypes.c_long
    _ole32, _shell32, _user32 = ctypes.windll.ole32, ctypes.windll.shell32, ctypes.windll.user32
    _ole32.OleInitialize.argtypes = [ctypes.c_void_p]
    _ole32.RegisterDragDrop.argtypes = [wintypes.HWND, ctypes.c_void_p]
    _ole32.RegisterDragDrop.restype = _HRESULT
    _ole32.RevokeDragDrop.argtypes = [wintypes.HWND]
    _ole32.ReleaseStgMedium.argtypes = [ctypes.c_void_p]
    _shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p,
                                        wintypes.UINT]
    _shell32.DragQueryFileW.restype = wintypes.UINT
    _user32.WindowFromPoint.argtypes = [wintypes.POINT]
    _user32.WindowFromPoint.restype = wintypes.HWND
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND

    _QI = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.POINTER(ctypes.c_void_p))
    _REF = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)
    _ENTRAR = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                                 ctypes.c_int64, ctypes.POINTER(wintypes.DWORD))
    _SOBRE = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int64,
                                ctypes.POINTER(wintypes.DWORD))
    _SAIR = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p)

    class _FORMATETC(ctypes.Structure):
        _fields_ = [("cfFormat", ctypes.c_ushort), ("ptd", ctypes.c_void_p),
                    ("dwAspect", wintypes.DWORD), ("lindex", ctypes.c_long),
                    ("tymed", wintypes.DWORD)]

    class _STGMEDIUM(ctypes.Structure):
        _fields_ = [("tymed", wintypes.DWORD), ("hGlobal", ctypes.c_void_p),
                    ("pUnkForRelease", ctypes.c_void_p)]

    _GETDATA = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, ctypes.POINTER(_FORMATETC),
                                  ctypes.POINTER(_STGMEDIUM))

    class _VTABELA(ctypes.Structure):
        _fields_ = [("QueryInterface", _QI), ("AddRef", _REF), ("Release", _REF),
                    ("DragEnter", _ENTRAR), ("DragOver", _SOBRE), ("DragLeave", _SAIR),
                    ("Drop", _ENTRAR)]

    class _OBJETO(ctypes.Structure):
        _fields_ = [("vtabela", ctypes.POINTER(_VTABELA))]

    def _arquivos_do_objeto(dados: int | None) -> list[str]:
        """Lista de caminhos (CF_HDROP) de um IDataObject. Só Win32: seguro no callback."""
        if not dados:
            return []
        vtabela = ctypes.cast(dados, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        obter = _GETDATA(vtabela[3])  # IDataObject::GetData
        formato = _FORMATETC(CF_HDROP, None, DVASPECT_CONTENT, -1, TYMED_HGLOBAL)
        meio = _STGMEDIUM()
        if obter(dados, ctypes.byref(formato), ctypes.byref(meio)) != S_OK:
            return []
        try:
            total = _shell32.DragQueryFileW(meio.hGlobal, 0xFFFFFFFF, None, 0)
            caminhos = []
            for indice in range(total):
                tamanho = _shell32.DragQueryFileW(meio.hGlobal, indice, None, 0) + 1
                buffer = ctypes.create_unicode_buffer(tamanho)
                _shell32.DragQueryFileW(meio.hGlobal, indice, buffer, tamanho)
                caminhos.append(buffer.value)
            return caminhos
        finally:
            _ole32.ReleaseStgMedium(ctypes.byref(meio))


class AlvoArrastar:
    """Um por janela principal. Use ativar(root) e registrar_zona(...)."""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._zonas: list[_Zona] = []
        # estado escrito pelos callbacks do Windows e lido pelo laço after() do Tk
        self._arquivos: list[str] = []
        self._hwnd_sob_mouse: int | None = None   # hwnd da zona sob o mouse (ou None)
        self._entregas: list[tuple[int, list[str]]] = []
        self._destacada: int | None = None        # zona com destaque aplicado (Tk)
        self._hwnd_janela = int(root.wm_frame(), 16)
        self._criar_objeto_com()
        resultado = _ole32.RegisterDragDrop(self._hwnd_janela, ctypes.addressof(self._objeto))
        if resultado not in (S_OK, DRAGDROP_E_ALREADYREGISTERED):
            raise OSError(f"RegisterDragDrop falhou (0x{resultado & 0xFFFFFFFF:08X})")
        self._laco = root.after(INTERVALO_MS, self._aplicar)
        root.bind("<Destroy>", self._ao_destruir, add="+")

    # --- API (thread do Tk) ------------------------------------------------ #
    def registrar_zona(self, widget: tk.Misc, ao_soltar: Callable[[list[str]], None],
                       ao_destacar: Callable[[bool], None],
                       habilitada: Callable[[], bool] = lambda: True) -> None:
        self._zonas = [z for z in self._zonas if self._existe(z.widget)]
        self._zonas.append(_Zona(widget, int(widget.winfo_id()), ao_soltar, ao_destacar,
                                 habilitada))

    # --- objeto COM -------------------------------------------------------- #
    def _criar_objeto_com(self) -> None:
        self._vtabela = _VTABELA(_QI(self._query_interface), _REF(lambda _s: 1),
                                 _REF(lambda _s: 1), _ENTRAR(self._drag_enter),
                                 _SOBRE(self._drag_over), _SAIR(self._drag_leave),
                                 _ENTRAR(self._drop))
        self._objeto = _OBJETO(ctypes.pointer(self._vtabela))

    def _query_interface(self, _this, iid, saida) -> int:
        if ctypes.string_at(iid, 16) in (_IID_IUNKNOWN, _IID_IDROPTARGET):
            saida[0] = ctypes.addressof(self._objeto)
            return S_OK
        saida[0] = None
        return E_NOINTERFACE

    # Os quatro métodos abaixo são chamados pelo Windows: NADA de Tk aqui (ver cabeçalho).
    def _zona_no_ponto(self, ponto: int) -> int | None:
        x, y = _ponto(ponto)
        hwnd = _user32.WindowFromPoint(wintypes.POINT(x, y))
        alvos = {z.hwnd for z in self._zonas}
        while hwnd:
            if hwnd in alvos:
                return hwnd
            hwnd = _user32.GetParent(hwnd)
        return None

    def _efeito(self, permitido: int) -> int:
        if self._hwnd_sob_mouse is None or not permitido & DROPEFFECT_COPY:
            return DROPEFFECT_NONE
        return DROPEFFECT_COPY

    def _drag_enter(self, _this, dados, _teclas, ponto, efeito) -> int:
        try:
            self._arquivos = _arquivos_do_objeto(dados)
            self._hwnd_sob_mouse = self._zona_no_ponto(ponto) if self._arquivos else None
            efeito[0] = self._efeito(efeito[0])
        except Exception:  # noqa: BLE001 - uma exceção aqui não pode chegar ao Windows
            efeito[0] = DROPEFFECT_NONE
        return S_OK

    def _drag_over(self, _this, _teclas, ponto, efeito) -> int:
        try:
            self._hwnd_sob_mouse = self._zona_no_ponto(ponto) if self._arquivos else None
            efeito[0] = self._efeito(efeito[0])
        except Exception:  # noqa: BLE001
            efeito[0] = DROPEFFECT_NONE
        return S_OK

    def _drag_leave(self, _this) -> int:
        self._hwnd_sob_mouse, self._arquivos = None, []
        return S_OK

    def _drop(self, _this, dados, _teclas, ponto, efeito) -> int:
        try:
            arquivos = _arquivos_do_objeto(dados) or self._arquivos
            zona = self._zona_no_ponto(ponto)
            if zona is not None and arquivos:
                self._entregas.append((zona, arquivos))
                efeito[0] = DROPEFFECT_COPY
            else:
                efeito[0] = DROPEFFECT_NONE
        except Exception:  # noqa: BLE001
            efeito[0] = DROPEFFECT_NONE
        self._hwnd_sob_mouse, self._arquivos = None, []
        return S_OK

    # --- laço do Tk: aqui o Tk pode ser usado ------------------------------- #
    @staticmethod
    def _existe(widget: tk.Misc) -> bool:
        try:
            return bool(widget.winfo_exists())
        except tk.TclError:
            return False

    def _zona(self, hwnd: int | None) -> _Zona | None:
        return next((z for z in self._zonas if z.hwnd == hwnd and self._existe(z.widget)), None)

    def _aplicar(self) -> None:
        try:
            desejada = self._zona(self._hwnd_sob_mouse)
            if desejada is not None and not desejada.habilitada():
                desejada = None
            novo = desejada.hwnd if desejada else None
            if novo != self._destacada:
                if (anterior := self._zona(self._destacada)) is not None:
                    anterior.ao_destacar(False)
                if desejada is not None:
                    desejada.ao_destacar(True)
                self._destacada = novo
            entregas, self._entregas = self._entregas, []
            for hwnd, arquivos in entregas:
                if (zona := self._zona(hwnd)) is not None and zona.habilitada():
                    zona.ao_soltar(arquivos)
        finally:
            if self._existe(self._root):
                self._laco = self._root.after(INTERVALO_MS, self._aplicar)

    def _ao_destruir(self, evento: tk.Event) -> None:
        if evento.widget is self._root:
            _ole32.RevokeDragDrop(self._hwnd_janela)


def ativar(root: tk.Tk) -> AlvoArrastar | None:
    """Liga o arrastar e soltar na janela (uma vez). None se não for possível."""
    if sys.platform != "win32":
        return None
    if (alvo := getattr(root, _ATRIBUTO_ROOT, None)) is not None:
        return alvo
    try:
        root.update_idletasks()  # a moldura (wm frame) precisa existir
        resultado = _ole32.OleInitialize(None)
        if resultado < 0:
            return None
        alvo = AlvoArrastar(root)
    except (OSError, tk.TclError, AttributeError, ValueError):
        return None
    setattr(root, _ATRIBUTO_ROOT, alvo)
    return alvo


def alvo_de(widget: tk.Misc) -> AlvoArrastar | None:
    try:
        return getattr(widget.winfo_toplevel(), _ATRIBUTO_ROOT, None)
    except tk.TclError:
        return None


def registrar_zona(widget: tk.Misc, ao_soltar: Callable[[list[str]], None],
                   ao_destacar: Callable[[bool], None],
                   habilitada: Callable[[], bool] = lambda: True) -> bool:
    """Devolve False (sem erro) se o arrastar e soltar não estiver ativo nesta janela."""
    alvo = alvo_de(widget)
    if alvo is None:
        return False
    alvo.registrar_zona(widget, ao_soltar, ao_destacar, habilitada)
    return True
