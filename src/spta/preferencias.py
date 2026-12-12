"""=================================================================================================
 *  SPTA | preferencias — preferências da interface entre sessões (banco local SQLite)
 *  Tabela  → a mesma "configuracoes" (chave/valor) já usada pela regra de nomenclatura;
 *            as chaves da interface começam com "ui." para não se misturar às do sistema
 *  Valores → gravados como JSON (texto, número, lista, dicionário)
 *  Falhas  → ler nunca derruba a tela: sem banco ou valor inválido, vale o padrão
 *  Últimas pastas → as 5 mais recentes, sem repetir (sem diferenciar maiúsculas); cada tela
 *            pode ter a sua lista (parâmetro chave: Dados bancários usa a padrão)
 *  ============================================================================================ """
from __future__ import annotations

import json
import os
from typing import Any

from spta import eventos, persistencia

PREFIXO = "ui."
CHAVE_ULTIMAS_PASTAS = "ultimas_pastas"
LIMITE_ULTIMAS_PASTAS = 5


def obter(chave: str, padrao: Any = None) -> Any:
    try:
        with persistencia.conectar() as conexao:
            linha = conexao.execute("SELECT valor FROM configuracoes WHERE chave = ?",
                                    (PREFIXO + chave,)).fetchone()
        return json.loads(linha[0]) if linha and linha[0] else padrao
    except Exception:  # noqa: BLE001 - preferência nunca impede a tela de abrir
        return padrao


def definir(chave: str, valor: Any) -> bool:
    """Grava a preferência. Devolve False (sem exceção) se o banco local não estiver acessível."""
    try:
        with persistencia.conectar() as conexao:
            conexao.execute(
                "INSERT INTO configuracoes (chave, valor, alterada_em, usuario) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor, "
                "alterada_em = excluded.alterada_em, usuario = excluded.usuario",
                (PREFIXO + chave, json.dumps(valor, ensure_ascii=False), eventos.agora(),
                 eventos.usuario_atual()))
        return True
    except Exception:  # noqa: BLE001
        return False


def _normalizar(pasta: str) -> str:
    return os.path.normpath(str(pasta))


def ultimas_pastas(chave: str = CHAVE_ULTIMAS_PASTAS) -> list[str]:
    valor = obter(chave, [])
    if not isinstance(valor, list):
        return []
    return [str(p) for p in valor if isinstance(p, str) and p][:LIMITE_ULTIMAS_PASTAS]


def registrar_pastas(pastas: list[str], chave: str = CHAVE_ULTIMAS_PASTAS) -> list[str]:
    """Põe as pastas no topo da lista (a primeira fica primeiro) e devolve a lista nova."""
    novas = [_normalizar(p) for p in pastas if p]
    lista: list[str] = []
    for pasta in [*novas, *ultimas_pastas(chave)]:
        if pasta.casefold() not in {p.casefold() for p in lista}:
            lista.append(pasta)
    lista = lista[:LIMITE_ULTIMAS_PASTAS]
    definir(chave, lista)
    return lista
