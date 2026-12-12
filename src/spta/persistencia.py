"""=================================================================================================
 *  SPTA | persistencia — banco de dados local (SQLite, biblioteca padrão do Python)
 *  Local      → %LOCALAPPDATA%\\SPTA\\spta.db  (ou a pasta da variável SPTA_DADOS)
 *  Esquema    → versionado por PRAGMA user_version; MIGRACOES aplicadas em ordem, cada uma
 *               numa transação. Antes de migrar um banco que já tem dados, é feita uma cópia
 *               de segurança (spta.db.vN.bak). Nada é apagado durante a atualização.
 *  Conexões   → uma por operação (abrir/fechar): seguro entre a thread da interface e a de
 *               trabalho; WAL permite ler o histórico enquanto um processamento grava.
 *  ============================================================================================ """
from __future__ import annotations

import os
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

VARIAVEL_PASTA_DADOS = "SPTA_DADOS"
NOME_BANCO = "spta.db"
TEMPO_ESPERA_BLOQUEIO_S = 10

# Cada item é uma versão do esquema: MIGRACOES[0] leva da versão 0 para a 1, e assim por
# diante. NUNCA altere uma migração já publicada: acrescente uma nova no fim da lista.
MIGRACOES: list[str] = [
    # v1 — histórico de processamentos, arquivos envolvidos e eventos (logs detalhados)
    """
    CREATE TABLE execucoes (
        id            TEXT PRIMARY KEY,
        tipo          TEXT NOT NULL DEFAULT 'PROCESSAMENTO',
        iniciada_em   TEXT NOT NULL,
        concluida_em  TEXT,
        usuario       TEXT NOT NULL DEFAULT '',
        estacao       TEXT NOT NULL DEFAULT '',
        banco         TEXT NOT NULL DEFAULT '',
        banco_nome    TEXT NOT NULL DEFAULT '',
        raizes        TEXT NOT NULL DEFAULT '',
        situacao      TEXT NOT NULL,
        total         INTEGER NOT NULL DEFAULT 0,
        processados   INTEGER NOT NULL DEFAULT 0,
        copiados      INTEGER NOT NULL DEFAULT 0,
        ignorados     INTEGER NOT NULL DEFAULT 0,
        erros         INTEGER NOT NULL DEFAULT 0,
        com_aviso     INTEGER NOT NULL DEFAULT 0,
        duplicados    INTEGER NOT NULL DEFAULT 0,
        logs_csv      TEXT NOT NULL DEFAULT '',
        versao_app    TEXT NOT NULL DEFAULT '',
        execucao_origem TEXT
    );
    CREATE INDEX ix_execucoes_inicio ON execucoes (iniciada_em);

    CREATE TABLE arquivos (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        execucao_id      TEXT NOT NULL REFERENCES execucoes (id),
        ordem            INTEGER NOT NULL,
        raiz             TEXT NOT NULL DEFAULT '',
        nome_original    TEXT NOT NULL,
        caminho_original TEXT NOT NULL,
        nome_final       TEXT NOT NULL DEFAULT '',
        caminho_final    TEXT NOT NULL DEFAULT '',
        layout           TEXT NOT NULL DEFAULT '',
        agencia          TEXT NOT NULL DEFAULT '',
        conta            TEXT NOT NULL DEFAULT '',
        status           TEXT NOT NULL,
        acao             TEXT NOT NULL DEFAULT '',
        avisos           TEXT NOT NULL DEFAULT '',
        erro             TEXT NOT NULL DEFAULT '',
        hash_sha256      TEXT,
        tamanho          INTEGER,
        duplicado        INTEGER NOT NULL DEFAULT 0,
        desfeito_em      TEXT,
        desfeito_por     TEXT
    );
    CREATE INDEX ix_arquivos_execucao ON arquivos (execucao_id);
    CREATE INDEX ix_arquivos_hash ON arquivos (hash_sha256);

    CREATE TABLE eventos (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        momento      TEXT NOT NULL,
        nivel        TEXT NOT NULL,
        evento       TEXT NOT NULL,
        execucao_id  TEXT,
        arquivo      TEXT NOT NULL DEFAULT '',
        acao         TEXT NOT NULL DEFAULT '',
        resultado    TEXT NOT NULL DEFAULT '',
        mensagem     TEXT NOT NULL DEFAULT '',
        usuario      TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX ix_eventos_momento ON eventos (momento);
    """,
    # v2 — validador (fase 2): itens bloqueados por execução
    """
    ALTER TABLE execucoes ADD COLUMN bloqueados INTEGER NOT NULL DEFAULT 0;
    """,
    # v3 — administração (fase 3): regras de nomenclatura, configurações e favoritos
    """
    CREATE TABLE regras_nomenclatura (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
        pasta       TEXT NOT NULL,
        arquivo     TEXT NOT NULL,
        consolidado TEXT NOT NULL,
        criada_em   TEXT NOT NULL,
        alterada_em TEXT NOT NULL,
        usuario     TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE configuracoes (
        chave       TEXT PRIMARY KEY,
        valor       TEXT NOT NULL DEFAULT '',
        alterada_em TEXT NOT NULL,
        usuario     TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE favoritos (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        caminho   TEXT NOT NULL UNIQUE COLLATE NOCASE,
        nome      TEXT NOT NULL DEFAULT '',
        criado_em TEXT NOT NULL,
        usado_em  TEXT NOT NULL,
        usuario   TEXT NOT NULL DEFAULT ''
    );
    ALTER TABLE execucoes ADD COLUMN regra_nomenclatura TEXT NOT NULL DEFAULT '';
    """,
    # v4 — monitoramento de pastas (fase 4); processar_automaticamente fica sempre 0 por ora
    """
    CREATE TABLE monitores (
        id                        INTEGER PRIMARY KEY AUTOINCREMENT,
        nome                      TEXT NOT NULL UNIQUE COLLATE NOCASE,
        pasta                     TEXT NOT NULL,
        banco                     TEXT NOT NULL,
        layouts                   TEXT NOT NULL DEFAULT '',
        incluir_subpastas         INTEGER NOT NULL DEFAULT 0,
        intervalo_seg             INTEGER NOT NULL DEFAULT 300,
        acao                      TEXT NOT NULL DEFAULT 'DETECTAR',
        ativo                     INTEGER NOT NULL DEFAULT 0,
        processar_automaticamente INTEGER NOT NULL DEFAULT 0,
        ultima_verificacao        TEXT NOT NULL DEFAULT '',
        ultimo_erro               TEXT NOT NULL DEFAULT '',
        criado_em                 TEXT NOT NULL,
        alterado_em               TEXT NOT NULL,
        usuario                   TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE monitor_arquivos (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        monitor_id    INTEGER NOT NULL,
        caminho       TEXT NOT NULL COLLATE NOCASE,
        tamanho       INTEGER NOT NULL,
        modificado    REAL NOT NULL,
        visto_em      TEXT NOT NULL,
        detectado_em  TEXT NOT NULL DEFAULT '',
        situacao      TEXT NOT NULL,
        layout        TEXT NOT NULL DEFAULT '',
        validacao     TEXT NOT NULL DEFAULT '',
        resumo        TEXT NOT NULL DEFAULT '',
        hash_sha256   TEXT NOT NULL DEFAULT '',
        duplicado     INTEGER NOT NULL DEFAULT 0,
        atualizado_em TEXT NOT NULL,
        UNIQUE (monitor_id, caminho)
    );
    CREATE INDEX ix_monitor_arquivos_situacao ON monitor_arquivos (monitor_id, situacao);
    """,
    # v5 — processos: dados bancários (.RET) e renomeação de PDF; campos do PDF por arquivo
    """
    ALTER TABLE execucoes ADD COLUMN processo TEXT NOT NULL DEFAULT 'BANCARIO';
    CREATE INDEX ix_execucoes_processo ON execucoes (processo, iniciada_em);
    ALTER TABLE arquivos ADD COLUMN empresa TEXT NOT NULL DEFAULT '';
    ALTER TABLE arquivos ADD COLUMN contrato TEXT NOT NULL DEFAULT '';
    ALTER TABLE arquivos ADD COLUMN medicao TEXT NOT NULL DEFAULT '';
    ALTER TABLE arquivos ADD COLUMN nota_fiscal TEXT NOT NULL DEFAULT '';
    """,
    # v6 — extrato faltando: data do movimento lida do conteúdo (AAAA-MM-DD) e as contas que o
    # arquivo cobre ("7001-0, 10101-3"). Linhas antigas ficam '' (pendencias lê dos avisos).
    """
    ALTER TABLE arquivos ADD COLUMN data_conteudo TEXT NOT NULL DEFAULT '';
    ALTER TABLE arquivos ADD COLUMN contas_cobertas TEXT NOT NULL DEFAULT '';
    CREATE INDEX ix_arquivos_data_conteudo ON arquivos (data_conteudo);
    """,
    # v7 — valores dos extratos: saldos por conta/dia e lançamentos (texto decimal, ex.
    # "-65.62"). Chave (hash, conta): o mesmo conteúdo nunca conta duas vezes; o mais recente
    # substitui. execucao_id/ordem ligam à linha de arquivos (desfeito = deixa de contar);
    # NULL = importado de uma pasta já organizada (--importar-valores).
    """
    CREATE TABLE saldos (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        hash_sha256    TEXT NOT NULL,
        banco          TEXT NOT NULL,
        agencia        TEXT NOT NULL DEFAULT '',
        conta          TEXT NOT NULL,
        data           TEXT NOT NULL DEFAULT '',
        saldo_anterior TEXT,
        saldo_final    TEXT,
        layout         TEXT NOT NULL DEFAULT '',
        caminho        TEXT NOT NULL DEFAULT '',
        execucao_id    TEXT,
        ordem          INTEGER,
        gravado_em     TEXT NOT NULL,
        UNIQUE (hash_sha256, conta)
    );
    CREATE INDEX ix_saldos_conta_data ON saldos (banco, conta, data);
    CREATE TABLE lancamentos (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        hash_sha256 TEXT NOT NULL,
        banco       TEXT NOT NULL,
        agencia     TEXT NOT NULL DEFAULT '',
        conta       TEXT NOT NULL,
        data        TEXT NOT NULL DEFAULT '',
        valor       TEXT NOT NULL,
        descricao   TEXT NOT NULL DEFAULT '',
        documento   TEXT NOT NULL DEFAULT '',
        caminho     TEXT NOT NULL DEFAULT '',
        execucao_id TEXT,
        ordem       INTEGER
    );
    CREATE INDEX ix_lancamentos_hash_conta ON lancamentos (hash_sha256, conta);
    CREATE INDEX ix_lancamentos_conta_data ON lancamentos (banco, conta, data);
    """,
    # v8 — cadastro de contas: apelido, empresa e CNPJ ({APELIDO}, {EMPRESA}, {CNPJ} na
    # nomenclatura). conta = número com DV, como no extrato (ex.: 7001-0); cnpj só dígitos.
    """
    CREATE TABLE contas (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        banco         TEXT NOT NULL,
        agencia       TEXT NOT NULL DEFAULT '',
        conta         TEXT NOT NULL,
        apelido       TEXT NOT NULL DEFAULT '',
        empresa       TEXT NOT NULL DEFAULT '',
        cnpj          TEXT NOT NULL DEFAULT '',
        atualizado_em TEXT NOT NULL,
        UNIQUE (banco, conta)
    );
    """,
    # v9 — arquivamento de meses em zip: um registro por zip criado (os arquivos que entraram
    # nele ficam em arquivos, status ARQUIVADO). sha256 = do zip, conferido antes de desfazer.
    """
    CREATE TABLE arquivamentos (
        execucao_id     TEXT PRIMARY KEY REFERENCES execucoes(id),
        zip             TEXT NOT NULL,
        sha256          TEXT NOT NULL,
        pasta           TEXT NOT NULL,
        arquivos        INTEGER NOT NULL,
        bytes_originais INTEGER NOT NULL,
        bytes_zip       INTEGER NOT NULL,
        criado_em       TEXT NOT NULL,
        desfeito_em     TEXT
    );
    """,
]
VERSAO_ESQUEMA = len(MIGRACOES)


