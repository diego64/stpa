"""=================================================================================================
 *  SPTA | nomenclatura — regras configuráveis de pasta e nome dos arquivos gerados
 *  Padrão   → REGRA_PADRAO reproduz EXATAMENTE a regra original do SPTA:
 *             pasta {MES}.{ANO}\\{DIA}.{MES}, arquivo {CONTA}, consolidado cnab_{DIA}_{MES}
 *  Outras   → só valem quando o usuário cria uma regra e a ativa (fica no banco local)
 *  Fixo     → extensão .txt, sufixos de repetição (1)/(2) e de sem movimento .1/.2, e a regra
 *             "nunca sobrescrever" continuam iguais para qualquer regra
 *  Variáveis → ver VARIAVEIS (ex.: {ANO}, {MES}, {DIA}, {CONTA}, {AGENCIA}, {DV}, {LAYOUT})
 *              {EMPRESA}, {APELIDO} e {CNPJ} vêm do cadastro de contas (spta.cadastro)
 *  ============================================================================================ """
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path, PureWindowsPath

from spta import eventos, persistencia
from spta.arquivos import EXTENSAO_SAIDA
from spta.dominio import ContaBancaria

CHAVE_REGRA_ATIVA = "regra_nomenclatura_ativa"
NOME_PADRAO = "Padrão SPTA"
TAMANHO_MAXIMO_NOME = 60

# variável → (descrição, exemplo). CONTA mantém a regra original: sem DV e sem o prefixo 204.
VARIAVEIS: dict[str, tuple[str, str]] = {
    "ANO": ("ano com 4 dígitos", "2026"),
    "AA": ("ano com 2 dígitos", "26"),
    "MES": ("mês com 2 dígitos", "12"),
    "DIA": ("dia com 2 dígitos", "01"),
    "CONTA": ("conta sem DV e sem o prefixo 204 (regra atual)", "551"),
    "CONTA_COMPLETA": ("conta sem DV, com o prefixo 204", "204551"),
    "DV": ("dígito verificador da conta", "5"),
    "AGENCIA": ("agência", "1234"),
    "BANCO": ("código do banco na compensação", "001"),
    "SIGLA": ("sigla do banco", "BB"),
    "LAYOUT": ("layout do arquivo", "CNAB200"),
    "EMPRESA": ("empresa da conta (cadastro de contas)", "EMPRESA EXEMPLO"),
    "APELIDO": ("apelido da conta (cadastro de contas)", "MOVIMENTO"),
    "CNPJ": ("CNPJ da empresa, só números (cadastro de contas)", "12345678000195"),
}
VARIAVEIS_DO_CADASTRO = frozenset({"EMPRESA", "APELIDO", "CNPJ"})
VARIAVEIS_DE_CONTA = frozenset({"CONTA", "CONTA_COMPLETA", "DV", "AGENCIA"}) | VARIAVEIS_DO_CADASTRO
_VARIAVEL_RE = re.compile(r"\{([^{}]*)\}")
_CARACTERES_PROIBIDOS = set('<>:"|?*')


@dataclass(frozen=True)
class RegraNomenclatura:
    nome: str
    pasta: str = "{MES}.{ANO}\\{DIA}.{MES}"
    arquivo: str = "{CONTA}"
    consolidado: str = "cnab_{DIA}_{MES}"  # CNAB240 com várias contas e nenhum lançamento
    id: int | None = None  # None = regra padrão embutida (não editável)

    @property
    def padrao(self) -> bool:
        return self.id is None

    @property
    def assinatura(self) -> str:
        """Identifica o formato (para saber se a regra mudou entre análise e processamento)."""
        return "|".join((self.pasta, self.arquivo, self.consolidado))


REGRA_PADRAO = RegraNomenclatura(NOME_PADRAO)


