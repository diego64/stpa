"""=================================================================================================
 *  SPTA | arquivamento — guarda meses antigos (pastas MM.AAAA) num zip conferido e reversível
 *  Candidatos → pastas MM.AAAA direto na raiz, anteriores aos últimos ``manter_meses`` meses
 *  Arquivar   → 1. inventário com SHA-256 de cada arquivo
 *               2. zip temporário (com SPTA_manifesto.json dentro) e conferência: cada entrada
 *                  relida do zip tem o MESMO SHA-256 do original
 *               3. só então o zip ganha o nome final (MM.AAAA.zip, nunca sobrescreve) e os
 *                  originais saem (cada um só se tamanho e data não mudaram desde o inventário)
 *               4. histórico (processo Arquivamento, status ARQUIVADO) e evento
 *  Desfazer   → zip intacto (SHA-256 do registro); extrai cada arquivo ao caminho original
 *               (criação exclusiva: nunca sobrescreve), confere o SHA-256 e devolve a data de
 *               modificação; o zip só é apagado se TODOS voltaram
 *  Obs: qualquer falha antes do passo 3 apaga só o zip temporário; os originais ficam intactos.
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath

from spta import eventos, historico, persistencia
from spta.arquivos import calcular_sha256
from spta.dominio import Status
from spta.eventos import agora

RE_PASTA_MES = re.compile(r"^(\d{2})\.(\d{4})$")
RE_ZIP_MES = re.compile(r"^\d{2}\.\d{4}\.zip$", re.IGNORECASE)
NOME_MANIFESTO = "SPTA_manifesto.json"
MESES_MANTIDOS = 3
LAYOUT_ARQUIVO = "ZIP"
_BLOCO = 1024 * 1024


@dataclass(frozen=True)
class ArquivoInventariado:
    caminho: Path
    nome_no_zip: str  # relativo à raiz, com "/" (ex.: 05.2026/01.05/7001.txt)
    tamanho: int
    modificado_ns: int
    sha256: str


@dataclass
class ResultadoArquivamento:
    execucao_id: str
    zip: Path
    arquivos: int = 0
    bytes_originais: int = 0
    bytes_zip: int = 0
    mantidos: list[str] = field(default_factory=list)  # mudaram durante o arquivamento

    @property
    def economia(self) -> float:
        return 1 - self.bytes_zip / self.bytes_originais if self.bytes_originais else 0.0


# =========================================================================== candidatos
def _mes_da_pasta(pasta: Path) -> date | None:
    if not (achado := RE_PASTA_MES.match(pasta.name)):
        return None
    mes, ano = int(achado.group(1)), int(achado.group(2))
    return date(ano, mes, 1) if 1 <= mes <= 12 and 2000 <= ano <= 2100 else None


def _limite(hoje: date, manter_meses: int) -> date:
    """Primeiro dia do mais antigo mês mantido (ex.: dez/2026 com 3 → 01/10/2026)."""
    total = hoje.year * 12 + hoje.month - 1 - (manter_meses - 1)
    return date(total // 12, total % 12 + 1, 1)


def meses_arquivaveis(raiz: Path, manter_meses: int = MESES_MANTIDOS,
                      hoje: date | None = None) -> list[Path]:
    """Pastas MM.AAAA da raiz mais antigas que os últimos ``manter_meses`` (o mês atual conta),
    com arquivos e ainda sem zip. Em ordem cronológica."""
    if manter_meses < 1:
        raise ValueError("mantenha ao menos o mês atual (manter_meses >= 1)")
    limite = _limite(hoje or date.today(), manter_meses)
    candidatas = []
    for pasta in raiz.iterdir() if raiz.is_dir() else ():
        mes = _mes_da_pasta(pasta)
        if (mes is not None and mes < limite and pasta.is_dir()
                and not (raiz / f"{pasta.name}.zip").exists()
                and any(p.is_file() for p in pasta.rglob("*"))):
            candidatas.append((mes, pasta))
    return [pasta for _mes, pasta in sorted(candidatas)]


# =========================================================================== arquivar
def _inventario(pasta: Path) -> list[ArquivoInventariado]:
    raiz = pasta.parent
    itens = []
    for caminho in sorted(p for p in pasta.rglob("*") if p.is_file()):
        info = caminho.stat()
        itens.append(ArquivoInventariado(caminho, caminho.relative_to(raiz).as_posix(),
                                         info.st_size, info.st_mtime_ns,
                                         calcular_sha256(caminho)))
    return itens


def _sha256_da_entrada(pacote: zipfile.ZipFile, nome: str) -> str:
    resumo = hashlib.sha256()
    with pacote.open(nome) as entrada:
        while bloco := entrada.read(_BLOCO):
            resumo.update(bloco)
    return resumo.hexdigest()


def _gravar_e_conferir(temporario: Path, inventario: list[ArquivoInventariado]) -> None:
    manifesto = {"gerado_por": "SPTA", "criado_em": agora(), "arquivos": [
        {"nome": i.nome_no_zip, "tamanho": i.tamanho, "modificado_ns": i.modificado_ns,
         "sha256": i.sha256} for i in inventario]}
    with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pacote:
        for item in inventario:
            pacote.write(item.caminho, item.nome_no_zip)
        pacote.writestr(NOME_MANIFESTO, json.dumps(manifesto, ensure_ascii=False, indent=1))
    with zipfile.ZipFile(temporario) as pacote:  # relê tudo do disco antes de apagar algo
        nomes = set(pacote.namelist()) - {NOME_MANIFESTO}
        if nomes != {i.nome_no_zip for i in inventario}:
            raise OSError("o zip não contém exatamente os arquivos da pasta")
        for item in inventario:
            if _sha256_da_entrada(pacote, item.nome_no_zip) != item.sha256:
                raise OSError(f"conferência falhou: {item.nome_no_zip} difere no zip")


def _remover_pastas_vazias(pasta: Path) -> None:
    """Das mais fundas para cima; pasta com algo dentro (arquivo mantido) fica."""
    subpastas = sorted((p for p in pasta.rglob("*") if p.is_dir()),
                       key=lambda p: len(p.parts), reverse=True)
    for sub in [*subpastas, pasta]:
        with contextlib.suppress(OSError):
            sub.rmdir()


def arquivar_mes(pasta: Path) -> ResultadoArquivamento:
    """Arquiva uma pasta MM.AAAA. ValueError se não for possível começar (nada é alterado);
    OSError na gravação/conferência: o zip temporário é apagado e os originais ficam."""
    if _mes_da_pasta(pasta) is None or not pasta.is_dir():
        raise ValueError(f"não é uma pasta de mês (MM.AAAA): {pasta}")
    raiz = pasta.parent
    destino = raiz / f"{pasta.name}.zip"
    if destino.exists():
        raise ValueError(f"já existe {destino.name}; nada foi alterado")
    inventario = _inventario(pasta)
    if not inventario:
        raise ValueError(f"a pasta {pasta.name} não tem arquivos")

    execucao_id = historico.novo_id()
    historico.iniciar_execucao(execucao_id, "", "Arquivamento", [raiz],
                               regra_nomenclatura=f"zip de {pasta.name}",
                               processo=historico.PROCESSO_ARQUIVO)
    resultado = ResultadoArquivamento(execucao_id, destino)
    descritor, nome_temporario = tempfile.mkstemp(prefix=".spta_arquivando_", suffix=".zip",
                                                  dir=raiz)
    os.close(descritor)
    temporario = Path(nome_temporario)
    try:
        _gravar_e_conferir(temporario, inventario)
        temporario.rename(destino)  # no Windows falha se o destino surgiu: nunca sobrescreve
    except BaseException:
        temporario.unlink(missing_ok=True)
        historico.marcar_falha(execucao_id)
        raise

    removidos: list[ArquivoInventariado] = []
    for item in inventario:
        try:
            info = item.caminho.stat()
            if (info.st_size, info.st_mtime_ns) != (item.tamanho, item.modificado_ns):
                resultado.mantidos.append(f"{item.nome_no_zip}: alterado durante o arquivamento")
                continue
            item.caminho.unlink()
            removidos.append(item)
        except OSError as erro:
            resultado.mantidos.append(f"{item.nome_no_zip}: {erro}")
    _remover_pastas_vazias(pasta)

    resultado.arquivos = len(removidos)
    resultado.bytes_originais = sum(i.tamanho for i in inventario)
    resultado.bytes_zip = destino.stat().st_size
    sha_zip = calcular_sha256(destino)
    _registrar(resultado, inventario, {i.nome_no_zip for i in removidos}, sha_zip, pasta)
    return resultado


def _registrar(resultado: ResultadoArquivamento, inventario: list[ArquivoInventariado],
               removidos: set[str], sha_zip: str, pasta: Path) -> None:
    mantidos = len(inventario) - len(removidos)
    situacao = historico.COM_ERROS if mantidos else historico.CONCLUIDA
    zip_texto = str(resultado.zip)
    with persistencia.conectar() as conexao:
        conexao.executemany(
            "INSERT INTO arquivos (execucao_id, ordem, raiz, nome_original, caminho_original, "
            "nome_final, caminho_final, layout, status, acao, avisos, erro, hash_sha256, "
            "tamanho) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(resultado.execucao_id, ordem, str(pasta.parent), i.caminho.name, str(i.caminho),
              i.nome_no_zip, zip_texto, LAYOUT_ARQUIVO,
              historico.ARQUIVADO if i.nome_no_zip in removidos else Status.IGNORADO.name,
              historico.ACAO_ARQUIVAR, f"zip {resultado.zip.name}",
              "" if i.nome_no_zip in removidos else "mantido na pasta (mudou ou em uso)",
              i.sha256, i.tamanho) for ordem, i in enumerate(inventario)])
        conexao.execute(
            "INSERT INTO arquivamentos (execucao_id, zip, sha256, pasta, arquivos, "
            "bytes_originais, bytes_zip, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (resultado.execucao_id, zip_texto, sha_zip, str(pasta), len(inventario),
             resultado.bytes_originais, resultado.bytes_zip, agora()))
        conexao.execute(
            "UPDATE execucoes SET concluida_em = ?, situacao = ?, total = ?, processados = ?, "
            "erros = ? WHERE id = ?",
            (agora(), situacao, len(inventario), len(removidos), mantidos,
             resultado.execucao_id))
    eventos.registrar(
        eventos.WARNING if mantidos else eventos.INFO, eventos.ARQUIVAMENTO,
        f"{pasta.name} arquivado em {resultado.zip.name}: {len(removidos)} arquivo(s), "
        f"{resultado.bytes_originais:,} → {resultado.bytes_zip:,} bytes, SHA-256 {sha_zip}"
        + (f"; {mantidos} mantido(s) na pasta" if mantidos else ""),
        execucao_id=resultado.execucao_id, arquivo=zip_texto, acao="arquivar",
        resultado=historico.ROTULOS_SITUACAO[situacao])


def arquivar_antigos(raiz: Path, manter_meses: int = MESES_MANTIDOS,
                     hoje: date | None = None) -> list[ResultadoArquivamento]:
    """Arquiva cada mês candidato; um mês que falha não impede os outros (vira evento)."""
    resultados = []
    for pasta in meses_arquivaveis(raiz, manter_meses, hoje):
        try:
            resultados.append(arquivar_mes(pasta))
        except (OSError, ValueError) as erro:
            eventos.registrar(eventos.ERROR, eventos.ERRO, f"arquivar {pasta.name}: {erro}",
                              arquivo=str(pasta), acao="arquivar", resultado="falhou")
    return resultados


# =========================================================================== desfazer
@dataclass(frozen=True)
class _Registro:
    zip: Path
    sha256: str
    desfeito_em: str | None


def _obter(execucao_id: str) -> _Registro | None:
    with persistencia.conectar() as conexao:
        linha = conexao.execute("SELECT zip, sha256, desfeito_em FROM arquivamentos "
                                "WHERE execucao_id = ?", (execucao_id,)).fetchone()
    return _Registro(Path(linha["zip"]), linha["sha256"], linha["desfeito_em"]) if linha else None


def bloqueios_para_desfazer(execucao_id: str) -> tuple[list[str], list]:
    """(motivos, registros ARQUIVADO pendentes). Somente leitura."""
    registro = _obter(execucao_id)
    if registro is None:
        return ["arquivamento não encontrado no histórico"], []
    if registro.desfeito_em:
        return ["este arquivamento já foi desfeito"], []
    registros = [r for r in historico.arquivos_da_execucao(execucao_id)
                 if r.status == historico.ARQUIVADO and not r.desfeito_em]
    if not registros:
        return ["nenhum arquivo foi arquivado nesta execução"], []
    if not registro.zip.is_file():
        return [f"o zip não existe mais: {registro.zip}"], registros
    if calcular_sha256(registro.zip) != registro.sha256:
        return [f"o zip foi alterado depois do arquivamento (SHA-256 diferente): "
                f"{registro.zip}"], registros
    motivos = [f"já existe um arquivo diferente em {r.caminho_original}"
               for r in registros if Path(r.caminho_original).exists()
               and calcular_sha256(Path(r.caminho_original)) != r.hash_sha256]
    return motivos, registros


def _modificados(pacote: zipfile.ZipFile) -> dict[str, int]:
    try:
        manifesto = json.loads(pacote.read(NOME_MANIFESTO))
        return {a["nome"]: int(a["modificado_ns"]) for a in manifesto["arquivos"]}
    except (KeyError, ValueError, TypeError):
        return {}


def _extrair(pacote: zipfile.ZipFile, registro, modificados: dict[str, int]) -> str:
    """Devolve "" se o arquivo voltou (ou já estava lá, idêntico), senão o erro."""
    destino = Path(registro.caminho_original)
    nome = PurePosixPath(registro.nome_final).as_posix()
    if destino.exists():
        return "" if calcular_sha256(destino) == registro.hash_sha256 else "destino ocupado"
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with pacote.open(nome) as entrada, open(destino, "xb") as saida:  # nunca sobrescreve
            while bloco := entrada.read(_BLOCO):
                saida.write(bloco)
    except (OSError, KeyError) as erro:
        return str(erro)
    if calcular_sha256(destino) != registro.hash_sha256:
        destino.unlink(missing_ok=True)
        return "conteúdo extraído difere do original (SHA-256)"
    if nome in modificados:
        os.utime(destino, ns=(modificados[nome], modificados[nome]))
    return ""


def desfazer(execucao_id: str):
    """Extrai de volta. Devolve desfazer.ResultadoDesfazer; ValueError se não for seguro."""
    from spta.desfazer import ResultadoDesfazer

    motivos, registros = bloqueios_para_desfazer(execucao_id)
    if motivos:
        raise ValueError("; ".join(motivos))
    execucao = historico.obter_execucao(execucao_id)
    registro_zip = _obter(execucao_id)
    novo_id = historico.novo_id()
    historico.iniciar_execucao(novo_id, "", "Arquivamento", [Path(r) for r in execucao.raizes],
                               tipo=historico.DESFAZER, execucao_origem=execucao_id,
                               processo=historico.PROCESSO_ARQUIVO)
    resultados: list[historico.ArquivoDesfeito] = []
    try:
        with zipfile.ZipFile(registro_zip.zip) as pacote:
            modificados = _modificados(pacote)
            for registro in registros:
                erro = _extrair(pacote, registro, modificados)
                resultados.append(historico.ArquivoDesfeito(registro, not erro, erro))
    finally:
        situacao = historico.concluir_desfazer(novo_id, execucao_id, resultados)
    erros = [f"{Path(r.registro.caminho_original).name}: {r.erro}" for r in resultados
             if not r.sucesso]
    if not erros:
        registro_zip.zip.unlink()
        with persistencia.conectar() as conexao:
            conexao.execute("UPDATE arquivamentos SET desfeito_em = ? WHERE execucao_id = ?",
                            (agora(), execucao_id))
    eventos.registrar(
        eventos.ERROR if erros else eventos.INFO, eventos.PROCESSAMENTO_DESFEITO,
        f"arquivamento {execucao_id} desfeito: {len(resultados) - len(erros)} arquivo(s) "
        f"extraído(s) de {registro_zip.zip.name}"
        + (f", {len(erros)} erro(s); o zip foi mantido" if erros else "; zip removido"),
        execucao_id=novo_id, acao="desfazer arquivamento",
        resultado=historico.ROTULOS_SITUACAO[situacao])
    return ResultadoDesfazer(novo_id, situacao, len(resultados) - len(erros), erros)
