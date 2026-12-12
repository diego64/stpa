"""=================================================================================================
 *  SPTA | validacao — validador de nomenclatura e destino, ANTES de processar
 *  Classificação → PRONTO   : pode ser processado normalmente
 *                  AVISO    : pode ser processado, mas algo merece atenção (alertas existentes,
 *                             duplicidade, várias contas, data futura, caminho longo...)
 *                  BLOQUEADO: não será processado até resolver (status vira BLOQUEADO)
 *  Coerência com as regras existentes: os leitores (CNAB200, CNAB240, TEXTO) só reconhecem um
 *  arquivo que tenha agência, conta e data; sem isso o item já é IGNORADO/ERRO. O validador não
 *  repete essas regras: confere o que o plano vai gravar e o que mudou no disco.
 *  Mesmo arquivo   → se uma conta de um arquivo com várias contas for bloqueada, todas as contas
 *                    dele são bloqueadas (o original nunca é dividido parcialmente).
 *  Antes de executar → revalidar(): origem sumiu/mudou desde a prévia ou destino passou a
 *                    existir → BLOQUEADO (nunca sobrescreve, nunca processa o que não foi visto).
 *  ============================================================================================ """
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from spta.arquivos import EXTENSAO_SAIDA, eh_arquivo_de_entrada
from spta.dominio import ItemPlano, Status
from spta.planejador import PlanoDaPasta

PRONTO, AVISO, BLOQUEADO = "PRONTO", "AVISO", "BLOQUEADO"
NIVEIS = (PRONTO, AVISO, BLOQUEADO)

LIMITE_CAMINHO_WINDOWS = 259  # MAX_PATH - 1; acima disso alguns programas não abrem o arquivo
CARACTERES_INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
NOMES_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)),
                    *(f"LPT{n}" for n in range(1, 10))}

MOTIVO_IRMAO_BLOQUEADO = ("outra conta do mesmo arquivo está bloqueada (o original não é "
                          "dividido parcialmente)")
MOTIVO_ORIGEM_SUMIU = "o arquivo de origem não existe mais; analise novamente"
MOTIVO_ORIGEM_MUDOU = "o arquivo foi alterado depois da prévia; analise novamente"
MOTIVO_DESTINO_EXISTE = "já existe um arquivo no destino (nunca sobrescreve); analise novamente"


def problemas_do_nome(nome: str) -> list[str]:
    """Motivos que impedem ``nome`` de ser um nome de arquivo válido no Windows."""
    problemas = []
    if not nome or nome in (".", ".."):
        problemas.append("nome final vazio")
        return problemas
    if CARACTERES_INVALIDOS.search(nome):
        problemas.append(f"nome final com caractere inválido: {nome}")
    if nome != nome.rstrip(". "):
        problemas.append(f"nome final termina com ponto ou espaço: {nome}")
    if nome.split(".")[0].upper() in NOMES_RESERVADOS:
        problemas.append(f"nome final reservado pelo Windows: {nome}")
    if not nome.lower().endswith(EXTENSAO_SAIDA):
        problemas.append(f"nome final sem a extensão {EXTENSAO_SAIDA}: {nome}")
    return problemas


def _bloqueios(item: ItemPlano, raiz: Path) -> list[str]:
    motivos: list[str] = []
    destino = item.destino
    if destino is None:
        return ["destino não definido"]
    if not eh_arquivo_de_entrada(item.origem):
        motivos.append("origem não é um arquivo .RET")
    if not item.layout or item.layout == "-":
        motivos.append("layout não reconhecido")
    if item.data_referencia is None:
        motivos.append("data de referência não identificada")
    try:
        pastas = destino.relative_to(raiz).parts[:-1]
    except ValueError:
        motivos.append(f"destino fora da pasta processada: {destino}")
        pastas = ()
    motivos.extend(problemas_do_nome(destino.name))
    motivos.extend(f"pasta de destino inválida: {pasta}" for pasta in pastas
                   if CARACTERES_INVALIDOS.search(pasta) or pasta != pasta.rstrip(". ")
                   or pasta.upper() in NOMES_RESERVADOS)
    if item.conta is not None and not item.conta.numero_sem_dv.isdigit():
        motivos.append(f"conta inválida: {item.conta.numero}")
    if destino.exists():
        motivos.append(MOTIVO_DESTINO_EXISTE)
    return motivos