def pasta_dados() -> Path:
    if pasta := os.environ.get(VARIAVEL_PASTA_DADOS):
        return Path(pasta)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "SPTA"


def caminho_banco() -> Path:
    return pasta_dados() / NOME_BANCO


def _versao(conexao: sqlite3.Connection) -> int:
    return conexao.execute("PRAGMA user_version").fetchone()[0]


def _tem_dados(conexao: sqlite3.Connection) -> bool:
    consulta = "SELECT count(*) FROM sqlite_master WHERE type = 'table'"
    return conexao.execute(consulta).fetchone()[0] > 0


def _migrar(conexao: sqlite3.Connection, caminho: Path) -> None:
    atual = _versao(conexao)
    if atual > VERSAO_ESQUEMA:
        raise RuntimeError(f"o banco de dados {caminho} é de uma versão mais nova do SPTA "
                           f"(esquema {atual}; esta versão conhece até {VERSAO_ESQUEMA})")
    if atual == VERSAO_ESQUEMA:
        return
    if _tem_dados(conexao):  # cópia de segurança antes de mexer num banco já usado
        conexao.execute("PRAGMA wal_checkpoint(FULL)")
        shutil.copy2(caminho, caminho.with_name(f"{caminho.name}.v{atual}.bak"))
    for versao in range(atual, VERSAO_ESQUEMA):
        conexao.execute("BEGIN")
        try:
            for comando in MIGRACOES[versao].split(";"):
                if comando.strip():
                    conexao.execute(comando)
            conexao.execute(f"PRAGMA user_version = {versao + 1}")
            conexao.execute("COMMIT")
        except BaseException:
            conexao.execute("ROLLBACK")
            raise


_preparados: set[Path] = set()


@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    """Abre o banco (criando/migrando se preciso). Confirma ao sair sem erro; desfaz se houver."""
    caminho = caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho, timeout=TEMPO_ESPERA_BLOQUEIO_S, isolation_level=None)
    try:
        conexao.row_factory = sqlite3.Row
        conexao.execute("PRAGMA foreign_keys = ON")
        if caminho not in _preparados:
            conexao.execute("PRAGMA journal_mode = WAL")
            _migrar(conexao, caminho)
            _preparados.add(caminho)
        conexao.execute("BEGIN")
        try:
            yield conexao
            conexao.execute("COMMIT")
        except BaseException:
            conexao.execute("ROLLBACK")
            raise
    finally:
        conexao.close()


def versao_do_banco() -> int:
    with conectar() as conexao:
        return _versao(conexao)
