"""=================================================================================================
 *  SPTA | interface/apresentacao — regras de APRESENTAÇÃO (sem Tkinter)
 *  montar_linhas / filtrar     → linhas da tabela, pesquisa e filtros (Layout e Status)
 *  tipo_badge / alertas        → cor do status e avisos que merecem destaque
 *  resumir / estado_apos_*     → números dos indicadores e status geral da tela
 *  Obs: nada aqui altera o plano, os status ou os avisos: só lê e classifica para exibir.
 *  ============================================================================================ """
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from spta.dominio import ItemPlano, Status
from spta.planejador import AVISO_SEM_MOVIMENTO, PREFIXO_AVISO_D1, PlanoDaPasta

SEPARADOR_AVISOS = " | "  # o mesmo usado no log CSV e na linha de comando

# Todo item reconhecido traz "ag <agência> cc <conta>" nos avisos (str(ContaBancaria)).
# É informação, não alerta: não deve pintar a linha de laranja. O mesmo vale para o aviso
# da regra D-1 (data de modificação e data do conteúdo).
_RE_INFO_CONTA = re.compile(r"^ag \S+ cc \S+$")


class TipoBadge(Enum):
    SUCESSO = "sucesso"
    AVISO = "aviso"
    ERRO = "erro"
    INFO = "info"
    NEUTRO = "neutro"


def _eh_informativo(aviso: str) -> bool:
    return (bool(_RE_INFO_CONTA.match(aviso)) or aviso == AVISO_SEM_MOVIMENTO
            or aviso.startswith(PREFIXO_AVISO_D1))


def alertas(item: ItemPlano) -> list[str]:
    """Avisos que merecem atenção (exclui agência/conta e "sem movimento")."""
    return [aviso for aviso in item.avisos if not _eh_informativo(aviso)]


def tipo_badge(item: ItemPlano) -> TipoBadge:
    if item.com_erro or item.bloqueado:
        return TipoBadge.ERRO
    if item.concluido:
        return TipoBadge.SUCESSO
    if item.status is Status.IGNORADO:
        return TipoBadge.NEUTRO
    return TipoBadge.AVISO if alertas(item) else TipoBadge.INFO


# Colunas de LinhaTabela.como_tsv (cópia para Excel/planilha), na ordem de campos_pesquisa
CABECALHO_TSV = ("Arquivo original", "Novo caminho", "Layout", "Status", "Avisos", "Conta",
                 "Validação")

# Validação (spta.validacao): PRONTO verde, AVISO laranja, BLOQUEADO vermelho
BADGE_VALIDACAO = {"PRONTO": TipoBadge.SUCESSO, "AVISO": TipoBadge.AVISO,
                   "BLOQUEADO": TipoBadge.ERRO}


@dataclass(frozen=True)
class LinhaTabela:
    indice: int
    item: ItemPlano
    arquivo_original: str
    novo_caminho: str
    layout: str
    status: str            # valor do Status, ex.: "OK", "OK (cópia)", "ERRO"
    status_completo: str   # inclui o detalhe, ex.: "ERRO: nome BB, mas conteúdo..."
    avisos: str
    badge: TipoBadge
    tem_alerta: bool
    novo_nome: str = ""        # prévia: arquivo original → novo nome → destino
    destino: str = ""          # pasta de destino, relativa à pasta processada
    conta: str = ""            # agência / conta, quando o arquivo é de uma conta
    validacao: str = ""        # PRONTO | AVISO | BLOQUEADO ("" = não se aplica)
    motivos_validacao: str = ""

    @property
    def badge_validacao(self) -> TipoBadge:
        return BADGE_VALIDACAO.get(self.validacao, TipoBadge.NEUTRO)

    @property
    def detalhe_status(self) -> str:
        return self.item.detalhe

    def campos_pesquisa(self) -> tuple[str, ...]:
        return (self.arquivo_original, self.novo_caminho, self.layout,
                self.status_completo, self.avisos, self.conta, self.validacao)

    def como_tsv(self) -> str:
        """Mesma ordem de CABECALHO_TSV."""
        return "\t".join(self.campos_pesquisa())


def novo_caminho_relativo(item: ItemPlano, plano: PlanoDaPasta) -> str:
    return str(item.destino.relative_to(plano.raiz)) if item.destino else ""


def _pasta_relativa(item: ItemPlano, plano: PlanoDaPasta) -> str:
    if item.destino is None:
        return ""
    try:
        return str(item.destino.parent.relative_to(plano.raiz))
    except ValueError:
        return str(item.destino.parent)


def montar_linhas(planos: Iterable[PlanoDaPasta]) -> list[LinhaTabela]:
    linhas: list[LinhaTabela] = []
    for plano in planos:
        for item in plano.itens:
            linhas.append(LinhaTabela(
                indice=len(linhas), item=item, arquivo_original=item.origem.name,
                novo_caminho=novo_caminho_relativo(item, plano), layout=item.layout,
                status=item.status.value, status_completo=item.descricao_status,
                avisos=SEPARADOR_AVISOS.join(item.avisos), badge=tipo_badge(item),
                tem_alerta=bool(alertas(item)),
                novo_nome=item.destino.name if item.destino else "",
                destino=_pasta_relativa(item, plano),
                conta=(f"{item.conta.agencia} / {item.conta.numero}" if item.conta else ""),
                validacao=item.validacao,
                motivos_validacao="\n".join(item.motivos_validacao)))
    return linhas


