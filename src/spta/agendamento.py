"""=================================================================================================
 *  SPTA | agendamento — tarefas do SPTA no Agendador de Tarefas do Windows (sem interface)
 *  Consultar  → situação, última/próxima execução, resultado e argumentos de cada tarefa
 *  Ações      → executar agora, pausar (desabilitar), retomar (habilitar)
 *  Registrar  → chama agendamento/registrar_tarefa.ps1 (o mesmo do build.bat): pasta EDI
 *               (<COMPE>/EXTRATO dentro) ou pasta de extratos; resumo diário opcional
 *  Obs: tudo via PowerShell (cmdlets ScheduledTasks), sem janela de console. No .exe o script
 *       vai junto em _internal/agendamento (SPTA.spec).
 *  ============================================================================================ """
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

TAREFA_PRINCIPAL = "SPTA - Organizar extratos"
TAREFA_RESUMO = "SPTA - Resumo diário"
CODIGOS_BANCO_EDI = ("001", "341", "237", "104")  # pastas <COMPE>\EXTRATO (registrar_tarefa)
TEMPO_LIMITE_S = 120
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ANO_NUNCA_EXECUTOU = 2000  # o Windows usa 30/11/1999 para "nunca executou"

ESTADOS = {"Ready": "Pronta", "Running": "Em execução", "Disabled": "Pausada",
           "Queued": "Na fila", "Unknown": "Desconhecida"}
RESULTADOS = {0: "sucesso", 0x41301: "em execução", 0x41303: "ainda não executou",
              0x41306: "encerrada pelo limite de tempo", 0x41325: "na fila",
              0x8004131F: "já havia uma execução em andamento", 1: "terminou com falha (1)",
              2: "caminho inválido (2)"}


# =========================================================================== PowerShell
# O PowerShell aceita como aspa simples também ‘ ’ ‚ ‛ (U+2018..U+201B): uma pasta chamada
# "Diego’s" fecharia o literal e o resto do nome viraria comando. Todas são dobradas.
_ASPAS_SIMPLES_PS = ("'", "‘", "’", "‚", "‛")
_PARAMETROS_REGISTRO = frozenset({"-Pasta", "-PastaEDI", "-HoraInicio", "-IntervaloMinutos",
                                  "-HoraFim", "-HoraResumo", "-Exe"})


def _aspas(texto: str) -> str:
    """Texto como literal do PowerShell entre aspas simples (à prova de injeção)."""
    if "\0" in texto:
        raise ValueError("texto com caractere nulo")
    for aspa in _ASPAS_SIMPLES_PS:
        texto = texto.replace(aspa, aspa * 2)
    return "'" + texto + "'"


def _powershell(comando: str) -> subprocess.CompletedProcess:
    prefixo = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $ErrorActionPreference = 'Stop'; "
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-Command", prefixo + comando],
        capture_output=True, encoding="utf-8", errors="replace", timeout=TEMPO_LIMITE_S,
        creationflags=SEM_JANELA, check=False)


@dataclass(frozen=True)
class Resultado:
    ok: bool
    saida: str


def _resultado(processo: subprocess.CompletedProcess) -> Resultado:
    texto = "\n".join(p.strip() for p in (processo.stdout, processo.stderr) if p and p.strip())
    return Resultado(processo.returncode == 0, texto)


# =========================================================================== consulta
@dataclass
class InfoTarefa:
    nome: str
    existe: bool = False
    estado: str = ""
    ultima_execucao: datetime | None = None
    ultimo_resultado: int | None = None
    proxima_execucao: datetime | None = None
    argumentos: list[str] = field(default_factory=list)
    descricao: str = ""

    @property
    def rotulo_estado(self) -> str:
        return ESTADOS.get(self.estado, self.estado) if self.existe else "Não registrada"

    @property
    def pausada(self) -> bool:
        return self.estado == "Disabled"

    @property
    def rotulo_resultado(self) -> str:
        if self.ultimo_resultado is None or self.ultima_execucao is None:
            return "ainda não executou"
        return RESULTADOS.get(self.ultimo_resultado, f"código 0x{self.ultimo_resultado:X}")

    @property
    def falhou(self) -> bool:
        return (self.ultima_execucao is not None and self.ultimo_resultado is not None
                and self.ultimo_resultado not in (0, 0x41301, 0x41303, 0x41325))


def _data(texto: str | None) -> datetime | None:
    if not texto:
        return None
    valor = datetime.fromisoformat(texto)
    return None if valor.year < ANO_NUNCA_EXECUTOU else valor


def interpretar_consulta(nome: str, saida_json: str) -> InfoTarefa:
    """Converte a saída JSON da consulta (vazia = tarefa não existe)."""
    if not saida_json.strip():
        return InfoTarefa(nome)
    dados = json.loads(saida_json)
    argumentos = dados.get("Argumentos") or []
    if isinstance(argumentos, str):  # ConvertTo-Json devolve texto quando há um só item
        argumentos = [argumentos]
    return InfoTarefa(nome, True, dados.get("Estado", ""), _data(dados.get("Ultima")),
                      dados.get("Resultado"), _data(dados.get("Proxima")), argumentos,
                      dados.get("Descricao") or "")


