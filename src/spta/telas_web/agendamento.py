"""=================================================================================================
 *  SPTA | telas_web/agendamento — tela Agendamento: tarefas no Agendador de Tarefas do Windows
 *  Situação  → organização dos extratos e resumo diário: estado, última e próxima execução
 *  Ações     → executar agora, pausar/retomar, registrar e remover (spta.agendamento, que usa o
 *              registrar_tarefa.ps1); cada chamada roda na thread da Api, a janela não congela
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path
from typing import Any

from spta import agendamento

TAREFAS = (
    (agendamento.TAREFA_PRINCIPAL, "Organização dos extratos",
     "Roda o SPTA sem janela, no intervalo configurado, e move só o que estiver PRONTO. Cada "
     "pasta é processada com o seu banco."),
    (agendamento.TAREFA_RESUMO, "Resumo diário",
     "Uma vez por dia: processamentos, erros e extratos faltando, enviados pelos canais de "
     "notificacao.json (veja a Ajuda/README)."),
)


def _quando(valor) -> str:
    return valor.strftime("%d/%m/%Y %H:%M") if valor else "—"


def _resultado(resultado: agendamento.Resultado, sucesso: str) -> dict[str, Any]:
    if resultado.ok:
        return {"ok": True, "mensagem": sucesso}
    return {"ok": False, "mensagem": f"Falhou: {resultado.saida or 'sem detalhes'}"}


class Agendamento:
    def agendamento_consultar(self) -> dict[str, Any]:
        from spta.interface.paginas.agendamento import descrever_argumentos, pasta_registrada

        try:
            infos = [agendamento.consultar(nome) for nome, _t, _e in TAREFAS]
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível consultar o Agendador de Tarefas: {erro}"}
        tarefas = []
        for (nome, titulo, explicacao), info in zip(TAREFAS, infos, strict=True):
            existe = info.existe
            cor = ("e" if info.falhou else "a" if info.pausada else "s" if existe else "n")
            tarefas.append({
                "nome": nome, "titulo": titulo, "explicacao": explicacao, "existe": existe,
                "pausada": info.pausada, "estado": info.rotulo_estado, "cor": cor,
                "ultima": f"{_quando(info.ultima_execucao)} · {info.rotulo_resultado}"
                if existe else "—", "falhou": info.falhou,
                "proxima": _quando(info.proxima_execucao) if existe else "—",
                "acoes": "\n".join(descrever_argumentos(info.argumentos)) if existe else "—"})
        pasta = pasta_registrada(infos[0].argumentos) if infos[0].existe else ""
        return {"tarefas": tarefas, "pasta": pasta}

    def agendamento_acao(self, nome: str, acao: str) -> dict[str, Any]:
        try:
            if acao == "executar":
                return _resultado(agendamento.executar_agora(nome), f"Tarefa '{nome}' iniciada.")
            if acao == "retomar":
                return _resultado(agendamento.retomar(nome), f"Tarefa '{nome}' retomada.")
            return _resultado(agendamento.pausar(nome),
                              f"Tarefa '{nome}' pausada: não roda até ser retomada.")
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "mensagem": f"Falhou: {erro}"}

    def agendamento_descrever_pasta(self, texto: str) -> str:
        texto = (texto or "").strip().strip('"')
        if not texto:
            return ""
        pasta = Path(texto)
        if not pasta.is_dir():
            return "pasta não encontrada"
        if agendamento.eh_pasta_edi(pasta):
            codigos = [c for c in agendamento.CODIGOS_BANCO_EDI if (pasta / c / "EXTRATO").is_dir()]
            return f"pasta EDI: processa {', '.join(c + '/EXTRATO' for c in codigos)}"
        return "pasta de extratos (banco BB)"

    def agendamento_registrar(self, dados: dict[str, str]) -> dict[str, Any]:
        try:
            intervalo = int(str(dados.get("intervalo", "")).strip())
        except ValueError:
            return {"ok": False, "mensagem": "O intervalo deve ser um número de minutos."}
        parametros = agendamento.Parametros(dados.get("pasta", ""), dados.get("inicio", ""),
                                            intervalo, dados.get("fim", ""),
                                            dados.get("resumo", ""))
        if erros := agendamento.validar(parametros):
            return {"ok": False, "mensagem": "\n".join(erros)}
        try:
            return _resultado(agendamento.registrar(parametros), "Tarefa registrada.")
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "mensagem": f"Falhou: {erro}"}

    def agendamento_remover(self) -> dict[str, Any]:
        try:
            return _resultado(agendamento.remover(), "Tarefas removidas.")
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "mensagem": f"Falhou: {erro}"}
