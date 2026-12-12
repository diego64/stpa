"""=================================================================================================
 *  SPTA | interface/selecao — regras puras da seleção de arquivos (sem Tk, testáveis)
 *  separar_soltos  → itens arrastados para a tela: pastas e .RET entram; o resto é ignorado
 *                    com o motivo (inexistente, extensão não aceita)
 *  juntar_caminhos → acrescenta itens à seleção atual sem repetir (sem diferenciar caixa)
 *  pastas_de       → pasta de cada item (a própria pasta ou a do arquivo), p/ "Últimos usados"
 *  Etapas          → 1. Selecionar → 2. Analisar/Validar → 3. Processar
 *  motivo_processar_desabilitado → por que o botão Processar não pode ser usado agora
 *  Nomenclatura    → exemplo_real (1º item da lista com novo caminho) e explicar_nomenclatura
 *                    (texto da dica: padrão de pasta/arquivo e o que cada variável significa)
 *  ============================================================================================ """
from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from spta.arquivos import EXTENSAO_SAIDA, eh_arquivo_de_entrada
from spta.nomenclatura import VARIAVEIS, RegraNomenclatura, variaveis_usadas

MOTIVO_INEXISTENTE = "não encontrado"
MOTIVO_EXTENSAO = "não é arquivo .RET"


@dataclass
class ItensSoltos:
    aceitos: list[Path] = field(default_factory=list)
    ignorados: list[tuple[Path, str]] = field(default_factory=list)  # (caminho, motivo)


def separar_soltos(caminhos: Iterable[str | Path]) -> ItensSoltos:
    resultado = ItensSoltos()
    for bruto in caminhos:
        caminho = Path(bruto)
        if caminho.is_dir() or (caminho.is_file() and eh_arquivo_de_entrada(caminho)):
            resultado.aceitos.append(caminho)
        elif not caminho.exists():
            resultado.ignorados.append((caminho, MOTIVO_INEXISTENTE))
        else:
            resultado.ignorados.append((caminho, MOTIVO_EXTENSAO))
    return resultado


def descrever_ignorados(ignorados: list[tuple[Path, str]], limite: int = 5) -> str:
    """Ex.: '2 item(ns) ignorado(s): a.pdf (não é arquivo .RET), b.txt (...)'."""
    if not ignorados:
        return ""
    nomes = [f"{c.name or c} ({motivo})" for c, motivo in ignorados[:limite]]
    resto = len(ignorados) - limite
    if resto > 0:
        nomes.append(f"e mais {resto}")
    return f"{len(ignorados)} item(ns) ignorado(s): " + ", ".join(nomes)


def juntar_caminhos(atuais: Iterable[str | Path], novos: Iterable[str | Path]) -> list[str]:
    lista: list[str] = []
    vistos: set[str] = set()
    for caminho in [*atuais, *novos]:
        texto = os.path.normpath(str(caminho))
        if texto.casefold() not in vistos:
            vistos.add(texto.casefold())
            lista.append(texto)
    return lista


def pastas_de(caminhos: Iterable[str | Path]) -> list[str]:
    pastas = (Path(c) if Path(c).is_dir() else Path(c).parent for c in caminhos)
    return juntar_caminhos([], pastas)


# --------------------------------------------------------------------- etapas do fluxo
class Etapa(Enum):
    SELECIONAR = 1
    ANALISAR = 2
    PROCESSAR = 3


ROTULOS_ETAPAS = {Etapa.SELECIONAR: "Selecionar", Etapa.ANALISAR: "Analisar/Validar",
                  Etapa.PROCESSAR: "Processar"}


def etapa_atual(tem_caminhos: bool, analisado: bool, itens_prontos: int,
                analisando: bool = False, processando: bool = False) -> Etapa:
    if processando or (analisado and itens_prontos > 0 and not analisando):
        return Etapa.PROCESSAR
    if analisando or tem_caminhos:
        return Etapa.ANALISAR
    return Etapa.SELECIONAR


def motivo_processar_desabilitado(ocupado: bool, tem_caminhos: bool, analisado: bool,
                                  total_itens: int, itens_prontos: int,
                                  banco_tem_formato: bool = True) -> str:
    """Texto curto que explica o Processar desabilitado ('' quando ele pode ser usado)."""
    if ocupado:
        return "Aguarde a operação em andamento terminar"
    if not banco_tem_formato:
        return "O formato do arquivo deste banco ainda não foi cadastrado"
    if not tem_caminhos:
        return "Selecione ao menos um arquivo ou pasta"
    if not analisado:
        return "Clique em Reanalisar para ler os arquivos selecionados"
    if not total_itens:
        return "Nenhum arquivo .RET do banco escolhido foi encontrado"
    if not itens_prontos:
        return "Nenhum item pronto: todos têm erro, bloqueio ou já estão organizados"
    return ""


# --------------------------------------------------------------------- nomenclatura
@dataclass(frozen=True)
class ExemploReal:
    arquivo_original: str
    novo_caminho: str     # relativo à pasta processada, ex.: 12.2026/01.12/551.txt


def exemplo_real(linhas: Iterable) -> ExemploReal | None:
    """Primeiro item da lista que terá um novo caminho (as linhas vêm de montar_linhas)."""
    for linha in linhas:
        if getattr(linha, "novo_caminho", ""):
            return ExemploReal(linha.arquivo_original, linha.novo_caminho)
    return None


def explicar_nomenclatura(regra: RegraNomenclatura, exemplo: ExemploReal | None) -> str:
    linhas = [f"Regra: {regra.nome}",
              f"Pasta: {regra.pasta}",
              f"Arquivo: {regra.arquivo}{EXTENSAO_SAIDA}"]
    usadas = [v for v in VARIAVEIS if v in variaveis_usadas(regra)]
    if usadas:
        linhas.append("")
        linhas += [f"{{{v}}} = {VARIAVEIS[v][0]}" for v in usadas]
    linhas.append("")
    if exemplo:
        linhas.append("Exemplo real (1º arquivo da lista):")
        linhas.append(f"{exemplo.arquivo_original}  →  {exemplo.novo_caminho}")
    else:
        linhas.append("Selecione arquivos para ver o nome que o primeiro deles vai receber.")
    linhas.append("O caminho é relativo à pasta de cada arquivo. Nada é sobrescrito: nomes "
                  "repetidos ganham (1), (2)...")
    linhas.append("Para mudar a regra: Configurações → Regras de nomenclatura.")
    return "\n".join(linhas)
