"""=================================================================================================
 *  SPTA | planejador — monta o plano de organização (simulação: nada é alterado no disco)
 *  Destino          → <raiz>/MM.AAAA/DD.MM/<conta sem DV e sem 204>.txt
 *  Dia da pasta     → regra D-1: data de MODIFICAÇÃO do arquivo menos 1 dia
 *                     (modificado em 04/12/2026 → pasta 12.2026/03.12)
 *  Repetido         → <conta> (1).txt, <conta> (2).txt...
 *  Sem movimento    → <conta>.1.txt, <conta>.2.txt... (nenhum lançamento da conta no arquivo)
 *  CNAB consolidado → CNAB240 com várias contas e nenhum lançamento: um único arquivo
 *                     cnab_DD_MM.txt (em vez de uma cópia por conta)
 *  planejar_caminhos → aceita pastas e/ou arquivos avulsos; um plano por pasta raiz
 *  Entrada          → só arquivos .RET; os demais ficam IGNORADO e nem são abertos
 *  Várias contas    → um item por conta (mesmo arquivo de origem)
 *  Banco            → só os leitores do banco escolhido são usados (padrão: Banco do Brasil)
 *  Obs: a raiz de uma pasta é ela mesma; a de um arquivo avulso é a pasta onde ele está.
 *       A data lida do conteúdo continua sendo usada para reconhecer o extrato e fica
 *       registrada nos avisos (informativo), mas não define mais a pasta.
 *  ============================================================================================ """
from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from spta import nomenclatura
from spta.arquivamento import RE_ZIP_MES  # MM.AAAA.zip: mês arquivado, não é extrato
from spta.arquivos import (
    calcular_sha256,
    caminho_livre,
    data_de_modificacao,
    eh_arquivo_de_entrada,
    esta_em_pasta_organizada,
    ler_extrato,
    listar_arquivos,
    nomes_candidatos,
)
from spta.bancos import BANCO_PADRAO, RE_NOME_ARQUIVO_BB, Banco
from spta.dominio import ContaBancaria, Extrato, ItemPlano, Status
from spta.leitores import cnab240
from spta.leitores._comum import eh_aviso_varias_contas
from spta.relatorio import PREFIXO_LOG

SEM_LAYOUT = "-"
MOTIVO_NAO_RET = "não é arquivo .RET"
AVISO_SEM_MOVIMENTO = "sem movimento"
PREFIXO_CNAB_CONSOLIDADO = "cnab_"
DIAS_ANTES = 1  # regra D-1: o que chega num dia vai para a pasta do dia anterior
PREFIXO_AVISO_D1 = "D-1:"  # aviso informativo com a data de modificação e a do conteúdo

# Regra D-1: a pasta de destino é a data de MODIFICAÇÃO do arquivo menos 1 dia (o extrato
# que chega em 04/12 vai para a pasta 03.12). A data do conteúdo só aparece nos avisos.
# RE_NOME_ARQUIVO_BB fica exportado aqui por compatibilidade.
__all__ = ["RE_NOME_ARQUIVO_BB", "PlanoDaPasta", "Planejador", "planejar", "planejar_caminhos",
           "caminhos_inexistentes", "pasta_do_dia", "dia_do_destino"]


def pasta_do_dia(raiz: Path, dia: date) -> Path:
    return raiz / f"{dia:%m.%Y}" / f"{dia:%d.%m}"


def dia_do_destino(arquivo: Path) -> date:
    """Regra D-1: dia da modificação do arquivo menos DIAS_ANTES."""
    return data_de_modificacao(arquivo) - timedelta(days=DIAS_ANTES)


def _aviso_d1(dia: date, extrato: Extrato) -> str:
    modificado = dia + timedelta(days=DIAS_ANTES)
    return (f"{PREFIXO_AVISO_D1} modificado em {modificado:%d/%m/%Y}; "
            f"data do conteúdo {extrato.data_referencia:%d/%m/%Y}")


@dataclass
class PlanoDaPasta:
    """Plano de uma raiz: os destinos ficam dentro dela e o log é salvo nela."""

    raiz: Path
    itens: list[ItemPlano]
    regra: nomenclatura.RegraNomenclatura = nomenclatura.REGRA_PADRAO


