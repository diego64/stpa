"""=================================================================================================
 *  SPTA | servico — orquestra análise e processamento com rastreabilidade
 *  analisar   → planejar_caminhos (regras existentes, intactas) + SHA-256 de cada .RET +
 *               detecção de duplicidade (histórico e dentro da própria análise) + eventos.
 *               SOMENTE LEITURA: nada é copiado, movido, renomeado ou apagado.
 *  processar  → registra a execução no histórico ANTES de mexer no disco, aplica o plano
 *               com o executor existente e grava o que REALMENTE aconteceu (status final).
 *               Se o histórico não puder ser aberto, nada é processado.
 *               Opcional: progresso por arquivo de origem e cancelamento seguro (entre
 *               arquivos; o que não começou fica PRONTO, com ação "nenhuma" no histórico).
 *  Duplicidade → só pelo CONTEÚDO (SHA-256), nunca pelo nome. Não bloqueia: vira aviso no
 *               item e as regras atuais decidem o resto.
 *  Validação  → spta.validacao classifica cada item em PRONTO / AVISO / BLOQUEADO na prévia e
 *               confere de novo logo antes de executar (origem mudou, destino ocupado...).
 *  ============================================================================================ """
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from spta import eventos, historico, nomenclatura, validacao
from spta.arquivos import calcular_sha256, eh_arquivo_de_entrada
from spta.bancos import BANCO_PADRAO, Banco
from spta.dominio import ItemPlano, Status
from spta.executor import executar
from spta.planejador import PlanoDaPasta, planejar_caminhos

AVISO_JA_PROCESSADO = "Arquivo já processado anteriormente"
AVISO_CONTEUDO_IDENTICO = "Conteúdo idêntico a outro arquivo desta análise"
FORMATO_DATA_HORA = "%d/%m/%Y %H:%M"


def _itens(planos: Iterable[PlanoDaPasta]) -> Iterable[tuple[Path, ItemPlano]]:
    for plano in planos:
        for item in plano.itens:
            yield plano.raiz, item


def _hash_ou_none(caminho: Path) -> str | None:
    try:
        return calcular_sha256(caminho)
    except OSError:
        return None


def calcular_hashes(planos: Iterable[PlanoDaPasta]) -> dict[Path, str]:
    """SHA-256 de cada arquivo .RET de origem, uma vez por arquivo. Reaproveita o hash que o
    planejador já calculou na leitura (item.hash_sha256); só lê de novo o que ele não leu."""
    hashes: dict[Path, str] = {}
    for _raiz, item in _itens(planos):
        if (item.origem not in hashes and eh_arquivo_de_entrada(item.origem)
                and (valor := item.hash_sha256 or _hash_ou_none(item.origem)) is not None):
            hashes[item.origem] = valor
    return hashes


def descrever_anterior(anterior: historico.RegistroArquivo) -> str:
    quando = anterior.processado_em.strftime(FORMATO_DATA_HORA) if anterior.processado_em else "?"
    destino = anterior.caminho_final or "—"
    return (f"{quando} · {anterior.banco_nome or '?'} · {anterior.nome_original} → {destino} "
            f"[{anterior.rotulo_status}]")


def anotar_duplicidades(planos: list[PlanoDaPasta], hashes: dict[Path, str],
                        anteriores: dict[str, historico.RegistroArquivo]) -> int:
    """Guarda o hash em cada item e avisa (como PRIMEIRO aviso da lista) nos itens PRONTO cujo
    conteúdo já foi processado (ou que repetem outro arquivo desta mesma análise).
    Devolve quantos."""
    primeira_origem: dict[str, Path] = {}
    duplicados = 0
    for _raiz, item in _itens(planos):
        valor = hashes.get(item.origem)
        item.hash_sha256 = valor
        if valor is None:
            continue
        primeira_origem.setdefault(valor, item.origem)
        if item.status is not Status.PRONTO:
            continue
        if (anterior := anteriores.get(valor)) is not None:
            item.duplicidade = descrever_anterior(anterior)
            item.avisos.insert(0, f"{AVISO_JA_PROCESSADO}: {item.duplicidade}")
        elif primeira_origem[valor] != item.origem:
            item.duplicidade = f"igual a {primeira_origem[valor].name} (nesta análise)"
            igual = primeira_origem[valor].name
            item.avisos.insert(0, f"{AVISO_CONTEUDO_IDENTICO}: {igual}")
        else:
            continue
        duplicados += 1
    return duplicados