@dataclass(frozen=True)
class Contexto:
    data: date
    conta: ContaBancaria | None = None
    banco_compe: str = ""
    banco_sigla: str = ""
    layout: str = ""
    empresa: str = ""  # do cadastro de contas ("" = sem cadastro)
    apelido: str = ""
    cnpj: str = ""

    def valores(self) -> dict[str, str]:
        valores = {"ANO": f"{self.data:%Y}", "AA": f"{self.data:%y}", "MES": f"{self.data:%m}",
                   "DIA": f"{self.data:%d}", "BANCO": self.banco_compe,
                   "SIGLA": self.banco_sigla, "LAYOUT": self.layout}
        if self.conta is not None:
            valores.update(CONTA=self.conta.nome_arquivo, CONTA_COMPLETA=self.conta.numero_sem_dv,
                           DV=self.conta.numero.partition("-")[2], AGENCIA=self.conta.agencia,
                           EMPRESA=self.empresa, APELIDO=self.apelido, CNPJ=self.cnpj)
        return valores


def variaveis_usadas(regra: RegraNomenclatura) -> frozenset[str]:
    return frozenset(m.group(1).strip().upper() for modelo in (regra.pasta, regra.arquivo)
                     for m in _VARIAVEL_RE.finditer(modelo))


def usa_cadastro(regra: RegraNomenclatura) -> bool:
    return bool(variaveis_usadas(regra) & VARIAVEIS_DO_CADASTRO)


def faltando_no_cadastro(regra: RegraNomenclatura, contexto: Contexto) -> list[str]:
    """Variáveis do cadastro que a regra usa e que estão vazias para esta conta."""
    valores = contexto.valores()
    return sorted(v for v in variaveis_usadas(regra) & VARIAVEIS_DO_CADASTRO if not valores.get(v))


def _preencher(modelo: str, valores: dict[str, str]) -> str:
    return _VARIAVEL_RE.sub(lambda m: valores[m.group(1).strip().upper()], modelo)


def partes_da_pasta(regra: RegraNomenclatura, contexto: Contexto) -> list[str]:
    return [p for p in re.split(r"[\\/]", _preencher(regra.pasta, contexto.valores())) if p]


def pasta_destino(regra: RegraNomenclatura, raiz: Path, contexto: Contexto) -> Path:
    return raiz.joinpath(*partes_da_pasta(regra, contexto))


def nome_base(regra: RegraNomenclatura, contexto: Contexto) -> str:
    """Nome sem extensão nem sufixo (os sufixos (1)/.1 continuam sendo do planejador)."""
    modelo = regra.consolidado if contexto.conta is None else regra.arquivo
    return _preencher(modelo, contexto.valores())


# =========================================================================== validação
CONTEXTO_EXEMPLO = Contexto(date(2026, 12, 1), ContaBancaria("1234", "204551-5"), "001", "BB",
                            "CNAB200", "EMPRESA EXEMPLO", "MOVIMENTO", "12345678000195")


def _erros_do_modelo(rotulo: str, modelo: str, *, pasta: bool, com_conta: bool) -> list[str]:
    erros: list[str] = []
    if not modelo.strip():
        return [f"{rotulo}: informe o modelo"]
    sem_variaveis = _VARIAVEL_RE.sub("", modelo)
    if "{" in sem_variaveis or "}" in sem_variaveis:
        erros.append(f"{rotulo}: chave {{ ou }} sem par")
    for nome in (m.group(1).strip().upper() for m in _VARIAVEL_RE.finditer(modelo)):
        if nome not in VARIAVEIS:
            erros.append(f"{rotulo}: variável desconhecida {{{nome}}}")
        elif not com_conta and nome in VARIAVEIS_DE_CONTA:
            erros.append(f"{rotulo}: {{{nome}}} não existe no arquivo consolidado (várias contas)")
    proibidos = sorted(_CARACTERES_PROIBIDOS & set(sem_variaveis))
    if not pasta:
        proibidos += [c for c in "\\/" if c in sem_variaveis]
    if proibidos:
        erros.append(f"{rotulo}: caracteres não permitidos {' '.join(proibidos)}")
    if pasta:
        if PureWindowsPath(modelo).drive or modelo.strip()[:1] in "\\/":
            erros.append(f"{rotulo}: use um caminho relativo (dentro da pasta processada)")
        if any(p.strip() in (".", "..") for p in re.split(r"[\\/]", modelo)):
            erros.append(f"{rotulo}: '.' e '..' não são permitidos")
    return erros


