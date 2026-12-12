"""=================================================================================================
 *  SPTA | desfazer — devolve os arquivos de um processamento ao caminho original, com segurança
 *  planejar(id)  → confere TUDO antes (somente leitura) e devolve as operações ou os motivos
 *                  do bloqueio. Desfaz a execução inteira ou nada.
 *  Verificações  → o arquivo de destino ainda existe; o conteúdo é o mesmo gravado no histórico
 *                  (SHA-256: não houve alteração posterior); o caminho original está livre (ou,
 *                  no caso de cópias, ainda contém o MESMO original); não foi desfeito antes.
 *  Operações     → mover de volta : arquivo movido (uma conta) volta ao caminho original
 *                  restaurar      : cópias por conta (original apagado): uma cópia, idêntica ao
 *                                   original pelo SHA-256, recria o original; depois as cópias
 *                                   são removidas
 *                  remover cópias : o original ainda existe e é idêntico; só as cópias saem
 *  Segurança     → nunca sobrescreve (rename que falha se o destino existir / criação exclusiva);
 *                  confere o hash depois de restaurar; só remove cópias depois disso.
 *  Arquivamento  → execuções do processo ARQUIVO são desfeitas por spta.arquivamento (extrai
 *                  do zip conferido); a confirmação e o histórico são os mesmos
 *  executar()    → confere de novo, aplica, registra no histórico (nova execução DESFAZER) e
 *                  marca os registros originais como desfeitos (sem apagá-los).
 *  ============================================================================================ """
from __future__ import annotations

import errno
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from spta import eventos, historico
from spta.arquivos import calcular_sha256

MOVER_DE_VOLTA, RESTAURAR, REMOVER_COPIAS = "mover de volta", "restaurar", "remover cópias"
EXTRAIR_DO_ZIP = "extrair do zip"  # arquivamento: o arquivo volta de MM.AAAA.zip


@dataclass(frozen=True)
class Operacao:
    tipo: str
    caminho_original: Path
    registros: tuple[historico.RegistroArquivo, ...]   # um (movido) ou um por cópia

    @property
    def caminhos_atuais(self) -> tuple[Path, ...]:
        return tuple(Path(r.caminho_final) for r in self.registros)


@dataclass
class PlanoDesfazer:
    execucao: historico.Execucao | None
    operacoes: list[Operacao] = field(default_factory=list)
    bloqueios: list[str] = field(default_factory=list)

    @property
    def permitido(self) -> bool:
        return self.execucao is not None and not self.bloqueios and bool(self.operacoes)

    def linhas_confirmacao(self) -> list[tuple[str, str, str, str]]:
        """(arquivo atual, caminho atual, arquivo original, caminho original) por arquivo."""
        return [(Path(r.caminho_final).name, str(Path(r.caminho_final).parent),
                 op.caminho_original.name, str(op.caminho_original.parent))
                for op in self.operacoes for r in op.registros]


def _hash(caminho: Path) -> str | None:
    try:
        return calcular_sha256(caminho)
    except OSError:
        return None


def _conferir_grupo(original: Path, registros: list[historico.RegistroArquivo],
                    bloqueios: list[str]) -> Operacao | None:
    esperado = {r.hash_sha256 for r in registros}
    if "" in esperado or len(esperado) != 1:
        bloqueios.append(f"{original.name}: o histórico não tem o SHA-256 do arquivo; não dá "
                         f"para garantir que ele não foi alterado")
        return None
    hash_esperado = esperado.pop()
    for registro in registros:
        atual = Path(registro.caminho_final)
        if not atual.is_file():
            bloqueios.append(f"{atual.name}: o arquivo não existe mais em {atual.parent}")
        elif _hash(atual) != hash_esperado:
            bloqueios.append(f"{atual.name}: o arquivo foi alterado depois do processamento "
                             f"({atual.parent})")
    if original.exists():
        copias = registros[0].acao == historico.ACAO_COPIAR
        if copias and original.is_file() and _hash(original) == hash_esperado:
            return Operacao(REMOVER_COPIAS, original, tuple(registros))
        bloqueios.append(f"já existe um arquivo no caminho original: {original}")
        return None
    if registros[0].acao == historico.ACAO_COPIAR:
        return Operacao(RESTAURAR, original, tuple(registros))
    if len(registros) != 1:
        bloqueios.append(f"{original.name}: registros inconsistentes no histórico")
        return None
    return Operacao(MOVER_DE_VOLTA, original, tuple(registros))