def analisar(caminhos: Iterable[Path], incluir_subpastas: bool = False,
             banco: Banco = BANCO_PADRAO,
             regra: nomenclatura.RegraNomenclatura | None = None) -> list[PlanoDaPasta]:
    """Prévia: plano + hashes + duplicidades + validação. Não altera nenhum arquivo.
    ``regra`` None = regra de nomenclatura ativa (a padrão, se nenhuma outra foi ativada)."""
    caminhos = list(caminhos)
    if regra is None:
        try:
            regra = nomenclatura.regra_ativa()
        except Exception as erro:  # noqa: BLE001 - sem saber a regra, não gera nomes
            raise RuntimeError(f"não foi possível ler a regra de nomenclatura ativa "
                               f"(banco local): {erro}") from erro
    eventos.registrar(eventos.INFO, eventos.ANALISE_INICIO,
                      f"{len(caminhos)} caminho(s); banco {banco.sigla}; "
                      f"subpastas={'sim' if incluir_subpastas else 'não'}; "
                      f"nomenclatura {regra.nome}",
                      arquivo="; ".join(map(str, caminhos)), acao="analisar")
    planos = planejar_caminhos(caminhos, incluir_subpastas, banco, regra)
    hashes = calcular_hashes(planos)
    try:
        anteriores = historico.processamentos_anteriores(hashes.values())
    except Exception as erro:  # noqa: BLE001 - sem histórico a análise continua, com aviso
        anteriores = {}
        eventos.registrar(eventos.WARNING, eventos.AVISO,
                          f"histórico indisponível; duplicidade não verificada: {erro}")
    duplicados = anotar_duplicidades(planos, hashes, anteriores)
    validacao.validar(planos)

    itens = [item for _raiz, item in _itens(planos)]
    contagem = Counter(item.status for item in itens)
    niveis = Counter(item.validacao for item in itens)
    eventos.registrar_varios([
        {"nivel": eventos.WARNING, "evento": eventos.ARQUIVO_DUPLICADO,
         "arquivo": str(item.origem), "acao": "analisar", "resultado": "aviso",
         "mensagem": item.avisos[0]}  # o aviso de duplicidade é sempre o primeiro
        for item in itens if item.duplicidade] + [
        {"nivel": eventos.WARNING, "evento": eventos.ARQUIVO_BLOQUEADO,
         "arquivo": str(item.origem), "acao": "analisar", "resultado": validacao.BLOQUEADO,
         "mensagem": item.detalhe}
        for item in itens if item.bloqueado])
    eventos.registrar(eventos.INFO, eventos.ANALISE_FIM,
                      f"{len(itens)} item(ns): {niveis[validacao.PRONTO]} pronto(s), "
                      f"{niveis[validacao.AVISO]} com aviso, {contagem[Status.BLOQUEADO]} "
                      f"bloqueado(s), {contagem[Status.IGNORADO]} ignorado(s), "
                      f"{contagem[Status.ERRO]} erro(s), {duplicados} duplicado(s)",
                      acao="analisar", resultado="concluída")
    return planos


# =========================================================================== processar
@dataclass
class ResultadoProcessamento:
    execucao_id: str
    logs: list[Path]
    situacao: str
    falhas_de_registro: list[str] = field(default_factory=list)
    cancelado: bool = False       # o usuário cancelou: parte dos itens não foi executada
    nao_executados: int = 0       # itens que continuaram PRONTO por causa do cancelamento


