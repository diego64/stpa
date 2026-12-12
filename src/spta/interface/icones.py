"""=================================================================================================
 *  SPTA | interface/icones — ícones pela fonte nativa do Windows
 *  Fonte → Segoe Fluent Icons (Windows 11) ou Segoe MDL2 Assets (Windows 10)
 *  Obs: sem dependências nem imagens; sem a fonte, glifo() devolve texto vazio e os
 *       componentes mostram só o texto.
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

FAMILIAS_ICONE = ("Segoe Fluent Icons", "Segoe MDL2 Assets")

GLIFOS = {
    "bloqueado": "",
    "anterior": "",
    "proximo": "",
    "importar": "",
    "visualizar": "",
    "processamento": "",
    "historico": "",
    "layouts": "",
    "configuracoes": "",
    "logs": "",
    "ajuda": "",
    "pasta": "",
    "arquivo": "",
    "processar": "",
    "reanalisar": "",
    "pesquisa": "",
    "filtro": "",
    "sucesso": "",
    "erro": "",
    "aviso": "",
    "status": "",
    "copiar": "",
    "abrir": "",
    "info": "",
    "fechar": "",
    "documentos": "",
    "banco": "\ue825",
    "marcado": "\ue73e",
    "menu": "\ue700",  # GlobalNavButton (menu hamb\u00farguer)
    "lua": "\ue708",   # QuietHours (ativar tema escuro)
    "sol": "\ue706",   # Brightness (voltar ao tema claro)
    "desfazer": "\ue7a7",  # Undo
    "favorito": "\ue734",  # FavoriteStar
    "exportar": "\ue896",  # Download
    "adicionar": "\ue710",  # Add
    "editar": "\ue70f",  # Edit
    "excluir": "\ue74d",  # Delete
    "ativar": "\ue73e",  # CheckMark
    "monitor": "\ue7b3",  # RedEye (monitoramento)
    "iniciar": "\ue768",  # Play
    "pausar": "\ue769",  # Pause
    "renomear": "\ue8ac",  # Rename (renomear PDF)
    "pdf": "\uea90",  # PDF (item Renomear PDF do menu)
    "agendamento": "\ue787",  # Calendar (Agendador de Tarefas)
    "lancamentos": "\ue8ef",  # Calculator (lan\u00e7amentos e saldos)
    "contas": "\ue716",  # People (cadastro de contas e empresas)
    "painel": "",  # AreaChart
    "relogio": "",  # Clock (aguardando)
    "sincronizar": "",  # Sync (analisando/processando)
}

_estado: dict[str, str | None] = {"familia": None}
_fontes: dict[int, tkfont.Font] = {}


def inicializar(root: tk.Misc) -> None:
    instaladas = set(tkfont.families(root))
    _estado["familia"] = next((f for f in FAMILIAS_ICONE if f in instaladas), None)
    _fontes.clear()


def disponivel() -> bool:
    return _estado["familia"] is not None


def glifo(nome: str) -> str:
    return GLIFOS[nome] if disponivel() else ""


def fonte_icone(tamanho: int = 11) -> tkfont.Font:
    if tamanho not in _fontes:
        _fontes[tamanho] = tkfont.Font(family=_estado["familia"] or "TkDefaultFont",
                                       size=tamanho)
    return _fontes[tamanho]
