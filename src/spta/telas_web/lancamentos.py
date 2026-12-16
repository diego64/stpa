"""=================================================================================================
 *  SPTA | telas_web/lancamentos — tela Lançamentos: busca e exportação dos valores dos extratos
 *  Busca     → texto (descrição/documento) ou valor (65,62 acha débito e crédito) e período
 *  Saldos    → aviso quando algum saldo não emenda com o dia anterior (continuidade)
 *  Exportar  → saldos (XLSX), OFX por conta e lançamentos (CSV) do período (spta.relatorios)
 *  Importar  → "Importar pasta organizada": grava os valores de extratos antigos (spta.valores)
 *  ============================================================================================ """
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from spta import relatorios, valores

ERRO_DATA = "Data inválida: use DD/MM/AAAA (ou deixe vazio)."


def _data(texto: str) -> date | None:
    texto = (texto or "").strip()
    return datetime.strptime(texto, "%d/%m/%Y").date() if texto else None


def _periodo(de: str, ate: str) -> relatorios.Periodo:
    return relatorios.Periodo(_data(de), _data(ate))


class Lancamentos:
    def lancamentos_buscar(self, termo: str, de: str, ate: str) -> dict[str, Any]:
        from spta.interface.cli import interpretar_valor

        try:
            periodo = _periodo(de, ate)
        except ValueError:
            return {"erro": ERRO_DATA}
        termo = (termo or "").strip()
        valor = interpretar_valor(termo) if termo else None
        try:
            achados = valores.consultar_lancamentos(
                texto="" if valor is not None else termo, valor=valor, desde=periodo.desde,
                ate=periodo.ate)
            divergencias = valores.conferir_continuidade(periodo.desde, periodo.ate)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Falhou: {erro}"}
        texto = f"{len(achados)} lançamento(s)"
        if len(achados) >= valores.LIMITE_PADRAO:
            texto += f" (mostrando os {valores.LIMITE_PADRAO} mais recentes; refine a busca)"
        if divergencias:
            texto += (f" · ATENÇÃO: {len(divergencias)} saldo(s) não emendam com o dia "
                      f"anterior — {divergencias[0]}")
        return {"texto": texto, "alerta": bool(divergencias), "linhas": [
            {"debito": r.valor < 0, "valores": [f"{r.data:%d/%m/%Y}", r.banco, r.conta,
                                                valores.formatar_valor(r.valor), r.descricao,
                                                r.documento, r.caminho]} for r in achados]}

    def lancamentos_exportar(self, tipo: str, de: str, ate: str, destino: str) -> dict[str, str]:
        try:
            periodo = _periodo(de, ate)
        except ValueError:
            return {"erro": ERRO_DATA}
        caminho = Path(destino)
        try:
            if tipo == "xlsx":
                linhas = relatorios.exportar_saldos_xlsx(caminho, periodo)
                return {"mensagem": f"Relatório de saldos gravado ({linhas} linha(s)): "
                                    f"{caminho}"}
            if tipo == "ofx":
                arquivos = relatorios.exportar_ofx(caminho, periodo)
                return {"mensagem": f"{len(arquivos)} arquivo(s) OFX gravado(s) em {caminho}"}
            linhas = relatorios.exportar_lancamentos_csv(caminho, periodo)
            return {"mensagem": f"{linhas} lançamento(s) gravado(s): {caminho}"}
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Falhou: {erro}"}

    def lancamentos_importar(self, pasta: str) -> dict[str, str]:
        from spta.bancos import BANCO_PADRAO

        try:
            resultado = valores.importar_pasta(Path(pasta), BANCO_PADRAO)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Falhou: {erro}"}
        return {"mensagem": f"Importação: {resultado.arquivos_lidos} arquivo(s) lido(s), "
                            f"{resultado.reconhecidos} extrato(s), {resultado.contas_gravadas} "
                            f"conta(s) com valores."}
