"""=================================================================================================
 *  SPTA | interface/identidade_bancos — cadastro central da aparência de cada banco
 *  FichaBanco → código, nome, COMPE, layouts (de spta.bancos) + cor, iniciais e logo (daqui)
 *  IDENTIDADES → um item por banco: cor do selo, cor das iniciais sobre ele e logo opcional
 *  Logo       → PNG pequeno (até 20 x 20 px a 100%) em interface/assets/bancos/<arquivo>;
 *               sem o arquivo, o selo mostra as iniciais na cor do banco
 *  Novo banco → cadastre em spta.bancos.BANCOS; aqui é opcional (sem item, cor neutra e
 *               iniciais do nome)
 *  Muitos bancos → bancos_visiveis(): até LIMITE_VISIVEIS na linha; o resto vai para
 *               "Mais bancos" (o selecionado sempre fica visível)
 *  Obs: só apresentação; as regras de leitura continuam em spta.bancos e spta.leitores.
 *  ============================================================================================ """
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from spta.bancos import BANCOS, Banco

PASTA_LOGOS = Path(__file__).parent / "assets" / "bancos"
LIMITE_VISIVEIS = 6
COR_PADRAO, COR_TEXTO_PADRAO = "#475467", "#FFFFFF"


@dataclass(frozen=True)
class IdentidadeBanco:
    cor: str                # fundo do selo (#RRGGBB)
    cor_texto: str          # iniciais sobre o selo: contraste >= 4.5 (conferido nos testes)
    iniciais: str
    logo: str = ""          # arquivo em PASTA_LOGOS (opcional)


IDENTIDADES: dict[str, IdentidadeBanco] = {
    "bb": IdentidadeBanco("#F8D117", "#1A3A8F", "BB", logo="bb.png"),
    "itau": IdentidadeBanco("#EC7000", "#13235B", "IT", logo="itau.png"),
    "bradesco": IdentidadeBanco("#CC092F", "#FFFFFF", "BR", logo="bradesco.png"),
    "caixa": IdentidadeBanco("#005CA9", "#FFFFFF", "CX", logo="caixa.png"),
}


@dataclass(frozen=True)
class FichaBanco:
    codigo: str
    nome: str
    compe: str
    layouts: tuple[str, ...]
    tem_formato: bool
    cor: str
    cor_texto: str
    iniciais: str
    logo: Path | None       # só quando o arquivo existe

    @property
    def termos_busca(self) -> str:
        return f"{self.nome} {self.codigo} {self.compe} {self.iniciais}".casefold()


def iniciais_do_nome(nome: str) -> str:
    palavras = [p for p in nome.split() if p[:1].isalnum() and p.lower() not in ("de", "do", "da")]
    if len(palavras) >= 2:
        return (palavras[0][0] + palavras[1][0]).upper()
    return nome[:2].upper() or "?"


def ficha(banco: Banco) -> FichaBanco:
    identidade = IDENTIDADES.get(banco.codigo)
    if identidade is None:
        identidade = IdentidadeBanco(COR_PADRAO, COR_TEXTO_PADRAO, iniciais_do_nome(banco.nome))
    logo = PASTA_LOGOS / identidade.logo if identidade.logo else None
    return FichaBanco(banco.codigo, banco.nome, banco.compe, banco.layouts, banco.tem_formato,
                      identidade.cor, identidade.cor_texto, identidade.iniciais,
                      logo if logo is not None and logo.is_file() else None)


def fichas(bancos: Sequence[Banco] = BANCOS) -> list[FichaBanco]:
    return [ficha(banco) for banco in bancos]


def bancos_visiveis(codigos: Sequence[str], selecionado: str,
                    limite: int = LIMITE_VISIVEIS) -> tuple[list[str], list[str]]:
    """(na linha, em "Mais bancos"). Até ``limite`` na linha, na ordem do cadastro; se o
    selecionado estiver entre os ocultos, ele ocupa a última vaga da linha."""
    codigos = list(codigos)
    if len(codigos) <= limite:
        return codigos, []
    visiveis = codigos[:limite]
    if selecionado in codigos and selecionado not in visiveis:
        visiveis[-1] = selecionado
    return visiveis, [c for c in codigos if c not in visiveis]


def filtrar_fichas(lista: Sequence[FichaBanco], termo: str) -> list[FichaBanco]:
    termo = termo.strip().casefold()
    return [f for f in lista if not termo or all(p in f.termos_busca for p in termo.split())]