def consultar(nome: str) -> InfoTarefa:
    comando = (
        f"$t = Get-ScheduledTask -TaskName {_aspas(nome)} -ErrorAction SilentlyContinue; "
        "if ($t) { $i = $t | Get-ScheduledTaskInfo; "
        "[pscustomobject]@{ Estado = $t.State.ToString(); "
        "Ultima = $(if ($i.LastRunTime) { $i.LastRunTime.ToString('s') }); "
        "Resultado = [int64]$i.LastTaskResult; "
        "Proxima = $(if ($i.NextRunTime) { $i.NextRunTime.ToString('s') }); "
        "Argumentos = @($t.Actions | ForEach-Object { $_.Arguments }); "
        "Descricao = $t.Description } | ConvertTo-Json -Compress }; "
        "exit 0")  # tarefa inexistente deixa $? falso; erro real já parou antes (Stop)
    processo = _powershell(comando)
    if processo.returncode != 0:
        raise RuntimeError(processo.stderr.strip() or "falha ao consultar o Agendador")
    return interpretar_consulta(nome, processo.stdout)


def executar_agora(nome: str) -> Resultado:
    return _resultado(_powershell(f"Start-ScheduledTask -TaskName {_aspas(nome)}"))


def pausar(nome: str) -> Resultado:
    return _resultado(_powershell(f"Disable-ScheduledTask -TaskName {_aspas(nome)} | Out-Null"))


def retomar(nome: str) -> Resultado:
    return _resultado(_powershell(f"Enable-ScheduledTask -TaskName {_aspas(nome)} | Out-Null"))


# =========================================================================== registro
def script_registro() -> Path:
    """registrar_tarefa.ps1: no .exe, dentro de _internal; no código-fonte, na raiz."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "agendamento" / \
            "registrar_tarefa.ps1"
    return Path(__file__).resolve().parents[2] / "agendamento" / "registrar_tarefa.ps1"


def eh_pasta_edi(pasta: Path) -> bool:
    """True se a pasta tem <COMPE>/EXTRATO dentro (ex.: EDI/001/EXTRATO)."""
    return any((pasta / codigo / "EXTRATO").is_dir() for codigo in CODIGOS_BANCO_EDI)


def _hora(texto: str) -> datetime:
    return datetime.strptime(texto.strip(), "%H:%M")


@dataclass(frozen=True)
class Parametros:
    pasta: str
    hora_inicio: str = "07:30"
    intervalo_minutos: int = 30
    hora_fim: str = ""
    hora_resumo: str = ""


def validar(parametros: Parametros) -> list[str]:
    """Mensagens de erro (vazia = pode registrar)."""
    erros: list[str] = []
    pasta = parametros.pasta.strip().strip('"')
    if not pasta:
        erros.append("Informe a pasta (a pasta EDI ou a pasta dos extratos).")
    elif not Path(pasta).is_dir():
        erros.append(f"Pasta não encontrada: {pasta}")
    horas = {}
    for rotulo, valor, obrigatoria in (("início", parametros.hora_inicio, True),
                                       ("fim", parametros.hora_fim, False),
                                       ("resumo", parametros.hora_resumo, False)):
        if not valor.strip():
            if obrigatoria:
                erros.append(f"Informe a hora de {rotulo} (HH:MM).")
            continue
        try:
            horas[rotulo] = _hora(valor)
        except ValueError:
            erros.append(f"Hora de {rotulo} inválida: {valor!r} (use HH:MM, ex.: 07:30).")
    if not 1 <= parametros.intervalo_minutos <= 1440:
        erros.append("O intervalo deve ser de 1 a 1440 minutos.")
    if "início" in horas and "fim" in horas and horas["fim"] <= horas["início"]:
        erros.append("A hora de fim deve ser depois da hora de início.")
    return erros


def argumentos_registro(parametros: Parametros, exe: str | None = None) -> list[str]:
    pasta = parametros.pasta.strip().strip('"')
    argumentos = ["-PastaEDI" if eh_pasta_edi(Path(pasta)) else "-Pasta", pasta,
                  "-HoraInicio", parametros.hora_inicio.strip(),
                  "-IntervaloMinutos", str(parametros.intervalo_minutos)]
    if parametros.hora_fim.strip():
        argumentos += ["-HoraFim", parametros.hora_fim.strip()]
    if parametros.hora_resumo.strip():
        argumentos += ["-HoraResumo", parametros.hora_resumo.strip()]
    if exe:
        argumentos += ["-Exe", exe]
    return argumentos


def exe_atual() -> str | None:
    """No .exe, a tarefa usa este mesmo SPTA.exe; no código-fonte, o padrão do script."""
    return sys.executable if getattr(sys, "frozen", False) else None


def registrar(parametros: Parametros) -> Resultado:
    if erros := validar(parametros):
        return Resultado(False, "\n".join(erros))
    # -Command (não -File) para a saída do script sair em UTF-8 (acentos corretos)
    # só os nomes de parâmetro conhecidos vão sem aspas: um VALOR que comece com "-" (ex.: pasta
    # "-x") nunca vira parâmetro/código do PowerShell
    argumentos = " ".join(a if a in _PARAMETROS_REGISTRO else _aspas(a)
                          for a in argumentos_registro(parametros, exe_atual()))
    return _resultado(_powershell(f"& {_aspas(str(script_registro()))} {argumentos}"))


def remover() -> Resultado:
    """Remove a tarefa principal e a do resumo (se existir)."""
    comando = "; ".join(
        f"if (Get-ScheduledTask -TaskName {_aspas(n)} -ErrorAction SilentlyContinue) "
        f"{{ Unregister-ScheduledTask -TaskName {_aspas(n)} -Confirm:$false; "
        f"{_aspas(f'Tarefa {n} removida.')} }}"
        for n in (TAREFA_PRINCIPAL, TAREFA_RESUMO))
    return _resultado(_powershell(comando))
