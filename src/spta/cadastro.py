"""=================================================================================================
 *  SPTA | cadastro — contas bancárias com apelido, empresa e CNPJ
 *  Uso         → variáveis {APELIDO}, {EMPRESA} e {CNPJ} das regras de nomenclatura; conta sem o
 *                dado que a regra usa fica BLOQUEADA no plano (nunca vai para pasta "chutada")
 *  Chave       → (banco, conta com DV), ex.: ("bb", "7001-0")
 *  Validação   → empresa/apelido viram nome de pasta: sem os caracteres proibidos no Windows e
 *                sem ponto ou espaço no fim; CNPJ com dígitos verificadores corretos
 *                (guardado só com os 14 dígitos)
 *  Descoberta  → contas_conhecidas(): contas já vistas nos extratos (histórico e saldos)
 *  Padrão      → apelido, empresa e CNPJ usados por padrão (quando as contas são da mesma
 *                empresa): ficam só no banco local (preferências), NUNCA no código-fonte;
 *                definir_padrao() / obter_padrao() / aplicar_padrao_a_todas()
 *  ============================================================================================ """
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from spta import persistencia
from spta.eventos import agora

TAMANHO_MAXIMO_TEXTO = 60
CHAVE_PADRAO = "cadastro_padrao"  # preferência local: {"apelido", "empresa", "cnpj"}
_PROIBIDOS = set('<>:"/\\|?*')
_CONTA_RE = re.compile(r"^\d{1,12}-[\dXx]$")
_AGENCIA_RE = re.compile(r"^\d{1,5}(-[\dXx])?$")  # CNAB240 traz o DV: 3001-9


@dataclass(frozen=True)
class ContaCadastrada:
    banco: str
    conta: str  # com DV, ex.: 7001-0
    agencia: str = ""
    apelido: str = ""
    empresa: str = ""
    cnpj: str = ""  # 14 dígitos ou vazio
    id: int | None = None

    @property
    def cnpj_formatado(self) -> str:
        return formatar_cnpj(self.cnpj)

    def __str__(self) -> str:
        extra = " · ".join(t for t in (self.apelido, self.empresa) if t)
        return f"{self.conta} ({self.banco})" + (f" — {extra}" if extra else "")


# =========================================================================== CNPJ
def so_digitos(texto: str) -> str:
    return "".join(c for c in texto if c.isdigit())


def cnpj_valido(texto: str) -> bool:
    digitos = so_digitos(texto)
    if len(digitos) != 14 or len(set(digitos)) == 1:
        return False
    numeros = [int(c) for c in digitos]
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(n * p for n, p in zip(numeros[:tamanho], pesos, strict=True))
        resto = soma % 11
        if numeros[tamanho] != (0 if resto < 2 else 11 - resto):
            return False
    return True


def formatar_cnpj(texto: str) -> str:
    d = so_digitos(texto)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else texto


# =========================================================================== validação
def _erros_de_texto(rotulo: str, texto: str) -> list[str]:
    erros = []
    if len(texto) > TAMANHO_MAXIMO_TEXTO:
        erros.append(f"{rotulo}: no máximo {TAMANHO_MAXIMO_TEXTO} caracteres")
    if proibidos := sorted(_PROIBIDOS & set(texto)):
        erros.append(f"{rotulo}: caracteres não permitidos {' '.join(proibidos)}")
    if texto and texto != texto.rstrip(". "):
        erros.append(f"{rotulo}: não pode terminar com ponto ou espaço")
    if any(ord(c) < 32 for c in texto):
        erros.append(f"{rotulo}: caracteres de controle não são permitidos")
    return erros


def normalizar(conta: ContaCadastrada) -> ContaCadastrada:
    return ContaCadastrada(conta.banco.strip().lower(), conta.conta.strip().upper(),
                           conta.agencia.strip(), " ".join(conta.apelido.split()),
                           " ".join(conta.empresa.split()), so_digitos(conta.cnpj), conta.id)


def validar(conta: ContaCadastrada) -> list[str]:
    """Motivos que impedem salvar (lista vazia = válida). Recebe a conta já normalizada."""
    erros = []
    if not conta.banco:
        erros.append("Banco: informe o banco")
    if not _CONTA_RE.match(conta.conta):
        erros.append("Conta: informe o número com o dígito, ex.: 7001-0")
    if conta.agencia and not _AGENCIA_RE.match(conta.agencia):
        erros.append("Agência: só números (com ou sem DV, ex.: 3001 ou 3001-9)")
    erros += _erros_de_texto("Apelido", conta.apelido)
    erros += _erros_de_texto("Empresa", conta.empresa)
    if conta.cnpj and not cnpj_valido(conta.cnpj):
        erros.append("CNPJ: número inválido (confira os dígitos)")
    if not (conta.apelido or conta.empresa or conta.cnpj):
        erros.append("Informe ao menos o apelido, a empresa ou o CNPJ")
    return erros


# =========================================================================== banco local
def _da_linha(linha) -> ContaCadastrada:
    return ContaCadastrada(linha["banco"], linha["conta"], linha["agencia"], linha["apelido"],
                           linha["empresa"], linha["cnpj"], linha["id"])