def _acoes_planejadas(itens: list[ItemPlano]) -> dict[int, str]:
    """Uma conta → mover; várias contas no mesmo arquivo → copiar (regra do executor)."""
    por_origem = Counter(item.origem for item in itens if item.pronto)
    return {id(item): (historico.ACAO_NENHUMA if not item.pronto else
                       historico.ACAO_COPIAR if por_origem[item.origem] > 1 else
                       historico.ACAO_MOVER) for item in itens}


def _conferir_antes(itens: list[ItemPlano]) -> dict[Path, int]:
    """Logo antes de mexer no disco: recalcula o hash de cada origem pronta, BLOQUEIA o que
    mudou desde a prévia (validacao.revalidar_antes_de_executar) e guarda o tamanho (o
    original pode não existir depois)."""
    tamanhos: dict[Path, int] = {}
    hashes: dict[Path, str | None] = {}
    for item in itens:
        if item.pronto and item.origem not in hashes:
            hashes[item.origem] = _hash_ou_none(item.origem)
            with suppress(OSError):
                tamanhos[item.origem] = item.origem.stat().st_size
    validacao.revalidar_antes_de_executar(itens, hashes)
    for item in itens:
        if hashes.get(item.origem) is not None:
            item.hash_sha256 = hashes[item.origem]
    return tamanhos


def _eventos_dos_itens(execucao_id: str, itens: list[ItemPlano]) -> list[dict]:
    from spta.interface.apresentacao import alertas  # regra pura (sem Tk)

    mapa = {Status.MOVIDO: (eventos.INFO, eventos.ARQUIVO_PROCESSADO, "mover"),
            Status.COPIADO: (eventos.INFO, eventos.ARQUIVO_COPIADO, "copiar"),
            Status.IGNORADO: (eventos.INFO, eventos.ARQUIVO_IGNORADO, "ignorar"),
            Status.ERRO: (eventos.ERROR, eventos.ERRO, "processar"),
            Status.BLOQUEADO: (eventos.WARNING, eventos.ARQUIVO_BLOQUEADO, "bloquear"),
            Status.PRONTO: (eventos.WARNING, eventos.AVISO, "não executado")}
    registros = []
    for item in itens:
        nivel, evento, acao = mapa[item.status]
        destino = f" → {item.destino}" if item.destino and item.concluido else ""
        registros.append({"nivel": nivel, "evento": evento, "execucao_id": execucao_id,
                          "arquivo": str(item.origem), "acao": acao,
                          "resultado": item.status.value,
                          "mensagem": (item.detalhe or "") + destino})
        if item.concluido and item.duplicidade:
            registros.append({"nivel": eventos.WARNING, "evento": eventos.ARQUIVO_DUPLICADO,
                              "execucao_id": execucao_id, "arquivo": str(item.origem),
                              "acao": acao, "resultado": "processado mesmo assim",
                              "mensagem": item.duplicidade})
        elif item.concluido and alertas(item):
            registros.append({"nivel": eventos.WARNING, "evento": eventos.AVISO,
                              "execucao_id": execucao_id, "arquivo": str(item.origem),
                              "acao": acao, "resultado": item.status.value,
                              "mensagem": " | ".join(alertas(item))})
    return registros


