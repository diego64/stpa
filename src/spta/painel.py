"""=================================================================================================
 *  SPTA | painel — números operacionais calculados a partir do histórico real (somente leitura)
 *  Base      → execuções do tipo PROCESSAMENTO do PROCESSO escolhido (dados bancários ou
 *              renomear PDF) iniciadas no período (desfazer não entra); cada linha da tabela
 *              "arquivos" é um item (um arquivo gerado por conta, ou um PDF renomeado)
 *  Processados → itens MOVIDO ou COPIADO; Sucessos = processados sem aviso;
 *              Avisos = processados com aviso; Erros = ERRO + BLOQUEADO
 *  Desfeitos → itens processados que depois foram desfeitos (continuam contados como
 *              processados, porque aconteceram; o número aparece à parte)
 *  Agrupar   → bancário: por banco, layout ou status | PDF: por empresa, contrato ou status
 *  Série     → itens processados por hora (um dia), por dia (até 62 dias) ou por mês
 *  ============================================================================================ """
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from spta import historico, persistencia

POR_BANCO, POR_LAYOUT, POR_STATUS = "Banco", "Layout", "Status"
POR_EMPRESA, POR_CONTRATO = "Empresa", "Contrato"
AGRUPAMENTOS_POR_PROCESSO = {
    historico.PROCESSO_BANCARIO: (POR_BANCO, POR_LAYOUT, POR_STATUS),
    historico.PROCESSO_PDF: (POR_EMPRESA, POR_CONTRATO, POR_STATUS),
}
AGRUPAMENTOS = AGRUPAMENTOS_POR_PROCESSO[historico.PROCESSO_BANCARIO]
HORA, DIA, MES = "hora", "dia", "mês"
MAXIMO_DIAS_POR_DIA = 62
SEM_LAYOUT = "(sem layout)"
_PROCESSADOS = ("MOVIDO", "COPIADO")
_ERROS = ("ERRO", "BLOQUEADO")


@dataclass
class Contagem:
    itens: int = 0
    processados: int = 0
    sucessos: int = 0
    avisos: int = 0
    erros: int = 0
    bloqueados: int = 0
    ignorados: int = 0
    duplicados: int = 0
    desfeitos: int = 0

    def somar(self, status: str, com_aviso: bool, duplicado: bool, desfeito: bool) -> None:
        self.itens += 1
        if status in _PROCESSADOS:
            self.processados += 1
            if com_aviso:
                self.avisos += 1
            else:
                self.sucessos += 1
            self.desfeitos += int(desfeito)
        elif status in _ERROS:
            self.erros += 1
            self.bloqueados += int(status == "BLOQUEADO")
        elif status == "IGNORADO":
            self.ignorados += 1
        self.duplicados += int(duplicado)


@dataclass
class Barra:
    inicio: datetime
    rotulo: str
    contagem: Contagem = field(default_factory=Contagem)


@dataclass
class Painel:
    inicio: date | None
    fim: date | None
    agrupamento: str
    processamentos: int = 0
    processamentos_com_erro: int = 0
    arquivos_de_origem: int = 0
    total: Contagem = field(default_factory=Contagem)
    grupos: list[tuple[str, Contagem]] = field(default_factory=list)
    granularidade: str = DIA
    serie: list[Barra] = field(default_factory=list)
    processo: str = historico.PROCESSO_BANCARIO
    empresas: int = 0    # PDF: empresas distintas entre os renomeados
    contratos: int = 0   # PDF: contratos distintos entre os renomeados

    @property
    def vazio(self) -> bool:
        return self.processamentos == 0


def _tem_aviso(avisos: str) -> bool:
    from spta.interface.apresentacao import _eh_informativo
    return any(a and not _eh_informativo(a) for a in avisos.split(historico.SEPARADOR_AVISOS))


def _granularidade(inicio: date, fim: date) -> str:
    dias = (fim - inicio).days + 1
    if dias <= 1:
        return HORA
    return DIA if dias <= MAXIMO_DIAS_POR_DIA else MES


def _chave_tempo(momento: datetime, granularidade: str) -> datetime:
    if granularidade == HORA:
        return momento.replace(minute=0, second=0, microsecond=0)
    if granularidade == DIA:
        return datetime(momento.year, momento.month, momento.day)
    return datetime(momento.year, momento.month, 1)


def _eixo(inicio: date, fim: date, granularidade: str) -> list[tuple[datetime, str]]:
    """Todos os intervalos do período (inclusive os sem movimento: barra zero)."""
    pontos: list[tuple[datetime, str]] = []
    if granularidade == HORA:
        base = datetime(inicio.year, inicio.month, inicio.day)
        return [(base + timedelta(hours=h), f"{h:02d}h") for h in range(24)]
    if granularidade == DIA:
        dia = inicio
        while dia <= fim:
            pontos.append((datetime(dia.year, dia.month, dia.day), f"{dia:%d/%m}"))
            dia += timedelta(days=1)
        return pontos
    ano, mes = inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        pontos.append((datetime(ano, mes, 1), f"{mes:02d}/{ano}"))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return pontos


