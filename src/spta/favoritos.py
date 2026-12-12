"""=================================================================================================
 *  SPTA | favoritos — pastas favoritas para seleção rápida (banco local SQLite)
 *  Obs: guardar um favorito não lê nem altera a pasta; ao usar, o SPTA só confere se ela existe.
 *  ============================================================================================ """
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from spta import eventos, persistencia

LIMITE_FAVORITOS = 30


@dataclass(frozen=True)
class Favorito:
    id: int
    caminho: str
    nome: str
    usado_em: str

    @property
    def existe(self) -> bool:
        return Path(self.caminho).is_dir()

    @property
    def rotulo(self) -> str:
        """Nome amigável e o caminho (para não confundir pastas de mesmo nome)."""
        return f"{self.nome}  —  {self.caminho}" if self.nome else self.caminho


def _normalizar(caminho: str | Path) -> str:
    return os.path.normpath(os.path.abspath(str(caminho)))


def listar() -> list[Favorito]:
    """Do mais usado recentemente para o mais antigo."""
    with persistencia.conectar() as conexao:
        linhas = conexao.execute(
            "SELECT id, caminho, nome, usado_em FROM favoritos "
            "ORDER BY usado_em DESC, criado_em DESC").fetchall()
    return [Favorito(r["id"], r["caminho"], r["nome"], r["usado_em"]) for r in linhas]


def adicionar(caminho: str | Path, nome: str = "") -> Favorito:
    caminho = _normalizar(caminho)
    if not Path(caminho).is_dir():
        raise ValueError(f"a pasta não existe: {caminho}")
    nome = nome.strip() or Path(caminho).name or caminho
    momento = eventos.agora()
    with persistencia.conectar() as conexao:
        if conexao.execute("SELECT 1 FROM favoritos WHERE caminho = ? COLLATE NOCASE",
                           (caminho,)).fetchone():
            raise ValueError(f"a pasta já está nos favoritos: {caminho}")
        if conexao.execute("SELECT count(*) FROM favoritos").fetchone()[0] >= LIMITE_FAVORITOS:
            raise ValueError(f"limite de {LIMITE_FAVORITOS} favoritos; remova algum antes")
        cursor = conexao.execute(
            "INSERT INTO favoritos (caminho, nome, criado_em, usado_em, usuario) "
            "VALUES (?, ?, ?, ?, ?)", (caminho, nome, momento, momento, eventos.usuario_atual()))
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA, f"favorito adicionado: {nome}",
                      arquivo=caminho, acao="favorito adicionado", resultado="ok")
    return Favorito(cursor.lastrowid, caminho, nome, momento)


def remover(favorito_id: int) -> None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT caminho FROM favoritos WHERE id = ?",
                                (favorito_id,)).fetchone()
        conexao.execute("DELETE FROM favoritos WHERE id = ?", (favorito_id,))
    if linha:
        eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA, "favorito removido",
                          arquivo=linha[0], acao="favorito removido", resultado="ok")


def renomear(favorito_id: int, nome: str) -> None:
    """Muda só o nome amigável (o caminho continua o mesmo)."""
    nome = nome.strip()
    if not nome:
        raise ValueError("informe um nome")
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT caminho, nome FROM favoritos WHERE id = ?",
                                (favorito_id,)).fetchone()
        if linha is None:
            raise ValueError("o favorito não existe mais")
        conexao.execute("UPDATE favoritos SET nome = ? WHERE id = ?", (nome, favorito_id))
    eventos.registrar(eventos.INFO, eventos.CONFIGURACAO_ALTERADA,
                      f"favorito renomeado: {linha[1]} → {nome}", arquivo=linha[0],
                      acao="favorito renomeado", resultado="ok")


def marcar_uso(favorito_id: int) -> None:
    with persistencia.conectar() as conexao:
        conexao.execute("UPDATE favoritos SET usado_em = ? WHERE id = ?",
                        (eventos.agora(), favorito_id))