class Planejador:
    def __init__(self, raiz: Path, banco: Banco = BANCO_PADRAO,
                 regra: nomenclatura.RegraNomenclatura = nomenclatura.REGRA_PADRAO) -> None:
        self._raiz = raiz
        self._banco = banco
        self._regra = regra
        self._reservados: set[Path] = set()
        self._hashes_existentes: dict[Path, str] = {}  # destinos já no disco, lidos 1 vez
        self._cadastro: dict | None = None  # contas cadastradas (só se a regra usa o cadastro)

    def planejar(self, incluir_subpastas: bool = False) -> list[ItemPlano]:
        return self.planejar_arquivos(listar_arquivos(self._raiz, incluir_subpastas))

    def planejar_arquivos(self, arquivos: Iterable[Path]) -> list[ItemPlano]:
        plano: list[ItemPlano] = []
        for arquivo in arquivos:
            if not arquivo.name.startswith(PREFIXO_LOG) and not RE_ZIP_MES.match(arquivo.name):
                plano.extend(self._planejar_arquivo(arquivo))
        return plano

    def _planejar_arquivo(self, arquivo: Path) -> list[ItemPlano]:
        if not eh_arquivo_de_entrada(arquivo):
            return [ItemPlano(arquivo, None, SEM_LAYOUT, Status.IGNORADO, MOTIVO_NAO_RET)]
        if esta_em_pasta_organizada(arquivo):
            return [ItemPlano(arquivo, None, SEM_LAYOUT, Status.IGNORADO,
                              "já está numa pasta MM.AAAA/DD.MM")]
        try:
            leitura = ler_extrato(arquivo)  # uma leitura: texto, SHA-256 e data (D-1)
        except OSError as erro:
            return [ItemPlano(arquivo, None, SEM_LAYOUT, Status.ERRO, f"falha de leitura: {erro}")]
        dia = leitura.modificado_em - timedelta(days=DIAS_ANTES)
        hash_origem = leitura.sha256

        extrato = self._banco.identificar(leitura.conteudo) if leitura.conteudo else None
        if extrato is None:
            itens = [self._item_nao_reconhecido(arquivo)]
        elif _eh_cnab_consolidado_sem_movimento(extrato):
            itens = [self._item_cnab_consolidado(arquivo, extrato, dia, hash_origem)]
        else:
            itens = [self._item_para_conta(arquivo, extrato, conta, dia, hash_origem)
                     for conta in extrato.contas]
        for item in itens:  # o serviço reaproveita o hash em vez de ler o arquivo de novo
            item.hash_sha256 = hash_origem
        return itens

    def _item_nao_reconhecido(self, arquivo: Path) -> ItemPlano:
        sigla, padrao = self._banco.sigla, self._banco.re_nome_arquivo
        if padrao is not None and padrao.match(arquivo.name):
            return ItemPlano(arquivo, None, SEM_LAYOUT, Status.ERRO,
                             f"nome {sigla}, mas conteúdo não reconhecido")
        return ItemPlano(arquivo, None, SEM_LAYOUT, Status.IGNORADO, f"não é extrato {sigla}")

    def _reservar(self, arquivo: Path, pasta: Path, nome_base: str, sem_movimento: bool,
                  avisos: list[str], hash_origem: str | None) -> Path:
        """Escolhe o nome livre e avisa quando não foi o primeiro da sequência."""
        destino = caminho_livre(pasta, nome_base, self._reservados, sem_movimento)
        self._reservados.add(destino)
        primeiro = pasta / next(nomes_candidatos(nome_base, sem_movimento))
        if destino != primeiro:
            avisos.append(self._aviso_nome_repetido(arquivo, primeiro, hash_origem))
        return destino

    def _contexto(self, extrato: Extrato, conta: ContaBancaria | None,
                  dia: date) -> nomenclatura.Contexto:
        empresa = apelido = cnpj = ""
        if conta is not None and nomenclatura.usa_cadastro(self._regra):
            if self._cadastro is None:
                from spta import cadastro

                self._cadastro = cadastro.mapa(self._banco.codigo)
            if cadastrada := self._cadastro.get(conta.numero):
                empresa, apelido, cnpj = cadastrada.empresa, cadastrada.apelido, cadastrada.cnpj
        return nomenclatura.Contexto(dia, conta, self._banco.compe, self._banco.sigla,
                                     extrato.layout, empresa, apelido, cnpj)

    def _item_para_conta(self, arquivo: Path, extrato: Extrato,
                         conta: ContaBancaria, dia: date,
                         hash_origem: str | None = None) -> ItemPlano:
        contexto = self._contexto(extrato, conta, dia)
        if faltando := nomenclatura.faltando_no_cadastro(self._regra, contexto):
            variaveis = ", ".join(f"{{{v}}}" for v in faltando)
            return ItemPlano(arquivo, None, extrato.layout, Status.ERRO,
                             f"conta {conta.numero} sem {variaveis} no cadastro de contas "
                             f"(a regra '{self._regra.nome}' usa); cadastre em Contas",
                             conta=conta, data_referencia=dia,
                             data_conteudo=extrato.data_referencia, contas_cobertas=(conta,))
        pasta = nomenclatura.pasta_destino(self._regra, self._raiz, contexto)
        sem_movimento = not extrato.tem_movimento(conta)
        avisos = [*extrato.avisos, str(conta), _aviso_d1(dia, extrato)]
        if sem_movimento:
            avisos.append(AVISO_SEM_MOVIMENTO)
        destino = self._reservar(arquivo, pasta, nomenclatura.nome_base(self._regra, contexto),
                                 sem_movimento, avisos, hash_origem)
        return ItemPlano(arquivo, destino, extrato.layout, Status.PRONTO, avisos=avisos,
                         conta=conta, data_referencia=dia,
                         data_conteudo=extrato.data_referencia, contas_cobertas=(conta,),
                         extrato=extrato)

    def _item_cnab_consolidado(self, arquivo: Path, extrato: Extrato, dia: date,
                               hash_origem: str | None = None) -> ItemPlano:
        contas = ", ".join(conta.numero for conta in extrato.contas)
        avisos = [aviso for aviso in extrato.avisos if not eh_aviso_varias_contas(aviso)]
        avisos.append(f"{len(extrato.contas)} contas sem movimento ({contas}); arquivo único")
        avisos.append(_aviso_d1(dia, extrato))
        contexto = self._contexto(extrato, None, dia)
        destino = self._reservar(arquivo,
                                 nomenclatura.pasta_destino(self._regra, self._raiz, contexto),
                                 nomenclatura.nome_base(self._regra, contexto), False, avisos,
                                 hash_origem)
        return ItemPlano(arquivo, destino, extrato.layout, Status.PRONTO, avisos=avisos,
                         data_referencia=dia, data_conteudo=extrato.data_referencia,
                         contas_cobertas=extrato.contas, extrato=extrato)

    def _aviso_nome_repetido(self, arquivo: Path, existente: Path,
                             hash_origem: str | None) -> str:
        if existente.exists() and self._conteudo_igual(existente, arquivo, hash_origem):
            return "conteúdo IDÊNTICO a arquivo já existente"
        return "nome já existia; sufixo adicionado"

    def _conteudo_igual(self, existente: Path, arquivo: Path, hash_origem: str | None) -> bool:
        """Tamanho primeiro (sem ler nada); com o mesmo tamanho, compara o SHA-256 do existente
        (lido uma vez por análise) com o da origem, já calculado na leitura."""
        if existente.stat().st_size != arquivo.stat().st_size:
            return False
        if existente not in self._hashes_existentes:
            self._hashes_existentes[existente] = calcular_sha256(existente)
        return self._hashes_existentes[existente] == (hash_origem or calcular_sha256(arquivo))


