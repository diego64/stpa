"""=================================================================================================
 *  SPTA | telas_web/contas — tela Contas (apelido, empresa e CNPJ de cada conta)
 *  Lista   → contas cadastradas e, em cinza, as já vistas nos extratos ainda sem cadastro
 *  Ações   → salvar, excluir, definir como padrão e aplicar a todas (spta.cadastro)
 *  Obs: o padrão fica no banco local deste computador, nunca no código.
 *  ============================================================================================ """
from __future__ import annotations

from typing import Any

from spta import cadastro


def _padrao() -> dict[str, str]:
    padrao = cadastro.obter_padrao()
    return {"apelido": padrao.apelido, "empresa": padrao.empresa,
            "cnpj": cadastro.formatar_cnpj(padrao.cnpj)}


class Contas:
    def contas_listar(self) -> dict[str, Any]:
        from spta.bancos import BANCO_PADRAO, BANCOS

        cadastradas = cadastro.listar()
        conhecidas = cadastro.contas_conhecidas()
        situacao = f"{len(cadastradas)} conta(s) cadastrada(s)" + (
            f" · {len(conhecidas)} já vista(s) nos extratos sem cadastro (em cinza): "
            f"clique para cadastrar" if conhecidas else "")
        return {"cadastradas": [{"banco": c.banco, "agencia": c.agencia, "conta": c.conta,
                                 "apelido": c.apelido, "empresa": c.empresa,
                                 "cnpj": c.cnpj_formatado} for c in cadastradas],
                "sem_cadastro": [{"banco": b, "agencia": a, "conta": n}
                                 for b, a, n in conhecidas],
                "situacao": situacao, "padrao": _padrao(),
                "bancos": [b.codigo for b in BANCOS], "banco_padrao": BANCO_PADRAO.codigo}

    def contas_salvar(self, dados: dict[str, str]) -> dict[str, str]:
        try:
            salva = cadastro.salvar(cadastro.ContaCadastrada(
                dados.get("banco", ""), **{c: dados.get(c, "") for c in
                                           ("agencia", "conta", "apelido", "empresa", "cnpj")}))
        except ValueError as erro:
            return {"erro": str(erro)}
        return {"mensagem": f"Salvo: {salva}"}

    def contas_excluir(self, banco: str, conta: str) -> dict[str, str]:
        normal = cadastro.normalizar(cadastro.ContaCadastrada(banco, conta=conta))
        if not normal.conta:
            return {"erro": "Informe a conta."}
        if cadastro.excluir(normal.banco, normal.conta):
            return {"mensagem": f"Cadastro de {normal.conta} excluído."}
        return {"erro": "Esta conta não está cadastrada."}

    def contas_definir_padrao(self, apelido: str, empresa: str, cnpj: str) -> dict[str, str]:
        try:
            cadastro.definir_padrao(apelido=apelido, empresa=empresa, cnpj=cnpj)
        except ValueError as erro:
            return {"erro": str(erro)}
        return {"mensagem": "Padrão salvo neste computador."}

    def contas_padrao(self) -> dict[str, Any]:
        padrao = cadastro.obter_padrao()
        return {**_padrao(), "vazio": padrao.vazio}

    def contas_aplicar_padrao(self) -> dict[str, str]:
        try:
            total = cadastro.aplicar_padrao_a_todas()
        except ValueError as erro:
            return {"erro": str(erro)}
        return {"mensagem": f"{total} conta(s) atualizada(s)."}
