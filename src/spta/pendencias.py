"""=================================================================================================
 *  SPTA | pendencias — alerta de extrato faltando (conta esperada sem extrato num dia útil)
 *  Dia        → data do MOVIMENTO lida do conteúdo (não a pasta D-1, que conta dias corridos)
 *  Dia útil   → sem sábado, domingo e feriados bancários nacionais (móveis pela Páscoa)
 *  Esperada   → conta com extrato em >= ``minimo`` dos ``base`` dias úteis anteriores ao dia
 *               (conta nova não alerta logo; conta encerrada deixa de alertar sozinha)
 *  Conferidos → os últimos ``dias`` dias úteis, até o dia útil anterior a ``hoje``
 *  Fonte      → histórico local (arquivos movidos/copiados e não desfeitos); linhas gravadas
 *               antes da coluna data_conteudo (esquema v6) são lidas dos avisos do item
 *  Obs: só enxerga o que foi processado com ESTE banco local (usuário/computador da tarefa).
 *  ============================================================================================ """
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from spta import eventos, historico, persistencia

DIAS_CONFERIDOS = 5
DIAS_BASE = 10
MINIMO_PRESENCAS = 5
MARGEM_CONSULTA_DIAS = 30  # execuções iniciadas até 30 dias antes da janela entram na consulta

# avisos gravados pelo planejador (linhas antigas, sem data_conteudo/contas_cobertas)
_RE_DATA_CONTEUDO = re.compile(r"data do conteúdo (\d{2}/\d{2}/\d{4})")
_RE_CONSOLIDADO = re.compile(r"\d+ contas sem movimento \(([^)]*)\); arquivo único")