def planejar(execucao_id: str) -> PlanoDesfazer:
    """Somente leitura: diz o que seria feito ou por que não é seguro desfazer."""
    execucao = historico.obter_execucao(execucao_id)
    plano = PlanoDesfazer(execucao)
    if execucao is None:
        plano.bloqueios.append("execução não encontrada no histórico")
        return plano
    if execucao.tipo != historico.PROCESSAMENTO:
        plano.bloqueios.append("esta execução já é um \"desfazer\"; não pode ser desfeita")
        return plano
    if execucao.situacao == historico.EM_ANDAMENTO:
        plano.bloqueios.append("a execução não terminou (está em andamento ou foi interrompida)")
        return plano
    if execucao.processo == historico.PROCESSO_ARQUIVO:  # extrair do zip (spta.arquivamento)
        from spta import arquivamento

        motivos, registros = arquivamento.bloqueios_para_desfazer(execucao_id)
        plano.bloqueios.extend(motivos)
        plano.operacoes = [Operacao(EXTRAIR_DO_ZIP, Path(r.caminho_original), (r,))
                           for r in registros]
        return plano
    registros = [r for r in historico.arquivos_da_execucao(execucao_id)
                 if r.status in historico.STATUS_CONCLUIDOS]
    if not registros:
        plano.bloqueios.append("nenhum arquivo foi movido ou copiado nesta execução")
        return plano
    pendentes = [r for r in registros if not r.desfeito_em]
    if not pendentes:
        plano.bloqueios.append("esta execução já foi desfeita")
        return plano
    if len(pendentes) != len(registros):
        plano.bloqueios.append("parte desta execução já foi desfeita; desfaça manualmente o "
                               "restante")
        return plano
    grupos: dict[str, list[historico.RegistroArquivo]] = {}
    for registro in pendentes:
        grupos.setdefault(registro.caminho_original, []).append(registro)
    destinos_originais = [Path(c) for c in grupos]
    if len(set(destinos_originais)) != len(destinos_originais):
        plano.bloqueios.append("dois arquivos voltariam para o mesmo caminho")
    for caminho, grupo in grupos.items():
        if (operacao := _conferir_grupo(Path(caminho), grupo, plano.bloqueios)) is not None:
            plano.operacoes.append(operacao)
    return plano


# =========================================================================== execução
def _copiar_exclusivo(origem: Path, destino: Path, hash_esperado: str) -> None:
    """Cria ``destino`` SEM sobrescrever (falha se existir) e confere o conteúdo."""
    with open(origem, "rb") as leitura, open(destino, "xb") as escrita:
        shutil.copyfileobj(leitura, escrita, 1024 * 1024)
    try:
        shutil.copystat(origem, destino)
        if calcular_sha256(destino) != hash_esperado:
            raise OSError(f"conteúdo restaurado difere do original: {destino}")
    except BaseException:
        destino.unlink(missing_ok=True)
        raise


def _mover_sem_sobrescrever(origem: Path, destino: Path, hash_esperado: str) -> None:
    """os.rename é atômico e, no Windows, falha se o destino existir. Entre volumes
    diferentes: cópia exclusiva conferida e só então remove a origem."""
    if destino.exists():
        raise FileExistsError(errno.EEXIST, "já existe um arquivo no caminho original",
                              str(destino))
    try:
        os.rename(origem, destino)
    except OSError as erro:
        if erro.errno != errno.EXDEV and getattr(erro, "winerror", None) != 17:
            raise
        _copiar_exclusivo(origem, destino, hash_esperado)
        origem.unlink()
    if calcular_sha256(destino) != hash_esperado:
        raise OSError(f"conteúdo restaurado difere do original: {destino}")


def _remover_pastas_vazias(caminhos: list[Path], raizes: set[Path]) -> None:
    """Remove as pastas DD.MM / MM.AAAA que ficaram vazias (rmdir nunca apaga conteúdo)."""
    for pasta in sorted({p.parent for p in caminhos}, key=lambda p: len(p.parts), reverse=True):
        atual = pasta
        while atual not in raizes and atual.parent != atual:
            try:
                atual.rmdir()
            except OSError:
                break
            atual = atual.parent


