"""=================================================================================================
 *  SPTA | paginas/layouts — modelo de arquivo de cada banco (spta.bancos.BANCOS)
 *  Conteúdo → título e posições vêm do cabeçalho de cada módulo de leitor
 *  ============================================================================================ """
from __future__ import annotations

import re
import sys
import tkinter as tk
from dataclasses import dataclass

from spta.bancos import BANCO_PADRAO, BANCOS, Banco
from spta.interface import tema
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import (
    MARGEM_PAGINA,
    cabecalho_pagina,
    paragrafo,
    titulo_secao,
)
from spta.interface.tema import px

SEM_FORMATO = ("Formato do arquivo ainda não cadastrado: por enquanto só o código do banco. "
               "Nenhum arquivo é reconhecido para este banco.")


@dataclass(frozen=True)
class DescricaoLayout:
    ordem: int
    nome: str
    titulo: str
    detalhes: str
    modulo: str


RE_LINHA_DE_MOLDURA = re.compile(r'^[\s*"]*=+[\s*"]*$')
RE_PREFIXO_DO_CABECALHO = re.compile(r"^\s*\*(?: {1,2})?")  # Python 3.13+ remove o recuo
SEPARADOR_DO_TITULO = " — "


def ler_cabecalho(documentacao: str | None) -> tuple[str, str]:
    """Separa (título, detalhes) do cabeçalho em banner (moldura de "=" e linhas " *  ").

    No título, o texto depois do primeiro " — " é a descrição do layout.
    """
    linhas = [RE_PREFIXO_DO_CABECALHO.sub("", linha, count=1).rstrip()
              for linha in (documentacao or "").splitlines()
              if not RE_LINHA_DE_MOLDURA.match(linha)]
    while linhas and not linhas[0].strip():
        linhas.pop(0)
    if not linhas:
        return "", ""
    titulo = linhas[0].strip()
    _, separador, descricao = titulo.partition(SEPARADOR_DO_TITULO)
    return (descricao if separador else titulo), "\n".join(linhas[1:]).strip("\n")


def layouts_registrados(banco: Banco = BANCO_PADRAO) -> list[DescricaoLayout]:
    descricoes = []
    for ordem, ler in enumerate(banco.leitores, start=1):
        modulo = sys.modules[ler.__module__]
        titulo, detalhes = ler_cabecalho(modulo.__doc__)
        descricoes.append(DescricaoLayout(ordem, getattr(modulo, "LAYOUT", modulo.__name__),
                                          titulo, detalhes, modulo.__name__))
    return descricoes


class PaginaLayouts(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        conteudo = area.conteudo
        cabecalho_pagina(conteudo, "Layouts",
                         "Modelo de arquivo de cada banco: formatos reconhecidos, na ordem em "
                         "que são testados. O resultado é o mesmo para todos os bancos.").pack(
            fill="x", padx=px(MARGEM_PAGINA), pady=(px(24), px(16)))
        for banco in BANCOS:
            titulo_secao(conteudo, f"{banco.nome} (código {banco.compe})", "banco",
                         fundo=tema.FUNDO).pack(anchor="w", padx=px(MARGEM_PAGINA),
                                                 pady=(px(4), px(10)))
            if not banco.tem_formato:
                paragrafo(conteudo, SEM_FORMATO, cor=tema.TEXTO_SECUNDARIO, fundo=tema.FUNDO).pack(
                    fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
            for layout in layouts_registrados(banco):
                self._cartao_layout(conteudo, layout).pack(fill="x", padx=px(MARGEM_PAGINA),
                                                            pady=(0, px(14)))

    @staticmethod
    def _cartao_layout(pai: tk.Misc, layout: DescricaoLayout) -> Cartao:
        cartao = Cartao(pai)
        corpo = cartao.conteudo
        topo = tk.Frame(corpo, bg=tema.BRANCO)
        topo.pack(fill="x")
        tk.Label(topo, text=layout.nome, bg=tema.AZUL_CLARO, fg=tema.AZUL_ESCURO,
                 font=tema.fonte("mono_destaque"), padx=px(10), pady=px(3)).pack(side="left")
        tk.Label(topo, text=layout.titulo, bg=tema.BRANCO, fg=tema.TEXTO,
                 font=tema.fonte("secao")).pack(side="left", padx=px(12))
        tk.Label(topo, text=f"{layout.ordem}º na identificação", bg=tema.BRANCO,
                 fg=tema.TEXTO_SECUNDARIO, font=tema.fonte("pequeno")).pack(side="right")
        if layout.detalhes:
            paragrafo(corpo, layout.detalhes, fonte="mono", cor=tema.TEXTO_SECUNDARIO,
                      largura=980).pack(fill="x", pady=(px(12), 0))
        tk.Label(corpo, text=f"Módulo: {layout.modulo}", bg=tema.BRANCO,
                 fg=tema.TEXTO_DESABILITADO, font=tema.fonte("pequeno"), anchor="w").pack(
            fill="x", pady=(px(10), 0))
        return cartao
