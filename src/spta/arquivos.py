"""=================================================================================================
 *  SPTA | arquivos — operações de sistema de arquivos usadas pelo SPTA
 *  Entrada        → só arquivos .RET (qualquer caixa); os demais nem são abertos
 *  Ler extrato    → ler_extrato: UMA leitura dá texto + SHA-256 + data de modificação
 *                   (ler_conteudo_extrato: só o texto; tamanho máximo e encoding do banco)
 *  Listar         → listar_arquivos (com/sem subpastas; pula pastas MM.AAAA/DD.MM)
 *  Conferir       → calcular_sha / conteudos_iguais (tamanho primeiro; SHA-256 só se igual)
 *  Data           → data_de_modificacao (dia local da última modificação; base da regra D-1)
 *  Nome livre     → caminho_livre: próximo nome sem sobrescrever
 *                   com movimento: nome.txt, nome (1).txt, nome (2).txt...
 *                   sem movimento: nome.1.txt, nome.2.txt...
 *  ============================================================================================ """
from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from itertools import count
from pathlib import Path

TAMANHO_MAXIMO_EXTRATO = 50 * 1024 * 1024  # arquivos maiores não são extrato
TAMANHO_BLOCO_LEITURA = 1024 * 1024
ENCODING_BANCO = "latin-1"  # arquivos do BB vêm em ANSI; latin-1 nunca falha
EXTENSAO_ENTRADA = ".ret"  # comparada sem diferenciar maiúsculas: .RET, .ret
EXTENSAO_SAIDA = ".txt"
PASTA_MES_RE = re.compile(r"^\d{2}\.\d{4}$")  # pastas MM.AAAA criadas pelo SPTA
PASTA_DIA_RE = re.compile(r"^\d{2}\.\d{2}$")  # pastas DD.MM dentro de MM.AAAA


def eh_arquivo_de_entrada(arquivo: Path) -> bool:
    """Só arquivos .RET são lidos; qualquer outro é ignorado sem ser aberto."""
    return arquivo.suffix.lower() == EXTENSAO_ENTRADA


def esta_em_pasta_organizada(arquivo: Path) -> bool:
    """True se o arquivo já está em .../MM.AAAA/DD.MM/ (evita reorganizar em cascata)."""
    pasta_dia, pasta_mes = arquivo.parent, arquivo.parent.parent
    return bool(PASTA_DIA_RE.match(pasta_dia.name) and PASTA_MES_RE.match(pasta_mes.name))


def data_de_modificacao(arquivo: Path) -> date:
    """Dia (horário local) da última modificação do arquivo."""
    return datetime.fromtimestamp(arquivo.stat().st_mtime).date()


def calcular_sha256(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(TAMANHO_BLOCO_LEITURA), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def conteudos_iguais(a: Path, b: Path, hash_b: str | None = None) -> bool:
    """Tamanhos diferentes já bastam (sem ler nada); só com o mesmo tamanho compara o SHA-256.
    ``hash_b``: SHA-256 de ``b`` já conhecido (evita ler ``b`` de novo)."""
    if a.stat().st_size != b.stat().st_size:
        return False
    return calcular_sha256(a) == (hash_b or calcular_sha256(b))


@dataclass(frozen=True)
class LeituraExtrato:
    """Uma única leitura do arquivo: texto (None se o tamanho não for de extrato) e SHA-256."""

    conteudo: str | None
    sha256: str | None
    modificado_em: date


def ler_extrato(caminho: Path) -> LeituraExtrato:
    """Lê o arquivo UMA vez: um stat (tamanho e data da regra D-1) e um read (texto e hash).
    Arquivo vazio ou grande demais não é lido (conteúdo e hash None)."""
    info = caminho.stat()
    modificado_em = datetime.fromtimestamp(info.st_mtime).date()
    if info.st_size == 0 or info.st_size > TAMANHO_MAXIMO_EXTRATO:
        return LeituraExtrato(None, None, modificado_em)
    dados = caminho.read_bytes()
    return LeituraExtrato(dados.decode(ENCODING_BANCO), hashlib.sha256(dados).hexdigest(),
                          modificado_em)


def ler_conteudo_extrato(caminho: Path) -> str | None:
    """Lê o arquivo como texto, ou retorna None se o tamanho não for de um extrato."""
    return ler_extrato(caminho).conteudo


def listar_arquivos(raiz: Path, incluir_subpastas: bool) -> list[Path]:
    """Lista os arquivos da pasta, sem entrar nas pastas MM.AAAA já organizadas.
    os.scandir já traz o tipo de cada entrada (sem um stat por arquivo)."""
    if not incluir_subpastas:
        with os.scandir(raiz) as entradas:
            return sorted(Path(e.path) for e in entradas if e.is_file())

    encontrados: list[Path] = []
    for pasta_atual, subpastas, nomes in os.walk(raiz):
        if Path(pasta_atual) == raiz:
            subpastas[:] = [d for d in subpastas if not PASTA_MES_RE.match(d)]
        encontrados.extend(Path(pasta_atual) / nome for nome in nomes)
    return sorted(encontrados)


def nomes_candidatos(nome_base: str, sem_movimento: bool = False) -> Iterator[str]:
    """Sem movimento: nome.1.txt, nome.2.txt...  Demais: nome.txt, nome (1).txt, nome (2).txt..."""
    if sem_movimento:
        yield from (f"{nome_base}.{n}{EXTENSAO_SAIDA}" for n in count(1))
        return
    yield f"{nome_base}{EXTENSAO_SAIDA}"
    yield from (f"{nome_base} ({n}){EXTENSAO_SAIDA}" for n in count(1))


def caminho_livre(pasta: Path, nome_base: str, reservados: set[Path],
                  sem_movimento: bool = False) -> Path:
    """Primeiro candidato que não existe no disco nem foi reservado no plano."""
    for nome in nomes_candidatos(nome_base, sem_movimento):
        candidato = pasta / nome
        if not candidato.exists() and candidato not in reservados:
            return candidato
    raise AssertionError("inalcançável: a sequência de nomes é infinita")