def opcoes_de_filtro(linhas: Iterable[LinhaTabela]) -> tuple[list[str], list[str]]:
    """Valores reais de Layout e Status presentes nos dados carregados."""
    linhas = list(linhas)
    return sorted({linha.layout for linha in linhas}), sorted({linha.status for linha in linhas})


def filtrar(linhas: Iterable[LinhaTabela], termo: str = "",
            layouts: set[str] | None = None, status: set[str] | None = None
            ) -> list[LinhaTabela]:
    """``layouts``/``status`` = None significa sem filtro para aquele campo."""
    termo = termo.strip().casefold()
    return [linha for linha in linhas
            if (layouts is None or linha.layout in layouts)
            and (status is None or linha.status in status)
            and (not termo or any(termo in campo.casefold()
                                  for campo in linha.campos_pesquisa()))]


@dataclass(frozen=True)
class Resumo:
    total_arquivos: int        # arquivos de origem distintos
    total_itens: int           # linhas da tabela (um arquivo multi-conta gera várias)
    itens_prontos: int
    itens_concluidos: int
    itens_com_erro: int
    itens_com_alerta: int
    arquivos_concluidos: int   # arquivos cujas linhas foram todas concluídas
    itens_bloqueados: int = 0  # validador: não serão processados (também contam como erro)
    itens_validacao_aviso: int = 0


def resumir(planos: Iterable[PlanoDaPasta]) -> Resumo:
    itens = [item for plano in planos for item in plano.itens]
    por_arquivo: dict[object, list[ItemPlano]] = {}
    for item in itens:
        por_arquivo.setdefault(item.origem, []).append(item)
    return Resumo(
        total_arquivos=len(por_arquivo),
        total_itens=len(itens),
        itens_prontos=sum(1 for i in itens if i.status is Status.PRONTO),
        itens_concluidos=sum(1 for i in itens if i.concluido),
        itens_com_erro=sum(1 for i in itens if i.com_erro or i.bloqueado),
        itens_bloqueados=sum(1 for i in itens if i.bloqueado),
        itens_validacao_aviso=sum(1 for i in itens if i.status is Status.PRONTO
                                  and i.validacao == "AVISO"),
        itens_com_alerta=sum(1 for i in itens if alertas(i)),
        arquivos_concluidos=sum(1 for grupo in por_arquivo.values()
                                if all(i.concluido for i in grupo)),
    )


class EstadoProcessamento(Enum):
    AGUARDANDO = ("Aguardando", TipoBadge.NEUTRO)
    ANALISANDO = ("Analisando", TipoBadge.INFO)
    PRONTO = ("Pronto", TipoBadge.INFO)
    NADA_A_PROCESSAR = ("Nada a processar", TipoBadge.NEUTRO)
    PROCESSANDO = ("Processando", TipoBadge.INFO)
    CONCLUIDO = ("Concluído", TipoBadge.SUCESSO)
    CONCLUIDO_COM_AVISOS = ("Concluído com avisos", TipoBadge.AVISO)
    CONCLUIDO_COM_ERROS = ("Concluído com erros", TipoBadge.ERRO)
    ERRO = ("Erro", TipoBadge.ERRO)

    @property
    def texto(self) -> str:
        return self.value[0]

    @property
    def badge(self) -> TipoBadge:
        return self.value[1]


def estado_apos_analise(resumo: Resumo) -> EstadoProcessamento:
    if resumo.itens_prontos:
        return EstadoProcessamento.PRONTO
    return EstadoProcessamento.NADA_A_PROCESSAR


def estado_apos_processamento(resumo: Resumo) -> EstadoProcessamento:
    if resumo.itens_com_erro:
        return EstadoProcessamento.CONCLUIDO_COM_ERROS
    if resumo.itens_com_alerta:
        return EstadoProcessamento.CONCLUIDO_COM_AVISOS
    return EstadoProcessamento.CONCLUIDO


# Textos herdados da interface anterior (mantidos iguais).
def texto_resultado_analise(resumo: Resumo) -> str:
    nao_processados = resumo.total_itens - resumo.itens_prontos - resumo.itens_bloqueados
    bloqueados = (f" | {resumo.itens_bloqueados} bloqueado(s)" if resumo.itens_bloqueados
                  else "")
    return (f"{resumo.total_itens} item(ns) analisado(s) | {resumo.itens_prontos} pronto(s) "
            f"para processar{bloqueados} | {nao_processados} ignorado(s). "
            f"Nada foi alterado ainda.")


def texto_resultado_processamento(resumo: Resumo) -> str:
    return (f"Concluído: {resumo.itens_concluidos} processado(s), "
            f"{resumo.itens_com_erro} erro(s).")