def _alertas_de_validacao(item: ItemPlano, hoje: date) -> list[str]:
    alertas = []
    if item.data_referencia and item.data_referencia > hoje:
        alertas.append(f"data de referência no futuro ({item.data_referencia:%d/%m/%Y})")
    if item.destino is not None and len(str(item.destino)) > LIMITE_CAMINHO_WINDOWS:
        alertas.append(f"caminho de destino com mais de {LIMITE_CAMINHO_WINDOWS} caracteres")
    return alertas


def _bloquear(item: ItemPlano, motivos: list[str]) -> None:
    item.validacao = BLOQUEADO
    item.motivos_validacao = list(dict.fromkeys([*item.motivos_validacao, *motivos]))
    item.status = Status.BLOQUEADO
    item.detalhe = "; ".join(item.motivos_validacao)


def _bloquear_irmaos(itens: list[ItemPlano]) -> None:
    # ERRO de uma conta (ex.: sem cadastro) também segura as outras contas do mesmo arquivo:
    # o .RET só sai da pasta quando todas as contas dele podem ser organizadas
    origens_bloqueadas = {item.origem for item in itens
                          if item.bloqueado or item.status is Status.ERRO}
    for item in itens:
        if item.origem in origens_bloqueadas and item.status is Status.PRONTO:
            _bloquear(item, [MOTIVO_IRMAO_BLOQUEADO])


def validar_plano(plano: PlanoDaPasta, hoje: date | None = None) -> None:
    """Classifica cada item do plano (na análise/prévia). Não toca em arquivos."""
    from spta.interface.apresentacao import alertas  # regra pura já usada na tela (sem Tk)

    hoje = hoje or date.today()
    for item in plano.itens:
        item.motivos_validacao = []
        if item.status is Status.IGNORADO:
            item.validacao = ""
        elif item.status is Status.ERRO:
            item.validacao = BLOQUEADO
            item.motivos_validacao = [item.detalhe or "erro na leitura"]
        elif item.status is Status.PRONTO:
            if motivos := _bloqueios(item, plano.raiz):
                _bloquear(item, motivos)
                continue
            extras = _alertas_de_validacao(item, hoje)
            item.avisos.extend(a for a in extras if a not in item.avisos)
            item.motivos_validacao = alertas(item)
            item.validacao = AVISO if item.motivos_validacao else PRONTO
    _bloquear_irmaos(plano.itens)


def validar(planos: Iterable[PlanoDaPasta], hoje: date | None = None) -> None:
    for plano in planos:
        validar_plano(plano, hoje)


def revalidar_antes_de_executar(itens: list[ItemPlano],
                                hashes_atuais: dict[Path, str | None]) -> None:
    """Última conferência, logo antes de mexer no disco. ``hashes_atuais`` = SHA-256 lido
    agora de cada origem PRONTA (None se não deu para ler). Bloqueia o que mudou."""
    for item in itens:
        if not item.pronto:
            continue
        motivos = []
        if not item.origem.is_file():
            motivos.append(MOTIVO_ORIGEM_SUMIU)
        else:
            atual = hashes_atuais.get(item.origem)
            if atual is not None and item.hash_sha256 and atual != item.hash_sha256:
                motivos.append(MOTIVO_ORIGEM_MUDOU)
        if item.destino is not None and item.destino.exists():
            motivos.append(MOTIVO_DESTINO_EXISTE)
        if motivos:
            _bloquear(item, motivos)
    _bloquear_irmaos(itens)