def _eh_cnab_consolidado_sem_movimento(extrato: Extrato) -> bool:
    return (extrato.layout == cnab240.LAYOUT and extrato.tem_varias_contas
            and extrato.sem_nenhum_movimento)


def planejar(raiz: Path, incluir_subpastas: bool = False,
             banco: Banco = BANCO_PADRAO) -> list[ItemPlano]:
    return Planejador(raiz, banco).planejar(incluir_subpastas)


def _absoluto(caminho: Path) -> Path:
    return Path(os.path.abspath(caminho))


def caminhos_inexistentes(caminhos: Iterable[Path]) -> list[Path]:
    return [c for c in caminhos if not (c.is_dir() or c.is_file())]


def planejar_caminhos(caminhos: Iterable[Path], incluir_subpastas: bool = False,
                      banco: Banco = BANCO_PADRAO,
                      regra: nomenclatura.RegraNomenclatura = nomenclatura.REGRA_PADRAO,
                      ) -> list[PlanoDaPasta]:
    """Aceita pastas e arquivos misturados; arquivos da mesma raiz são planejados juntos
    (para que os sufixos sejam calculados entre eles)."""
    arquivos_por_raiz: dict[Path, dict[Path, None]] = {}  # dict preserva ordem sem repetir
    for caminho in map(_absoluto, caminhos):
        if caminho.is_dir():
            raiz, arquivos = caminho, listar_arquivos(caminho, incluir_subpastas)
        elif caminho.is_file():
            raiz, arquivos = caminho.parent, [caminho]
        else:
            raise FileNotFoundError(caminho)
        arquivos_por_raiz.setdefault(raiz, {}).update(dict.fromkeys(arquivos))

    return [PlanoDaPasta(raiz, Planejador(raiz, banco, regra).planejar_arquivos(
                sorted(arquivos)), regra)
            for raiz, arquivos in arquivos_por_raiz.items()]
