"""=================================================================================================
 *  SPTA | interface/sistema — abrir pastas e arquivos no Windows Explorer
 *  abrir_local → abre a pasta do arquivo com ele já selecionado (explorer /select)
 *  Retorna False quando o caminho não existe ou o sistema não é Windows (a tela avisa)
 *  ============================================================================================ """
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def abrir_local(caminho: Path) -> bool:
    """Abre o Explorer mostrando ``caminho`` (arquivo selecionado) ou a pasta em si."""
    if sys.platform != "win32":
        return False
    if caminho.is_file():
        subprocess.Popen(["explorer", f"/select,{caminho}"])  # noqa: S603, S607
        return True
    if caminho.is_dir():
        os.startfile(caminho)  # noqa: S606 - abre a pasta no Explorer
        return True
    return False
