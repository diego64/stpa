"""=================================================================================================
 *  SPTA | telas_web/logs — tela Logs: Eventos do sistema e logs CSV (SPTA_log_*.csv)
 *  Eventos → busca paginada no banco local (spta.eventos), com nível, período e pesquisa
 *  CSV     → logs das pastas analisadas/processadas nesta sessão e os abertos pelo usuário
 *  Obs: as funções de leitura são as da tela antiga (interface/paginas/logs).
 *  ============================================================================================ """
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from spta import eventos
from spta.telas_web.comum import data_hora, periodo


class Logs:
    _pastas_logs: set[Path]

    def registrar_pastas_logs(self, pastas) -> None:
        self._pastas_logs.update(Path(p) for p in pastas)

    # ------------------------------------------------------------------ eventos
    def eventos_buscar(self, filtro: dict[str, Any], pagina: int = 0) -> dict[str, Any]:
        from spta.interface.paginas.eventos import ROTULOS_EVENTO

        try:
            inicio, fim = periodo(filtro.get("periodo", ""), filtro.get("de", ""),
                                  filtro.get("ate", ""))
        except ValueError as erro:
            return {"aviso_filtro": f"Período inválido (use dd/mm/aaaa): {erro}"}
        try:
            achados, total = eventos.buscar(eventos.FiltroEventos(
                texto=filtro.get("texto", ""), nivel=filtro.get("nivel", ""), inicio=inicio,
                fim=fim), int(pagina))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ler os eventos:\n\n{erro}"}
        tags = {eventos.WARNING: "a", eventos.ERROR: "e"}
        linhas = []
        for ev in achados:
            rotulo = ROTULOS_EVENTO.get(ev.evento, ev.evento)
            linhas.append({"tag": tags.get(ev.nivel, ""), "valores": [
                data_hora(ev.momento), ev.nivel, rotulo, ev.arquivo, ev.acao, ev.resultado,
                ev.mensagem, ev.execucao_id], "campos": [
                ["Data/hora", data_hora(ev.momento)], ["Nível", ev.nivel],
                ["Evento", f"{rotulo} ({ev.evento})"], ["Processamento", ev.execucao_id],
                ["Arquivo", ev.arquivo], ["Ação", ev.acao], ["Resultado", ev.resultado],
                ["Mensagem técnica", ev.mensagem], ["Usuário", ev.usuario]]})
        tamanho = eventos.TAMANHO_PAGINA
        return {"linhas": linhas, "total": total, "pagina": int(pagina),
                "paginas": max(1, -(-total // tamanho)), "niveis": list(eventos.NIVEIS)}

    # ------------------------------------------------------------------ logs CSV
    def logs_listar(self) -> list[dict[str, str]]:
        from spta.interface.paginas.logs import logs_nas_pastas

        return [{"nome": log.name, "caminho": str(log),
                 "data": datetime.fromtimestamp(log.stat().st_mtime).strftime("%d/%m/%Y %H:%M")}
                for log in logs_nas_pastas(self._pastas_logs)]

    def logs_ler(self, caminho: str) -> dict[str, Any]:
        from spta.interface.paginas.logs import ler_log

        alvo = Path(caminho)
        try:
            cabecalho, registros = ler_log(alvo)
        except (OSError, csv.Error, UnicodeDecodeError) as erro:
            return {"erro": f"Não foi possível ler o log:\n\n{erro}"}
        self._pastas_logs.add(alvo.parent)
        return {"nome": alvo.name, "caminho": str(alvo), "pasta": str(alvo.parent),
                "info": f"{len(registros)} registro(s)  ·  {alvo.parent}",
                "cabecalho": cabecalho, "registros": registros}