def montar(inicio: date | None = None, fim: date | None = None,
           agrupamento: str = POR_BANCO,
           processo: str = historico.PROCESSO_BANCARIO) -> Painel:
    """Lê o histórico do período (None = sem limite) e calcula tudo. Não altera nada."""
    if processo not in AGRUPAMENTOS_POR_PROCESSO:
        raise ValueError(f"processo desconhecido: {processo}")
    if agrupamento not in AGRUPAMENTOS_POR_PROCESSO[processo]:
        raise ValueError(f"agrupamento desconhecido: {agrupamento}")
    condicoes = ["e.tipo = ?", "e.processo = ?"]
    valores: list = [historico.PROCESSAMENTO, processo]
    if inicio:
        condicoes.append("e.iniciada_em >= ?")
        valores.append(inicio.isoformat())
    if fim:
        condicoes.append("e.iniciada_em < ?")
        valores.append((fim + timedelta(days=1)).isoformat())
    onde = " WHERE " + " AND ".join(condicoes)
    with persistencia.conectar() as conexao:
        execucoes = conexao.execute(
            f"SELECT count(*), coalesce(sum(e.erros + e.bloqueados > 0), 0), "
            f"min(e.iniciada_em), max(e.iniciada_em) FROM execucoes e{onde}", valores).fetchone()
        linhas = conexao.execute(
            f"SELECT a.status, a.avisos, a.layout, a.duplicado, a.desfeito_em, "
            f"a.caminho_original, a.hash_sha256, a.empresa, a.contrato, e.iniciada_em, "
            f"e.banco_nome "
            f"FROM arquivos a JOIN execucoes e ON e.id = a.execucao_id{onde}", valores).fetchall()

    painel = Painel(inicio, fim, agrupamento, processamentos=execucoes[0],
                    processamentos_com_erro=execucoes[1], processo=processo)
    if not painel.processamentos:
        return painel
    primeiro = inicio or datetime.fromisoformat(execucoes[2]).date()
    ultimo = fim or datetime.fromisoformat(execucoes[3]).date()
    painel.granularidade = _granularidade(primeiro, ultimo)
    barras = {momento: Barra(momento, rotulo)
              for momento, rotulo in _eixo(primeiro, ultimo, painel.granularidade)}
    grupos: dict[str, Contagem] = {}
    origens: set[tuple[str, str]] = set()
    empresas: set[str] = set()
    contratos: set[tuple[str, str]] = set()
    rotulos = dict(historico.ROTULOS_STATUS)
    if processo == historico.PROCESSO_PDF:
        rotulos["MOVIDO"] = "Renomeado"
    for linha in linhas:
        status = linha["status"]
        args = (status, _tem_aviso(linha["avisos"]), bool(linha["duplicado"]),
                bool(linha["desfeito_em"]))
        painel.total.somar(*args)
        if status in _PROCESSADOS:
            origens.add((linha["caminho_original"], linha["hash_sha256"]))
            if linha["empresa"]:
                empresas.add(linha["empresa"])
                contratos.add((linha["empresa"], linha["contrato"]))
        if agrupamento == POR_BANCO:
            chave = linha["banco_nome"] or "—"
        elif agrupamento == POR_LAYOUT:
            chave = linha["layout"] if linha["layout"] not in ("", "-") else SEM_LAYOUT
        elif agrupamento == POR_EMPRESA:
            chave = linha["empresa"] or "—"
        elif agrupamento == POR_CONTRATO:
            chave = (f"{linha['contrato']} · {linha['empresa']}" if linha["contrato"]
                     else "—")
        else:
            chave = rotulos.get(status, status)
        grupos.setdefault(chave, Contagem()).somar(*args)
        momento = _chave_tempo(datetime.fromisoformat(linha["iniciada_em"]),
                               painel.granularidade)
        if momento in barras:
            barras[momento].contagem.somar(*args)
    painel.arquivos_de_origem = len(origens)
    painel.empresas, painel.contratos = len(empresas), len(contratos)
    painel.grupos = sorted(grupos.items(), key=lambda par: (-par[1].itens, par[0]))
    painel.serie = list(barras.values())
    return painel


def contagem_por_status(painel: Painel) -> Counter:
    """Atalho para testes e relatórios."""
    t = painel.total
    return Counter(processados=t.processados, sucessos=t.sucessos, avisos=t.avisos,
                   erros=t.erros, ignorados=t.ignorados, duplicados=t.duplicados)