def processar(planos: list[PlanoDaPasta], banco: Banco = BANCO_PADRAO,
              ao_progredir: Callable[[int, int, str], None] | None = None,
              cancelado: Callable[[], bool] | None = None) -> ResultadoProcessamento:
    """Aplica os planos. Lança exceção SEM tocar em arquivos se o histórico não abrir.

    Opcionais: ``ao_progredir(feitos, total, nome)`` (arquivos de origem, em todas as pastas;
    chamado na thread de trabalho) e ``cancelado()``: consultado antes de cada arquivo; o que
    não foi iniciado fica como está (PRONTO, ação "nenhuma" no histórico)."""
    from spta.interface.apresentacao import alertas

    def foi_pedido_cancelar() -> bool:
        return cancelado is not None and cancelado()

    total_origens = len({item.origem for _raiz, item in _itens(planos) if item.pronto})
    feitos_antes = 0

    def progredir(feitos: int, _total: int, nome: str) -> None:
        if ao_progredir is not None:
            ao_progredir(min(feitos_antes + feitos, total_origens), total_origens, nome)

    execucao_id = historico.novo_id()
    regras = ", ".join(dict.fromkeys(plano.regra.nome for plano in planos))
    historico.iniciar_execucao(execucao_id, banco.codigo, banco.nome,
                               [plano.raiz for plano in planos], regra_nomenclatura=regras)
    eventos.registrar(eventos.INFO, eventos.PROCESSAMENTO_INICIO,
                      f"{sum(1 for _r, i in _itens(planos) if i.pronto)} item(ns) pronto(s); "
                      f"banco {banco.sigla}", execucao_id=execucao_id, acao="processar")

    registros: list[historico.ItemExecutado] = []
    logs: list[Path] = []
    pendentes = list(planos)
    try:
        while pendentes and not foi_pedido_cancelar():
            plano = pendentes[0]
            origens_do_plano = len({item.origem for item in plano.itens if item.pronto})
            tamanhos = _conferir_antes(plano.itens)
            acoes = _acoes_planejadas(plano.itens)
            try:
                logs.append(executar(plano.raiz, plano.itens, progredir, cancelado))
            finally:  # registra o estado REAL dos itens, mesmo se o log CSV falhar
                # (PRONTO aqui só acontece por cancelamento: o item não foi executado)
                registros.extend(historico.ItemExecutado(
                    plano.raiz, item, historico.ACAO_NENHUMA if item.status is Status.PRONTO
                    else acoes[id(item)], tamanhos.get(item.origem)) for item in plano.itens)
                pendentes.pop(0)
                feitos_antes += origens_do_plano
        for plano in pendentes:  # cancelado antes de começar estas pastas
            registros.extend(historico.ItemExecutado(plano.raiz, item, historico.ACAO_NENHUMA)
                             for item in plano.itens)
    except BaseException as erro:
        for plano in pendentes:  # planos não iniciados: ficam como estavam (não executados)
            registros.extend(historico.ItemExecutado(plano.raiz, item, historico.ACAO_NENHUMA)
                             for item in plano.itens)
        try:
            historico.concluir_execucao(execucao_id, registros, logs, 0)
            historico.marcar_falha(execucao_id)
        finally:
            eventos.registrar(eventos.ERROR, eventos.PROCESSAMENTO_FIM,
                              f"interrompido: {erro}", execucao_id=execucao_id,
                              acao="processar",
                              resultado=historico.ROTULOS_SITUACAO[historico.FALHOU])
        raise

    itens = [r.item for r in registros]
    nao_executados = sum(1 for item in itens if item.pronto)
    foi_cancelado = foi_pedido_cancelar() and nao_executados > 0
    falhas: list[str] = []
    com_aviso = sum(1 for item in itens if item.concluido and alertas(item))
    try:
        situacao = historico.concluir_execucao(execucao_id, registros, logs, com_aviso)
    except Exception as erro:  # noqa: BLE001 - os arquivos JÁ foram processados
        situacao = historico.EM_ANDAMENTO
        falhas.append(f"histórico não atualizado: {erro}")
    if not eventos.registrar_varios(_eventos_dos_itens(execucao_id, itens)):
        falhas.append("eventos dos arquivos não registrados")
    contagem = Counter(item.status for item in itens)
    eventos.registrar(eventos.ERROR if contagem[Status.ERRO] else eventos.INFO,
                      eventos.PROCESSAMENTO_FIM,
                      f"{contagem[Status.MOVIDO]} movido(s), {contagem[Status.COPIADO]} "
                      f"copiado(s), {contagem[Status.IGNORADO]} ignorado(s), "
                      f"{contagem[Status.ERRO]} erro(s)"
                      + (f"; cancelado pelo usuário ({nao_executados} não executado(s))"
                         if foi_cancelado else ""), execucao_id=execucao_id,
                      acao="processar",
                      resultado=historico.ROTULOS_SITUACAO.get(situacao, situacao))
    return ResultadoProcessamento(execucao_id, logs, situacao, falhas, foi_cancelado,
                                  nao_executados if foi_cancelado else 0)