def validar_regra(regra: RegraNomenclatura) -> list[str]:
    """Motivos que impedem salvar a regra (lista vazia = regra válida)."""
    erros: list[str] = []
    nome = regra.nome.strip()
    if not nome:
        erros.append("Nome da regra: informe um nome")
    elif len(nome) > TAMANHO_MAXIMO_NOME:
        erros.append(f"Nome da regra: no máximo {TAMANHO_MAXIMO_NOME} caracteres")
    erros += _erros_do_modelo("Pasta", regra.pasta, pasta=True, com_conta=True)
    erros += _erros_do_modelo("Arquivo", regra.arquivo, pasta=False, com_conta=True)
    erros += _erros_do_modelo("Consolidado", regra.consolidado, pasta=False, com_conta=False)
    usadas = {m.group(1).strip().upper() for m in _VARIAVEL_RE.finditer(regra.arquivo)}
    if not usadas & {"CONTA", "CONTA_COMPLETA"}:
        erros.append("Arquivo: precisa conter {CONTA} ou {CONTA_COMPLETA} "
                     "(senão contas diferentes teriam o mesmo nome)")
    if not erros:  # confere o resultado final com a validação de nomes do Windows
        from spta.validacao import problemas_do_nome
        for parte in partes_da_pasta(regra, CONTEXTO_EXEMPLO):
            erros += [f"Pasta: {p}" for p in problemas_do_nome(parte + EXTENSAO_SAIDA)]
        for contexto in (CONTEXTO_EXEMPLO, replace(CONTEXTO_EXEMPLO, conta=None)):
            erros += [f"Arquivo: {p}"
                      for p in problemas_do_nome(nome_base(regra, contexto) + EXTENSAO_SAIDA)]
    return list(dict.fromkeys(erros))


def exemplo(regra: RegraNomenclatura, contexto: Contexto = CONTEXTO_EXEMPLO) -> str:
    """Ex.: 12.2026\\01.12\\551.txt (a regra precisa ser válida)."""
    return str(PureWindowsPath(*partes_da_pasta(regra, contexto),
                               nome_base(regra, contexto) + EXTENSAO_SAIDA))


def exemplo_consolidado(regra: RegraNomenclatura) -> str:
    return exemplo(regra, replace(CONTEXTO_EXEMPLO, conta=None, layout="CNAB240"))


# =========================================================================== armazenamento
def _regra(linha) -> RegraNomenclatura:
    return RegraNomenclatura(nome=linha["nome"], pasta=linha["pasta"], arquivo=linha["arquivo"],
                             consolidado=linha["consolidado"], id=linha["id"])


def listar_regras() -> list[RegraNomenclatura]:
    """A regra padrão primeiro, depois as criadas pelo usuário (por nome)."""
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT * FROM regras_nomenclatura ORDER BY nome COLLATE NOCASE").fetchall()
    return [REGRA_PADRAO, *map(_regra, linhas)]


def obter_regra(regra_id: int) -> RegraNomenclatura | None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT * FROM regras_nomenclatura WHERE id = ?",
                                (regra_id,)).fetchone()
    return _regra(linha) if linha else None


def id_regra_ativa() -> int | None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT valor FROM configuracoes WHERE chave = ?",
                                (CHAVE_REGRA_ATIVA,)).fetchone()
    return int(linha[0]) if linha and linha[0] else None