def _aplicar(operacao: Operacao) -> list[historico.ArquivoDesfeito]:
    hash_esperado = operacao.registros[0].hash_sha256
    original = operacao.caminho_original
    try:
        if operacao.tipo == MOVER_DE_VOLTA:
            original.parent.mkdir(parents=True, exist_ok=True)
            _mover_sem_sobrescrever(Path(operacao.registros[0].caminho_final), original,
                                    hash_esperado)
        elif operacao.tipo == RESTAURAR:
            original.parent.mkdir(parents=True, exist_ok=True)
            _copiar_exclusivo(operacao.caminhos_atuais[0], original, hash_esperado)
        elif _hash(original) != hash_esperado:  # REMOVER_COPIAS: o original tem de seguir igual
            raise OSError("o arquivo original mudou; as cópias foram mantidas")
    except OSError as erro:
        return [historico.ArquivoDesfeito(r, False, str(erro)) for r in operacao.registros]

    if operacao.tipo == MOVER_DE_VOLTA:
        return [historico.ArquivoDesfeito(operacao.registros[0], True)]
    resultados = []
    for registro in operacao.registros:  # original garantido e conferido: remove as cópias
        try:
            Path(registro.caminho_final).unlink()
            resultados.append(historico.ArquivoDesfeito(registro, True))
        except OSError as erro:
            resultados.append(historico.ArquivoDesfeito(
                registro, False, f"original restaurado, mas a cópia não foi removida: {erro}"))
    return resultados


@dataclass
class ResultadoDesfazer:
    execucao_id: str
    situacao: str
    desfeitos: int
    erros: list[str]


def executar(execucao_id: str) -> ResultadoDesfazer:
    """Confere de novo (o disco pode ter mudado desde a confirmação) e desfaz.
    Lança ValueError com os motivos se não for mais seguro."""
    plano = planejar(execucao_id)
    if not plano.permitido:
        raise ValueError("; ".join(plano.bloqueios) or "nada a desfazer")
    execucao = plano.execucao
    if execucao.processo == historico.PROCESSO_ARQUIVO:
        from spta import arquivamento

        return arquivamento.desfazer(execucao_id)
    novo_id = historico.novo_id()
    historico.iniciar_execucao(novo_id, execucao.banco, execucao.banco_nome,
                               [Path(r) for r in execucao.raizes], tipo=historico.DESFAZER,
                               execucao_origem=execucao.id, processo=execucao.processo)
    eventos.registrar(eventos.INFO, eventos.PROCESSAMENTO_DESFEITO,
                      f"desfazendo {execucao.id}: {len(plano.linhas_confirmacao())} arquivo(s)",
                      execucao_id=novo_id, acao="desfazer", resultado="iniciado")
    resultados: list[historico.ArquivoDesfeito] = []
    try:
        for operacao in plano.operacoes:
            resultados.extend(_aplicar(operacao))
    finally:  # o histórico reflete o que realmente aconteceu, mesmo se algo inesperado ocorrer
        situacao = historico.concluir_desfazer(novo_id, execucao.id, resultados)
        eventos.registrar_varios([
            {"nivel": eventos.INFO if r.sucesso else eventos.ERROR,
             "evento": eventos.PROCESSAMENTO_DESFEITO if r.sucesso else eventos.ERRO,
             "execucao_id": novo_id, "arquivo": r.registro.caminho_final, "acao": "desfazer",
             "resultado": "DESFEITO" if r.sucesso else "ERRO",
             "mensagem": r.erro or f"→ {r.registro.caminho_original}"} for r in resultados])
    _remover_pastas_vazias([Path(r.registro.caminho_final) for r in resultados if r.sucesso],
                           {Path(raiz) for raiz in execucao.raizes})
    erros = [f"{Path(r.registro.caminho_final).name}: {r.erro}" for r in resultados
             if not r.sucesso]
    eventos.registrar(eventos.ERROR if erros else eventos.INFO,
                      eventos.PROCESSAMENTO_DESFEITO,
                      f"{execucao.id} desfeito: {len(resultados) - len(erros)} arquivo(s) "
                      f"devolvido(s), {len(erros)} erro(s)", execucao_id=novo_id,
                      acao="desfazer", resultado=historico.ROTULOS_SITUACAO[situacao])
    return ResultadoDesfazer(novo_id, situacao, len(resultados) - len(erros), erros)