# =========================================================================== calendário
def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    mes = (h + el - 7 * m + 114) // 31
    dia = (h + el - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


def feriados_bancarios(ano: int) -> dict[date, str]:
    """Feriados nacionais em que os bancos não têm expediente."""
    p = pascoa(ano)
    feriados = {
        date(ano, 1, 1): "Confraternização Universal",
        p - timedelta(days=48): "Carnaval (segunda)",
        p - timedelta(days=47): "Carnaval (terça)",
        p - timedelta(days=2): "Sexta-feira Santa",
        date(ano, 4, 21): "Tiradentes",
        date(ano, 5, 1): "Dia do Trabalho",
        p + timedelta(days=60): "Corpus Christi",
        date(ano, 9, 7): "Independência",
        date(ano, 10, 12): "Nossa Senhora Aparecida",
        date(ano, 11, 2): "Finados",
        date(ano, 11, 15): "Proclamação da República",
        date(ano, 12, 25): "Natal",
    }
    if ano >= 2024:  # Lei 14.759/2023
        feriados[date(ano, 11, 20)] = "Consciência Negra"
    return feriados


def eh_dia_util(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in feriados_bancarios(dia.year)


def dias_uteis_antes(dia: date, quantidade: int) -> list[date]:
    """Os ``quantidade`` dias úteis imediatamente anteriores a ``dia``, em ordem crescente."""
    encontrados: list[date] = []
    atual = dia
    while len(encontrados) < quantidade:
        atual -= timedelta(days=1)
        if eh_dia_util(atual):
            encontrados.append(atual)
    return encontrados[::-1]


# =========================================================================== histórico
@dataclass(frozen=True)
class ContaEsperada:
    banco: str       # código do SPTA (bb, itau...)
    banco_nome: str
    numero: str      # com DV, ex.: 7001-0


def _data_da_linha(linha) -> date | None:
    if linha["data_conteudo"]:
        return date.fromisoformat(linha["data_conteudo"])
    if achado := _RE_DATA_CONTEUDO.search(linha["avisos"] or ""):
        return datetime.strptime(achado.group(1), "%d/%m/%Y").date()
    return None


def _contas_da_linha(linha) -> list[str]:
    if linha["contas_cobertas"]:
        return linha["contas_cobertas"].split(historico.SEPARADOR_CONTAS)
    if linha["conta"]:
        return [linha["conta"]]
    if achado := _RE_CONSOLIDADO.search(linha["avisos"] or ""):
        return [c.strip() for c in achado.group(1).split(",") if c.strip()]
    return []


def presencas(desde: date) -> dict[ContaEsperada, set[date]]:
    """Para cada conta, os dias de movimento com extrato processado (a partir de ``desde``)."""
    resultado: dict[ContaEsperada, set[date]] = defaultdict(set)
    inicio_execucoes = (desde - timedelta(days=MARGEM_CONSULTA_DIAS)).isoformat()
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT e.banco, e.banco_nome, a.conta, a.data_conteudo, a.contas_cobertas, "
            "a.avisos FROM arquivos a JOIN execucoes e ON e.id = a.execucao_id "
            "WHERE e.processo = ? AND a.status IN (?, ?) AND a.desfeito_em IS NULL "
            "AND e.iniciada_em >= ?",
            (historico.PROCESSO_BANCARIO, *historico.STATUS_CONCLUIDOS,
             inicio_execucoes)).fetchall()
    for linha in linhas:
        dia = _data_da_linha(linha)
        if dia is None or dia < desde:
            continue
        for numero in _contas_da_linha(linha):
            resultado[ContaEsperada(linha["banco"], linha["banco_nome"], numero)].add(dia)
    return dict(resultado)


# =========================================================================== verificação
@dataclass(frozen=True)
class Pendencia:
    conta: ContaEsperada
    dia: date

    def __str__(self) -> str:
        return (f"{self.dia:%d/%m/%Y} · {self.conta.banco_nome or self.conta.banco} · "
                f"conta {self.conta.numero}: extrato não recebido")


@dataclass
class ResultadoPendencias:
    dias_conferidos: list[date]
    contas_esperadas: int
    pendencias: list[Pendencia] = field(default_factory=list)

    @property
    def resumo(self) -> str:
        if not self.dias_conferidos:
            return "nenhum dia útil conferido"
        periodo = (f"{self.dias_conferidos[0]:%d/%m} a {self.dias_conferidos[-1]:%d/%m/%Y}")
        if not self.pendencias:
            return (f"nenhum extrato faltando ({periodo}; {self.contas_esperadas} conta(s) "
                    f"esperada(s))")
        return f"{len(self.pendencias)} extrato(s) faltando ({periodo})"


def verificar(hoje: date | None = None, dias: int = DIAS_CONFERIDOS, base: int = DIAS_BASE,
              minimo: int = MINIMO_PRESENCAS, banco: str | None = None) -> ResultadoPendencias:
    """Confere os ``dias`` últimos dias úteis antes de ``hoje`` (o extrato de hoje ainda não
    chegou). ``banco``: só esse código do SPTA (None = todos)."""
    hoje = hoje or date.today()
    conferidos = dias_uteis_antes(hoje, dias)
    if not conferidos:
        return ResultadoPendencias([], 0)
    primeiro_base = dias_uteis_antes(conferidos[0], base)[0]
    vistos = {conta: dias_conta for conta, dias_conta in presencas(primeiro_base).items()
              if banco is None or conta.banco == banco}

    pendencias: list[Pendencia] = []
    esperadas_alguma_vez: set[ContaEsperada] = set()
    for dia in conferidos:
        janela = set(dias_uteis_antes(dia, base))
        for conta, dias_conta in vistos.items():
            if len(dias_conta & janela) < minimo:
                continue
            esperadas_alguma_vez.add(conta)
            if dia not in dias_conta:
                pendencias.append(Pendencia(conta, dia))
    pendencias.sort(key=lambda p: (p.dia, p.conta.banco, p.conta.numero))
    return ResultadoPendencias(conferidos, len(esperadas_alguma_vez), pendencias)


def registrar_evento(resultado: ResultadoPendencias) -> None:
    """Um evento por verificação: WARNING com a lista, ou INFO quando não falta nada."""
    if resultado.pendencias:
        detalhes = "; ".join(str(p) for p in resultado.pendencias)
        eventos.registrar(eventos.WARNING, eventos.EXTRATO_FALTANDO,
                          f"{resultado.resumo}: {detalhes}", acao="conferir pendências",
                          resultado="pendente")
    else:
        eventos.registrar(eventos.INFO, eventos.EXTRATO_FALTANDO, resultado.resumo,
                          acao="conferir pendências", resultado="ok")