def regra_ativa() -> RegraNomenclatura:
    """Regra em uso. Se a regra ativa sumiu do banco, volta para a padrão (e registra)."""
    regra_id = id_regra_ativa()
    if regra_id is None:
        return REGRA_PADRAO
    regra = obter_regra(regra_id)
    if regra is None:
        eventos.registrar(eventos.WARNING, eventos.CONFIGURACAO_ALTERADA,
                          f"regra de nomenclatura ativa #{regra_id} não encontrada; "
                          f"usando {NOME_PADRAO}")
        return REGRA_PADRAO
    return regra


def _nome_em_uso(conexao, nome: str, ignorar_id: int | None) -> bool:
    if nome.casefold() == NOME_PADRAO.casefold():
        return True
    return conexao.execute(
        "SELECT 1 FROM regras_nomenclatura WHERE nome = ? COLLATE NOCASE AND id IS NOT ?",
        (nome, ignorar_id)).fetchone() is not None


def salvar_regra(regra: RegraNomenclatura) -> RegraNomenclatura:
    """Cria (id None) ou altera uma regra. ValueError com os motivos se for inválida."""
    regra = replace(regra, nome=regra.nome.strip())
    erros = validar_regra(regra)
    if erros:
        raise ValueError("\n".join(erros))
    momento, usuario = eventos.agora(), eventos.usuario_atual()
    with persistencia.conectar() as conexao:
        if _nome_em_uso(conexao, regra.nome, regra.id):
            raise ValueError(f"Nome da regra: já existe uma regra chamada {regra.nome!r}")
        if regra.id is None:
            cursor = conexao.execute(
                "INSERT INTO regras_nomenclatura (nome, pasta, arquivo, consolidado, criada_em, "
                "alterada_em, usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (regra.nome, regra.pasta, regra.arquivo, regra.consolidado, momento, momento,
                 usuario))
            regra = replace(regra, id=cursor.lastrowid)
            acao = "criada"
        else:
            alteradas = conexao.execute(
                "UPDATE regras_nomenclatura SET nome = ?, pasta = ?, arquivo = ?, "
                "consolidado = ?, alterada_em = ?, usuario = ? WHERE id = ?",
                (regra.nome, regra.pasta, regra.arquivo, regra.consolidado, momento, usuario,
                 regra.id)).rowcount
            if not alteradas:
                raise ValueError("a regra não existe mais")
            acao = "alterada"
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"regra de nomenclatura {acao}: {regra.nome} → {exemplo(regra)}",
                      acao=f"regra {acao}", resultado="ok")
    return regra


def excluir_regra(regra_id: int) -> None:
    """Exclui uma regra criada pelo usuário. A regra ativa não pode ser excluída."""
    if id_regra_ativa() == regra_id:
        raise ValueError("a regra está em uso; ative outra antes de excluir")
    regra = obter_regra(regra_id)
    if regra is None:
        return
    with persistencia.conectar() as conexao:
        conexao.execute("DELETE FROM regras_nomenclatura WHERE id = ?", (regra_id,))
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"regra de nomenclatura excluída: {regra.nome}", acao="regra excluída",
                      resultado="ok")


def ativar_regra(regra_id: int | None) -> RegraNomenclatura:
    """Define a regra usada nas PRÓXIMAS análises (None = padrão). Nada já gerado muda."""
    regra = REGRA_PADRAO if regra_id is None else obter_regra(regra_id)
    if regra is None:
        raise ValueError("a regra não existe mais")
    with persistencia.conectar() as conexao:
        conexao.execute(
            "INSERT INTO configuracoes (chave, valor, alterada_em, usuario) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor, "
            "alterada_em = excluded.alterada_em, usuario = excluded.usuario",
            (CHAVE_REGRA_ATIVA, "" if regra_id is None else str(regra_id), eventos.agora(),
             eventos.usuario_atual()))
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"regra de nomenclatura ativa: {regra.nome} → {exemplo(regra)}",
                      acao="regra ativada", resultado="ok")
    return regra
