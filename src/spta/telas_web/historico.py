"""=================================================================================================
 *  SPTA | telas_web/historico — tela Histórico (consulta, exportação, desfazer e arquivamento)
 *  Filtros    → pesquisa, período, processo, banco, layout e status (spta.historico)
 *  Execuções  → 50 por página, mais recente primeiro; arquivos envolvidos da selecionada
 *  Desfazer   → spta.desfazer: confere tudo antes; bloqueios explicados; tudo ou nada
 *  Exportar   → spta.exportacao (XLSX ou CSV) com os filtros atuais (todas as páginas)
 *  Arquivar   → spta.arquivamento: meses MM.AAAA antigos em zip conferido (SHA-256)
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path
from typing import Any

from spta import historico
from spta.telas_web.comum import FORMATO_DATA_HORA, data_hora, periodo

TODOS = ""


def _tag_execucao(execucao: historico.Execucao) -> str:
    if execucao.situacao in (historico.FALHOU, historico.EM_ANDAMENTO) or execucao.erros:
        return "e"
    if execucao.tipo == historico.DESFAZER or execucao.desfeitos:
        return "n"
    return "a" if execucao.duplicados or execucao.com_aviso else ""


def _tag_arquivo(registro: historico.RegistroArquivo) -> str:
    if registro.status in ("ERRO", "BLOQUEADO"):
        return "e"
    if registro.status in ("IGNORADO", historico.DESFEITO) or registro.desfeito_em:
        return "n"
    return "a" if registro.duplicado else ""


def pode_desfazer(execucao: historico.Execucao | None) -> bool:
    return (execucao is not None and execucao.tipo == historico.PROCESSAMENTO
            and execucao.processados + execucao.copiados > execucao.desfeitos)


def filtro_historico(dados: dict[str, Any]) -> historico.FiltroHistorico:
    """Filtro da tela → FiltroHistorico. Período inválido → ValueError."""
    inicio, fim = periodo(dados.get("periodo", ""), dados.get("de", ""), dados.get("ate", ""))
    return historico.FiltroHistorico(
        texto=dados.get("texto", ""), inicio=inicio, fim=fim, banco=dados.get("banco", ""),
        layout=dados.get("layout", ""), status=dados.get("status", ""),
        processo=dados.get("processo", ""))


def campos_execucao(execucao: historico.Execucao) -> list[list[str]]:
    concluida = (execucao.concluida_em.strftime(FORMATO_DATA_HORA)
                 if execucao.concluida_em else "—")
    return [list(c) for c in [
        ("ID", execucao.id),
        ("Início", execucao.iniciada_em.strftime(FORMATO_DATA_HORA)),
        ("Conclusão", concluida),
        ("Situação", execucao.rotulo_situacao),
        ("Usuário", f"{execucao.usuario} (estação {execucao.estacao})"),
        ("Processo", execucao.rotulo_processo),
        ("Banco", execucao.banco_nome),
        ("Pastas", "\n".join(execucao.raizes)),
        ("Resultado", f"{execucao.total} item(ns): {execucao.processados} processado(s), "
                      f"{execucao.copiados} copiado(s), {execucao.ignorados} ignorado(s), "
                      f"{execucao.erros} erro(s), {execucao.duplicados} duplicado(s), "
                      f"{execucao.com_aviso} com aviso"),
        ("Tipo", execucao.rotulo_tipo
         + (f" de {execucao.execucao_origem}" if execucao.execucao_origem else "")),
        ("Nomenclatura", execucao.regra_nomenclatura
         or ("Padrão SPTA (anterior às regras configuráveis)"
             if execucao.tipo == historico.PROCESSAMENTO else "")),
        ("Logs CSV", "\n".join(execucao.logs_csv)),
        ("Versão do SPTA", execucao.versao_app),
    ]]


def campos_arquivo(registro: historico.RegistroArquivo) -> list[list[str]]:
    return [list(c) for c in [
        ("Status", registro.rotulo_status),
        ("Ação", registro.acao),
        ("Arquivo original", registro.nome_original),
        ("Caminho original", registro.caminho_original),
        ("Nome final", registro.nome_final),
        ("Caminho final", registro.caminho_final),
        ("Layout", registro.layout),
        ("Empresa", registro.empresa),
        ("Contrato / medição / NF", " / ".join(filter(None, [
            registro.contrato, registro.medicao, registro.nota_fiscal]))),
        ("Agência / conta", " / ".join(filter(None, [registro.agencia, registro.conta]))),
        ("Erro", registro.erro),
        ("Avisos", "\n".join(registro.avisos)),
        ("SHA-256", registro.hash_sha256),
        ("Tamanho", f"{registro.tamanho} bytes" if registro.tamanho is not None else ""),
        ("Desfeito em", f"{registro.desfeito_em} (ver execução de desfazer)"
         if registro.desfeito_em else ""),
        ("Execução", registro.execucao_id),
    ]]


class Historico:
    def historico_opcoes(self) -> dict[str, Any]:
        from spta.bancos import BANCOS

        nomes = {b.codigo: b.nome for b in BANCOS}
        try:
            bancos, layouts = historico.opcoes_de_filtro()
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Histórico indisponível: {erro}"}
        return {"processos": [[c, r] for c, r in historico.ROTULOS_PROCESSO.items()],
                "bancos": [[c, nomes.get(c, c)] for c in bancos], "layouts": list(layouts),
                "status": [[c, r] for c, r in historico.ROTULOS_STATUS.items()]}

    def historico_buscar(self, filtro: dict[str, Any], pagina: int = 0) -> dict[str, Any]:
        try:
            filtro_h = filtro_historico(filtro)
        except ValueError as erro:
            return {"aviso_filtro": f"Período inválido (use dd/mm/aaaa): {erro}"}
        try:
            execucoes, total = historico.buscar_execucoes(filtro_h, int(pagina))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ler o histórico:\n\n{erro}"}
        tamanho = historico.TAMANHO_PAGINA
        return {"total": total, "pagina": int(pagina), "paginas": max(1, -(-total // tamanho)),
                "execucoes": [{
                    "id": e.id, "tag": _tag_execucao(e), "pode_desfazer": pode_desfazer(e),
                    "valores": [data_hora(e.iniciada_em), e.rotulo_processo, e.rotulo_tipo,
                                e.usuario, e.banco_nome, e.total, e.processados, e.copiados,
                                e.ignorados, e.erros, e.duplicados, e.bloqueados,
                                e.rotulo_situacao, e.id],
                    "resumo": f"{e.id}  ·  {e.usuario} em {e.estacao}  ·  {e.rotulo_situacao}"
                              f"  ·  pasta(s): {'; '.join(e.raizes)}",
                    "campos": campos_execucao(e)} for e in execucoes]}

    def historico_arquivos(self, execucao_id: str) -> list[dict[str, Any]]:
        return [{"tag": _tag_arquivo(r),
                 "valores": [r.nome_original, r.nome_final or "—", r.caminho_final or "—",
                             r.layout, r.conta,
                             r.rotulo_status + (" · desfeito" if r.desfeito_em else ""),
                             " | ".join(filter(None, [r.erro, *r.avisos])),
                             r.caminho_original, r.hash_sha256],
                 "campos": campos_arquivo(r)}
                for r in historico.arquivos_da_execucao(execucao_id)]

    # ------------------------------------------------------------------ exportar
    def historico_exportar(self, filtro: dict[str, Any], destino: str) -> dict[str, str]:
        from spta import exportacao

        try:
            filtro_h = filtro_historico(filtro)
        except ValueError as erro:
            return {"erro": f"Período inválido (use dd/mm/aaaa): {erro}"}
        try:
            execucoes, arquivos = exportacao.exportar_historico(Path(destino), filtro_h)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível exportar:\n\n{erro}\n\nNenhum arquivo parcial "
                            f"foi deixado no destino."}
        return {"mensagem": f"Exportação concluída: {execucoes} execução(ões) e {arquivos} "
                            f"arquivo(s).\n\n{destino}"}

    # ------------------------------------------------------------------ desfazer
    def desfazer_planejar(self, execucao_id: str) -> dict[str, Any]:
        from spta import desfazer

        try:
            plano = desfazer.planejar(execucao_id)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível conferir o processamento:\n\n{erro}"}
        return {"permitido": plano.permitido, "bloqueios": list(plano.bloqueios),
                "linhas": [list(linha) for linha in plano.linhas_confirmacao()]}

    def desfazer_executar(self, execucao_id: str) -> dict[str, Any]:
        from spta import desfazer

        try:
            resultado = desfazer.executar(execucao_id)
        except Exception as erro:  # noqa: BLE001
            prefixo = ("Não foi possível desfazer porque: " if isinstance(erro, ValueError)
                       else "Erro ao desfazer: ")
            return {"erro": f"{prefixo}{erro}\n\nConsulte o histórico e os eventos."}
        if resultado.erros:
            detalhes = "\n".join(f"• {erro}" for erro in resultado.erros)
            return {"erro": f"{resultado.desfeitos} arquivo(s) devolvido(s), mas houve erro em "
                            f"{len(resultado.erros)}:\n\n{detalhes}\n\nTudo foi registrado no "
                            f"histórico ({resultado.execucao_id}).",
                    "desfeitos": resultado.desfeitos}
        return {"mensagem": f"Processamento desfeito: {resultado.desfeitos} arquivo(s) de volta "
                            f"ao caminho original.\n\nRegistrado no histórico "
                            f"({resultado.execucao_id}).", "desfeitos": resultado.desfeitos}

    # ------------------------------------------------------------------ arquivamento
    def arquivar_planejar(self, pasta: str) -> dict[str, Any]:
        from spta import arquivamento

        raiz, manter = Path(pasta), arquivamento.MESES_MANTIDOS
        meses = arquivamento.meses_arquivaveis(raiz, manter)
        if not meses:
            return {"meses": [], "mensagem": f"Nada a arquivar em {raiz}.\n\nSó entram as "
                                             f"pastas MM.AAAA anteriores aos últimos {manter} "
                                             f"meses."}
        lista = "\n".join(f"• {p.name}  →  {p.name}.zip" for p in meses)
        return {"meses": [p.name for p in meses],
                "pergunta": f"Arquivar {len(meses)} mês(es) de {raiz}?\n\n{lista}\n\nCada zip é "
                            f"conferido (SHA-256) antes de apagar os originais. Pode ser "
                            f"desfeito aqui no Histórico."}

    def arquivar_executar(self, pasta: str) -> dict[str, Any]:
        from spta import arquivamento

        raiz, manter = Path(pasta), arquivamento.MESES_MANTIDOS
        esperados = len(arquivamento.meses_arquivaveis(raiz, manter))
        try:
            resultados = arquivamento.arquivar_antigos(raiz, manter)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Erro ao arquivar: {erro}\n\nOs originais não foram apagados sem "
                            f"conferência."}
        linhas = "\n".join(f"• {r.zip.name}: {r.arquivos} arquivo(s), {r.economia:.0%} menor"
                           + (f" ({len(r.mantidos)} mantido(s) na pasta)" if r.mantidos else "")
                           for r in resultados)
        falhas = esperados - len(resultados)
        texto = f"Arquivamento concluído:\n\n{linhas}" if resultados else "Nada arquivado."
        if falhas:
            texto += f"\n\n{falhas} mês(es) não arquivado(s): veja Logs → Eventos."
        return {"mensagem": texto, "aviso": bool(falhas)}
