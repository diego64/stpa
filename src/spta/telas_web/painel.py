"""=================================================================================================
 *  SPTA | telas_web/painel — tela Painel: números do histórico (somente leitura)
 *  Ordem    → filtros (processo, período, agrupar por) | indicadores | gráfico | tabela
 *  Processo → Dados bancários ou Renomear PDF: troca agrupamentos, títulos e números, com os
 *             mesmos textos da tela antiga (interface/paginas/painel)
 *  Obs: os dados vêm de spta.painel.montar.
 *  ============================================================================================ """
from __future__ import annotations

from typing import Any

from spta import historico, painel
from spta.telas_web.comum import texto_data


def _indicadores_pdf(dados: painel.Painel) -> dict[str, list[str]]:
    t = dados.total
    erro = dados.processamentos_com_erro
    return {
        "processamentos": [str(dados.processamentos), f"Cliques em Renomear no período; "
                           f"{erro} com erro ou bloqueio.", f"{erro} com erro" if erro else ""],
        "processados": [str(t.processados), f"PDFs renomeados no padrão. {t.desfeitos} "
                        f"desfeito(s) depois.", f"{t.desfeitos} desfeito(s)" if t.desfeitos
                        else ""],
        "sucessos": [str(t.sucessos), "Renomeados sem nenhum aviso.", ""],
        "avisos": [str(t.avisos), "Renomeados com aviso (ex.: conteúdo já renomeado antes).",
                   ""],
        "erros": [str(t.erros), f"PDFs com erro ou bloqueados na conferência final "
                  f"({t.bloqueados} bloqueado(s)); não renomeados.",
                  f"{t.bloqueados} bloq." if t.bloqueados else ""],
        "duplicados": [str(t.duplicados), "Conteúdo já renomeado antes (mesmo SHA-256).", ""],
        "ignorados": [str(dados.empresas), f"Empresas distintas nos PDFs renomeados; "
                      f"{dados.contratos} contrato(s).",
                      f"{dados.contratos} contrato(s)" if dados.contratos else ""],
    }


def _indicadores_bancarios(dados: painel.Painel) -> dict[str, list[str]]:
    t = dados.total
    erro = dados.processamentos_com_erro
    return {
        "processamentos": [str(dados.processamentos), f"Execuções de processamento no "
                           f"período; {erro} com erro ou bloqueio.",
                           f"{erro} com erro" if erro else ""],
        "processados": [str(t.processados), f"Arquivos gerados (um por conta) a partir de "
                        f"{dados.arquivos_de_origem} arquivo(s) de origem. {t.desfeitos} "
                        f"desfeito(s) depois.", f"{dados.arquivos_de_origem} origem(ns)"],
        "sucessos": [str(t.sucessos), "Processados sem nenhum aviso.", ""],
        "avisos": [str(t.avisos), "Processados, mas com aviso a conferir (várias contas, nome "
                   "repetido, duplicidade...).", ""],
        "erros": [str(t.erros), f"Itens com erro ou bloqueados pela validação "
                  f"({t.bloqueados} bloqueado(s)); não processados.",
                  f"{t.bloqueados} bloq." if t.bloqueados else ""],
        "duplicados": [str(t.duplicados), "Conteúdo já processado antes (mesmo SHA-256).", ""],
        "ignorados": [str(t.ignorados), "Arquivos que não são extrato do banco ou não são "
                      ".RET.", ""],
    }


def _linha(nome: str, c: painel.Contagem) -> list:
    taxa = f"{100 * c.processados / c.itens:.0f}%" if c.itens else "—"
    return [nome, c.itens, c.processados, c.sucessos, c.avisos, c.erros, c.ignorados,
            c.duplicados, c.desfeitos, taxa]


class Painel:
    def painel_opcoes(self) -> dict[str, Any]:
        return {"processos": [[c, historico.ROTULOS_PROCESSO[c]]
                              for c in painel.AGRUPAMENTOS_POR_PROCESSO],
                "agrupamentos": {c: list(a) for c, a in painel.AGRUPAMENTOS_POR_PROCESSO.items()}}

    def painel_dados(self, processo: str, nome_periodo: str, de: str, ate: str,
                     agrupar: str) -> dict[str, Any]:
        from spta.interface.paginas.painel import (
            TITULO_GRAFICO,
            TITULO_GRAFICO_PDF,
            TITULOS_INDICADORES,
        )
        from spta.telas_web.comum import periodo

        try:
            inicio, fim = periodo(nome_periodo, de, ate)
        except ValueError as erro:
            return {"aviso": f"Período inválido (use dd/mm/aaaa): {erro}"}
        opcoes = painel.AGRUPAMENTOS_POR_PROCESSO.get(processo)
        if opcoes is None:
            processo, opcoes = historico.PROCESSO_BANCARIO, painel.AGRUPAMENTOS
        if agrupar not in opcoes:
            agrupar = opcoes[0]
        try:
            dados = painel.montar(inicio, fim, agrupar, processo)
        except Exception as erro:  # noqa: BLE001
            return {"aviso": f"Banco local indisponível: {erro}"}
        pdf = dados.processo == historico.PROCESSO_PDF
        valores = _indicadores_pdf(dados) if pdf else _indicadores_bancarios(dados)
        titulos = {"processamentos": "Processamentos", "processados": "Itens processados",
                   "sucessos": "Sem aviso", "avisos": "Com aviso", "erros": "Erros",
                   "duplicados": "Duplicidades", "ignorados": "Ignorados"}
        titulos.update({c: t for c, (t, _i) in TITULOS_INDICADORES[dados.processo].items()})
        titulo_grafico = (TITULO_GRAFICO_PDF if pdf else TITULO_GRAFICO)[dados.granularidade]
        tabela = [{"tag": "e" if c.erros else "a" if c.avisos else "", "valores": _linha(n, c)}
                  for n, c in dados.grupos]
        if dados.grupos:
            tabela.append({"tag": "n", "valores": _linha("Total", dados.total)})
        return {
            "processo": dados.processo, "agrupar": agrupar, "agrupamentos": list(opcoes),
            "indicadores": [{"chave": c, "titulo": titulos[c], "valor": v[0], "legenda": v[1],
                             "extra": v[2]} for c, v in valores.items()],
            "grafico": {"titulo": f"{titulo_grafico}   ·   {texto_data(dados.inicio) or 'início'}"
                                  f" a {texto_data(dados.fim) or 'hoje'}",
                        "vazio": ("Nenhum processamento no período." if not pdf
                                  else "Nenhuma renomeação de PDF no período.")
                        if dados.vazio else "",
                        "barras": [{"rotulo": b.rotulo, "valor": b.contagem.processados,
                                    "dica": f"{b.rotulo}: {b.contagem.processados} "
                                            f"processado(s)\n{b.contagem.sucessos} sem aviso · "
                                            f"{b.contagem.avisos} com aviso\n{b.contagem.erros} "
                                            f"erro(s) · {b.contagem.ignorados} ignorado(s) · "
                                            f"{b.contagem.duplicados} duplicado(s)"}
                                   for b in dados.serie]},
            "tabela": {"titulo": f"Por {dados.agrupamento.lower()}", "linhas": tabela}}
