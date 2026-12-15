"""=================================================================================================
 *  SPTA | telas_web/sistema — telas Layouts, Configurações e Ajuda (seção Sistema do menu)
 *  Layouts       → layouts_dados: bancos e layouts na ordem de identificação (cabeçalho de cada
 *                  leitor, como a tela antiga)
 *  Configurações → configuracoes_dados + regra_conferir/salvar/excluir/ativar (spta.nomenclatura)
 *                  e os parâmetros em uso (somente leitura)
 *  Ajuda         → ajuda_dados: as mesmas seções, atalhos e linha de comando da tela antiga
 *  ============================================================================================ """
from __future__ import annotations

from typing import Any

from spta import __version__, nomenclatura


def _regra_js(regra: nomenclatura.RegraNomenclatura, ativa: int | None) -> dict[str, Any]:
    return {"id": regra.id, "nome": regra.nome, "pasta": regra.pasta, "arquivo": regra.arquivo,
            "consolidado": regra.consolidado, "exemplo": nomenclatura.exemplo(regra),
            "ativa": regra.id == ativa, "padrao": regra.padrao}


def _regra_de(dados: dict[str, Any]) -> nomenclatura.RegraNomenclatura:
    return nomenclatura.RegraNomenclatura(
        nome=str(dados.get("nome", "")), pasta=str(dados.get("pasta", "")),
        arquivo=str(dados.get("arquivo", "")), consolidado=str(dados.get("consolidado", "")),
        id=dados.get("id"))


class Sistema:
    # ------------------------------------------------------------------ Layouts
    def layouts_dados(self) -> list[dict[str, Any]]:
        from spta.bancos import BANCOS
        from spta.interface.paginas.layouts import SEM_FORMATO, layouts_registrados

        return [{"nome": b.nome, "compe": b.compe, "tem_formato": b.tem_formato,
                 "sem_formato": SEM_FORMATO,
                 "layouts": [{"ordem": d.ordem, "nome": d.nome, "titulo": d.titulo,
                              "detalhes": d.detalhes, "modulo": d.modulo}
                             for d in layouts_registrados(b)]}
                for b in BANCOS]

    # ------------------------------------------------------------------ Configurações
    def configuracoes_dados(self) -> dict[str, Any]:
        from spta.interface.componentes.editor_regra import CAMPOS
        from spta.interface.paginas.configuracoes import configuracoes_atuais

        aviso = ""
        try:
            regras = nomenclatura.listar_regras()
            ativa = nomenclatura.id_regra_ativa()
        except Exception as erro:  # noqa: BLE001 - mostra o problema sem derrubar a tela
            aviso, regras, ativa = f"Banco local indisponível: {erro}", [
                nomenclatura.REGRA_PADRAO], None
        return {"regras": [_regra_js(r, ativa) for r in regras], "aviso": aviso,
                "grupos": [{"titulo": g, "itens": [list(i) for i in itens]}
                           for g, itens in configuracoes_atuais()],
                "campos": [list(c) for c in CAMPOS],
                "variaveis": [[n, d] for n, (d, _ex) in nomenclatura.VARIAVEIS.items()]}

    def regra_conferir(self, dados: dict[str, Any]) -> dict[str, Any]:
        regra = _regra_de(dados)
        erros = nomenclatura.validar_regra(regra)
        if erros:
            return {"erros": erros}
        return {"erros": [], "exemplo": nomenclatura.exemplo(regra),
                "consolidado": nomenclatura.exemplo_consolidado(regra)}

    def regra_salvar(self, dados: dict[str, Any]) -> dict[str, Any]:
        regra = _regra_de(dados)
        if erros := nomenclatura.validar_regra(regra):
            return {"erros": erros}
        try:
            salva = nomenclatura.salvar_regra(regra)
        except Exception as erro:  # noqa: BLE001 - mostra o motivo e mantém o formulário
            return {"erros": [str(erro)]}
        ativa = nomenclatura.id_regra_ativa()
        return {"erros": [], "regra": _regra_js(salva, ativa),
                "em_uso": salva.id is not None and salva.id == ativa}

    def regra_excluir(self, regra_id: int) -> dict[str, str]:
        try:
            nomenclatura.excluir_regra(int(regra_id))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível excluir:\n\n{erro}"}
        return {}

    def regra_ativar(self, regra_id: int | None) -> dict[str, str]:
        try:
            nomenclatura.ativar_regra(None if regra_id is None else int(regra_id))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ativar a regra:\n\n{erro}"}
        return {}

    # ------------------------------------------------------------------ Ajuda
    def ajuda_dados(self) -> dict[str, Any]:
        from spta.interface import atalhos
        from spta.interface.paginas.ajuda import LINHA_DE_COMANDO, SECOES

        return {"versao": __version__,
                "secoes": [{"titulo": t, "paragrafos": list(p)} for t, _icone, p in SECOES],
                "atalhos": [{"grupo": g, "itens": [[a.teclas, a.descricao] for a in itens]}
                            for g, itens in atalhos.por_grupo()],
                "linha_de_comando": LINHA_DE_COMANDO}