def listar(banco: str | None = None) -> list[ContaCadastrada]:
    with persistencia.conectar() as conexao:
        if banco:
            linhas = conexao.execute("SELECT * FROM contas WHERE banco = ? ORDER BY empresa, "
                                     "conta", (banco,)).fetchall()
        else:
            linhas = conexao.execute("SELECT * FROM contas ORDER BY banco, empresa, "
                                     "conta").fetchall()
    return [_da_linha(linha) for linha in linhas]


def mapa(banco: str) -> dict[str, ContaCadastrada]:
    """conta com DV → cadastro, de um banco (lido uma vez por análise)."""
    return {c.conta: c for c in listar(banco)}


def obter(banco: str, conta: str) -> ContaCadastrada | None:
    return mapa(banco).get(conta.strip().upper())


def salvar(conta: ContaCadastrada) -> ContaCadastrada:
    """Inclui ou altera (mesmo banco e conta = altera). ValueError com os motivos se inválida."""
    conta = normalizar(conta)
    if erros := validar(conta):
        raise ValueError("; ".join(erros))
    with persistencia.conectar() as conexao:
        conexao.execute(
            "INSERT INTO contas (banco, agencia, conta, apelido, empresa, cnpj, atualizado_em) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (banco, conta) DO UPDATE SET "
            "agencia = excluded.agencia, apelido = excluded.apelido, "
            "empresa = excluded.empresa, cnpj = excluded.cnpj, "
            "atualizado_em = excluded.atualizado_em",
            (conta.banco, conta.agencia, conta.conta, conta.apelido, conta.empresa, conta.cnpj,
             agora()))
        identificador = conexao.execute("SELECT id FROM contas WHERE banco = ? AND conta = ?",
                                        (conta.banco, conta.conta)).fetchone()[0]
    from spta import eventos

    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA, f"Conta cadastrada: {conta}",
                      acao="cadastrar conta")
    return ContaCadastrada(conta.banco, conta.conta, conta.agencia, conta.apelido,
                           conta.empresa, conta.cnpj, identificador)


def excluir(banco: str, conta: str) -> bool:
    with persistencia.conectar() as conexao:
        apagadas = conexao.execute("DELETE FROM contas WHERE banco = ? AND conta = ?",
                                   (banco, conta)).rowcount
    if apagadas:
        from spta import eventos

        eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                          f"Cadastro da conta {conta} ({banco}) excluído", acao="excluir conta")
    return bool(apagadas)


@dataclass(frozen=True)
class DadosPadrao:
    apelido: str = ""
    empresa: str = ""
    cnpj: str = ""  # 14 dígitos ou vazio

    @property
    def vazio(self) -> bool:
        return not (self.apelido or self.empresa or self.cnpj)


def obter_padrao() -> DadosPadrao:
    """Dados padrão gravados neste computador (vazio se ainda não definidos)."""
    from spta import preferencias

    valor = preferencias.obter(CHAVE_PADRAO, {})
    if not isinstance(valor, dict):
        return DadosPadrao()
    return DadosPadrao(*(str(valor.get(campo, "")) for campo in ("apelido", "empresa", "cnpj")))


def definir_padrao(apelido: str, empresa: str, cnpj: str) -> DadosPadrao:
    """Valida e grava os dados padrão no banco local. ValueError com os motivos se inválidos."""
    from spta import preferencias

    modelo = normalizar(ContaCadastrada("-", "0-0", "", apelido, empresa, cnpj))
    erros = [e for e in validar(modelo) if not e.startswith(("Conta:", "Banco:"))]
    if erros:
        raise ValueError("; ".join(erros))
    padrao = DadosPadrao(modelo.apelido, modelo.empresa, modelo.cnpj)
    if not preferencias.definir(CHAVE_PADRAO, {"apelido": padrao.apelido,
                                               "empresa": padrao.empresa,
                                               "cnpj": padrao.cnpj}):
        raise ValueError("Não foi possível gravar o padrão no banco local")
    return padrao


def aplicar_padrao_a_todas() -> int:
    """Grava apelido, empresa e CNPJ padrão em todas as contas (cadastradas e já vistas nos
    extratos sem cadastro). Devolve quantas foram gravadas."""
    padrao = obter_padrao()
    if padrao.vazio:
        raise ValueError("Defina antes o padrão (botão \"Definir como padrão\")")
    alvos = [(c.banco, c.agencia, c.conta) for c in listar()] + contas_conhecidas()
    for banco, agencia, numero in alvos:
        salvar(ContaCadastrada(banco, numero, agencia, padrao.apelido, padrao.empresa,
                               padrao.cnpj))
    return len(alvos)


def contas_conhecidas(dias: int = 400) -> list[tuple[str, str, str]]:
    """(banco, agência, conta) já vistas nos extratos processados ou importados e ainda sem
    cadastro, para facilitar o preenchimento."""
    from spta import pendencias

    vistas: dict[tuple[str, str], str] = {}
    for esperada in pendencias.presencas(date.today() - timedelta(days=dias)):
        vistas.setdefault((esperada.banco, esperada.numero), "")
    with persistencia.conectar() as conexao:
        for linha in conexao.execute("SELECT DISTINCT banco, agencia, conta FROM saldos"):
            vistas[(linha["banco"], linha["conta"])] = linha["agencia"]
        cadastradas = {(linha["banco"], linha["conta"])
                       for linha in conexao.execute("SELECT banco, conta FROM contas")}
    return sorted((banco, agencia, conta) for (banco, conta), agencia in vistas.items()
                  if (banco, conta) not in cadastradas)
