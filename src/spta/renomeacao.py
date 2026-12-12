"""=================================================================================================
 *  SPTA | renomeacao — renomeia arquivos .pdf num padrão único, com rastreabilidade
 *  Padrão     → <EMPRESA> - CONTRATO - <contrato> - MEDICAO - <medição> - NF <nota>.pdf
 *               ex.: CONSTRUTORA ALFA - CONTRATO - 1234 - MEDICAO - 1 - NF 12.pdf
 *  Campos     → empresa: só letras e espaços (sem números), guardada em MAIÚSCULAS e sem
 *               espaços repetidos | contrato, medição e nota fiscal: só dígitos 0-9
 *  carregar   → lê os PDFs escolhidos (SHA-256 e duplicidade pelo histórico); não altera nada
 *  planejar   → recalcula o nome final e a situação de cada PDF (rápido: só consulta o disco)
 *               PENDENTE (campos a preencher) | PRONTO | IGNORADO (já tem o nome) | BLOQUEADO
 *  renomear   → registra a execução no histórico (processo PDF) ANTES de mexer no disco,
 *               confere de novo cada PDF e renomeia NA MESMA PASTA, sem sobrescrever.
 *               O conteúdo nunca é alterado. Pode ser desfeito pelo Histórico.
 *               Progresso e cancelamento opcionais: o cancelamento termina o PDF atual e para;
 *               os que faltaram continuam PRONTOS na lista e não entram no histórico.
 *  Erros      → mensagem_erro: texto específico para arquivo em uso, sem permissão, nome já
 *               existente e caminho longo (em vez da mensagem crua do Windows)
 *  Digitação  → limpar_texto: o que foi colado é limpo (caracteres proibidos, espaços) e a
 *               tela explica o que mudou | partes_do_nome: o nome em partes, para a prévia
 *  ============================================================================================ """
from __future__ import annotations

import errno
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from spta import eventos, historico
from spta.arquivos import calcular_sha256
from spta.dominio import Status

EXTENSAO_PDF = ".pdf"
ASSINATURA_PDF = b"%PDF-"
LIMITE_CAMINHO_WINDOWS = 259
MAXIMO_EMPRESA, MAXIMO_NUMERO = 120, 20
DESCRICAO_PADRAO = "EMPRESA - CONTRATO - nº - MEDICAO - nº - NF nº"

CAMPOS = ("empresa", "contrato", "medicao", "nota_fiscal")
ROTULOS_CAMPOS = {"empresa": "Nome da empresa", "contrato": "Contrato", "medicao": "Medição",
                  "nota_fiscal": "Nota fiscal"}
CAMPOS_NUMERICOS = ("contrato", "medicao", "nota_fiscal")

# Situação de cada PDF na tela (antes e depois de renomear)
PENDENTE, PRONTO, IGNORADO, BLOQUEADO = "PENDENTE", "PRONTO", "IGNORADO", "BLOQUEADO"
RENOMEADO, ERRO = "RENOMEADO", "ERRO"
ROTULOS_SITUACAO = {PENDENTE: "Preencher campos", PRONTO: "Pronto", IGNORADO: "Já no padrão",
                    BLOQUEADO: "Bloqueado", RENOMEADO: "Renomeado", ERRO: "Erro"}
_STATUS_DO_HISTORICO = {RENOMEADO: Status.MOVIDO.name, ERRO: Status.ERRO.name,
                        BLOQUEADO: Status.BLOQUEADO.name, IGNORADO: Status.IGNORADO.name,
                        PRONTO: Status.PRONTO.name}

AVISO_JA_RENOMEADO = "PDF já renomeado anteriormente"
AVISO_CONTEUDO_IDENTICO = "Conteúdo idêntico a outro PDF desta lista"
FORMATO_DATA_HORA = "%d/%m/%Y %H:%M"

_EMPRESA_VALIDA = re.compile(r"^[^\W\d_]+( [^\W\d_]+)*$")
_SO_DIGITOS = re.compile(r"^[0-9]*$")
PROIBIDOS_WINDOWS = '\\/:*?"<>|'


# =========================================================================== campos
def texto_permitido(campo: str, texto: str) -> bool:
    """Para a digitação: empresa aceita só letras e espaços; os demais, só dígitos."""
    if campo in CAMPOS_NUMERICOS:
        return bool(_SO_DIGITOS.match(texto)) and len(texto) <= MAXIMO_NUMERO
    return all(c == " " or c.isalpha() for c in texto) and len(texto) <= MAXIMO_EMPRESA * 2


def limpar_texto(campo: str, texto: str) -> tuple[str, str]:
    """(texto aceito pelo campo, explicação do que foi removido ou "" se nada mudou).
    Usado ao colar e ao importar: em vez de recusar tudo, fica o que vale."""
    if campo in CAMPOS_NUMERICOS:
        limpo = "".join(c for c in texto if c in "0123456789")[:MAXIMO_NUMERO]
        motivo = "só números são aceitos" if limpo != texto.strip() else ""
    else:
        trocado = "".join(c if (c.isalpha() or c == " ") else " " for c in texto)
        limpo = " ".join(trocado.split()).upper()[:MAXIMO_EMPRESA]
        removidos = sorted({c for c in texto if not (c.isalpha() or c.isspace())})
        if removidos:
            proibidos = [c for c in removidos if c in PROIBIDOS_WINDOWS]
            motivo = ("caracteres não permitidos removidos: " + " ".join(removidos)
                      + (" (proibidos em nomes de arquivo no Windows)" if proibidos else ""))
        elif limpo != texto.upper():
            motivo = "espaços extras removidos"
        else:
            motivo = ""
    return limpo, motivo


@dataclass(frozen=True)
class DadosPdf:
    empresa: str = ""
    contrato: str = ""
    medicao: str = ""
    nota_fiscal: str = ""

    def normalizados(self) -> DadosPdf:
        return DadosPdf(empresa=" ".join(self.empresa.split()).upper(),
                        contrato=self.contrato.strip(), medicao=self.medicao.strip(),
                        nota_fiscal=self.nota_fiscal.strip())

    @property
    def vazio(self) -> bool:
        return not any(getattr(self, campo).strip() for campo in CAMPOS)


def validar(dados: DadosPdf) -> dict[str, str]:
    """{campo: motivo} dos campos inválidos (vazio = tudo certo)."""
    d = dados.normalizados()
    erros: dict[str, str] = {}
    if not d.empresa:
        erros["empresa"] = "informe o nome da empresa"
    elif not _EMPRESA_VALIDA.match(d.empresa):
        erros["empresa"] = "use só letras e espaços (sem números ou símbolos)"
    elif len(d.empresa) > MAXIMO_EMPRESA:
        erros["empresa"] = f"no máximo {MAXIMO_EMPRESA} caracteres"
    for campo in CAMPOS_NUMERICOS:
        valor = getattr(d, campo)
        if not valor:
            erros[campo] = f"informe {ROTULOS_CAMPOS[campo].lower()}"
        elif not _SO_DIGITOS.match(valor):
            erros[campo] = "use só números"
        elif len(valor) > MAXIMO_NUMERO:
            erros[campo] = f"no máximo {MAXIMO_NUMERO} dígitos"
    return erros


def nome_padronizado(dados: DadosPdf) -> str:
    """Nome final do arquivo. ValueError se algum campo for inválido."""
    if erros := validar(dados):
        raise ValueError("; ".join(f"{ROTULOS_CAMPOS[c]}: {m}" for c, m in erros.items()))
    d = dados.normalizados()
    return (f"{d.empresa} - CONTRATO - {d.contrato} - MEDICAO - {d.medicao} - "
            f"NF {d.nota_fiscal}{EXTENSAO_PDF}")


# Partes do nome (prévia colorida): (campo ou "" para o texto fixo, texto, preenchido)
TEXTO_VAZIO = {"empresa": "[empresa]", "contrato": "[contrato]", "medicao": "[medição]",
               "nota_fiscal": "[nº NF]"}


def partes_do_nome(dados: DadosPdf) -> list[tuple[str, str, bool]]:
    """O nome em partes, na mesma montagem de nome_padronizado. Campos vazios viram o
    marcador entre colchetes (preenchido=False)."""
    d = dados.normalizados()

    def campo(nome: str) -> tuple[str, str, bool]:
        valor = getattr(d, nome)
        return (nome, valor, True) if valor else (nome, TEXTO_VAZIO[nome], False)

    return [campo("empresa"), ("", " - CONTRATO - ", True), campo("contrato"),
            ("", " - MEDICAO - ", True), campo("medicao"), ("", " - NF ", True),
            campo("nota_fiscal"), ("", EXTENSAO_PDF, True)]


# =========================================================================== plano
@dataclass
class ItemPdf:
    origem: Path
    dados: DadosPdf = field(default_factory=DadosPdf)
    destino: Path | None = None
    situacao: str = PENDENTE
    motivo: str = ""
    avisos: list[str] = field(default_factory=list)
    hash_sha256: str | None = None
    duplicidade: str = ""

    @property
    def pronto(self) -> bool:
        return self.situacao == PRONTO and self.destino is not None

    @property
    def rotulo_situacao(self) -> str:
        return ROTULOS_SITUACAO.get(self.situacao, self.situacao)


def eh_pdf(caminho: Path) -> bool:
    return caminho.suffix.lower() == EXTENSAO_PDF


def _assinatura_pdf(caminho: Path) -> bool:
    with open(caminho, "rb") as arquivo:
        return arquivo.read(1024).lstrip().startswith(ASSINATURA_PDF)


def _hash_ou_none(caminho: Path) -> str | None:
    try:
        return calcular_sha256(caminho)
    except OSError:
        return None


def _descrever_anterior(anterior: historico.RegistroArquivo) -> str:
    quando = anterior.processado_em.strftime(FORMATO_DATA_HORA) if anterior.processado_em else "?"
    return f"{quando} · {anterior.nome_original} → {anterior.nome_final or '—'}"


def carregar(caminhos: Iterable[Path | str]) -> list[ItemPdf]:
    """Monta a lista (sem repetir o mesmo caminho), com SHA-256 e duplicidade. Somente leitura."""
    vistos: set[str] = set()
    itens: list[ItemPdf] = []
    for caminho in map(Path, caminhos):
        chave = os.path.normcase(os.path.abspath(caminho))
        if chave not in vistos:
            vistos.add(chave)
            itens.append(ItemPdf(caminho))
    for item in itens:
        if item.origem.is_file() and eh_pdf(item.origem):
            item.hash_sha256 = _hash_ou_none(item.origem)
    try:
        anteriores = historico.processamentos_anteriores(i.hash_sha256 for i in itens)
    except Exception as erro:  # noqa: BLE001 - sem histórico a lista continua, com evento
        anteriores = {}
        eventos.registrar(eventos.WARNING, eventos.AVISO,
                          f"histórico indisponível; duplicidade de PDF não verificada: {erro}")
    primeiro: dict[str, Path] = {}
    for item in itens:
        if not item.hash_sha256:
            continue
        primeiro.setdefault(item.hash_sha256, item.origem)
        if (anterior := anteriores.get(item.hash_sha256)) is not None:
            item.duplicidade = _descrever_anterior(anterior)
            item.avisos.append(f"{AVISO_JA_RENOMEADO}: {item.duplicidade}")
        elif primeiro[item.hash_sha256] != item.origem:
            item.duplicidade = f"igual a {primeiro[item.hash_sha256].name} (nesta lista)"
            item.avisos.append(f"{AVISO_CONTEUDO_IDENTICO}: {primeiro[item.hash_sha256].name}")
    planejar(itens)
    eventos.registrar(eventos.INFO, eventos.ANALISE_FIM,
                      f"{len(itens)} PDF(s) carregado(s) para renomear; "
                      f"{sum(1 for i in itens if i.duplicidade)} duplicado(s)",
                      acao="carregar PDF", resultado="concluída")
    return itens


def _chave(caminho: Path) -> str:
    """Comparação de caminhos como o Windows faz (sem diferenciar maiúsculas)."""
    return os.path.normcase(str(caminho)).casefold()


def _mesmo_arquivo(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _planejar_item(item: ItemPdf) -> None:
    item.destino, item.motivo = None, ""
    origem = item.origem
    if not eh_pdf(origem):
        item.situacao, item.motivo = BLOQUEADO, "não é um arquivo .pdf"
        return
    if not origem.is_file():
        item.situacao, item.motivo = BLOQUEADO, "arquivo não encontrado"
        return
    try:
        if not _assinatura_pdf(origem):
            item.situacao, item.motivo = BLOQUEADO, "o conteúdo não é de um PDF"
            return
    except OSError as erro:
        item.situacao, item.motivo = BLOQUEADO, f"não foi possível ler o arquivo: {erro}"
        return
    if erros := validar(item.dados):
        item.situacao = PENDENTE
        item.motivo = "; ".join(f"{ROTULOS_CAMPOS[c]}: {m}" for c, m in erros.items())
        return
    destino = origem.with_name(nome_padronizado(item.dados))
    item.destino = destino
    if destino.name == origem.name:
        item.situacao, item.motivo = IGNORADO, "o arquivo já tem este nome"
    elif destino.exists() and not _mesmo_arquivo(origem, destino):
        item.situacao, item.motivo = BLOQUEADO, "já existe um arquivo com este nome na pasta"
    elif len(str(destino)) > LIMITE_CAMINHO_WINDOWS:
        item.situacao = BLOQUEADO
        item.motivo = f"caminho final com mais de {LIMITE_CAMINHO_WINDOWS} caracteres"
    else:
        item.situacao = PRONTO


def planejar(itens: list[ItemPdf]) -> None:
    """Recalcula destino e situação de cada PDF (os já renomeados ficam como estão).
    Somente leitura."""
    for item in itens:
        if item.situacao != RENOMEADO:
            _planejar_item(item)
    repetidos = Counter(_chave(i.destino) for i in itens
                        if i.destino is not None and i.situacao in (PRONTO, IGNORADO))
    for item in itens:
        if item.destino is not None and item.situacao == PRONTO and \
                repetidos[_chave(item.destino)] > 1:
            item.situacao = BLOQUEADO
            item.motivo = "outro PDF desta lista ficaria com o mesmo nome"


# =========================================================================== renomear
@dataclass
class ResultadoRenomeacao:
    execucao_id: str
    situacao: str
    renomeados: int
    erros: int
    bloqueados: int
    falhas_de_registro: list[str] = field(default_factory=list)
    cancelado: bool = False
    nao_executados: int = 0


AoProgredir = Callable[[int, int, str], None]  # (feitos, total, nome do arquivo)

# winerror do Windows / errno -> mensagem para o usuário
_ERROS_WINDOWS = {32: "arquivo em uso por outro programa (feche-o e tente de novo)",
                  33: "arquivo em uso por outro programa (feche-o e tente de novo)",
                  5: "sem permissão para renomear na pasta", 183: "já existe um arquivo "
                  "com este nome", 80: "já existe um arquivo com este nome",
                  206: "caminho muito longo para o Windows",
                  3: "a pasta não foi encontrada", 2: "o arquivo não foi encontrado"}
_ERROS_POSIX = {errno.EACCES: "sem permissão para renomear na pasta",
                errno.EPERM: "sem permissão para renomear na pasta",
                errno.EEXIST: "já existe um arquivo com este nome",
                errno.ENAMETOOLONG: "caminho muito longo para o Windows",
                errno.ENOENT: "o arquivo não foi encontrado"}


def mensagem_erro(erro: OSError) -> str:
    """Mensagem específica (arquivo em uso, sem permissão, nome já existe, caminho longo)."""
    if isinstance(erro, FileExistsError):
        return "já existe um arquivo com este nome"
    texto = _ERROS_WINDOWS.get(getattr(erro, "winerror", None) or -1) \
        or _ERROS_POSIX.get(erro.errno or -1)
    return texto or str(erro)


def _renomear_sem_sobrescrever(origem: Path, destino: Path) -> None:
    if destino.exists() and not _mesmo_arquivo(origem, destino):
        raise FileExistsError(f"já existe um arquivo com este nome: {destino}")
    os.rename(origem, destino)  # mesma pasta: atômico; no Windows falha se o destino existir


def _executar_item(item: ItemPdf) -> None:
    hash_previa = item.hash_sha256
    _planejar_item(item)  # confere de novo: o disco pode ter mudado desde a tela
    if item.situacao != PRONTO:
        return
    hash_atual = _hash_ou_none(item.origem)
    if hash_previa and hash_atual != hash_previa:
        item.situacao = BLOQUEADO
        item.motivo = "o arquivo mudou desde que foi carregado; carregue de novo"
        return
    item.hash_sha256 = hash_atual
    try:
        _renomear_sem_sobrescrever(item.origem, item.destino)
    except OSError as erro:
        item.situacao, item.motivo = ERRO, mensagem_erro(erro)
        return
    item.situacao, item.motivo = RENOMEADO, ""


def _registro(item: ItemPdf, tamanho: int | None) -> historico.PdfRenomeado:
    d = item.dados.normalizados()
    return historico.PdfRenomeado(
        origem=item.origem, destino=item.destino if item.situacao != PENDENTE else None,
        status=_STATUS_DO_HISTORICO.get(item.situacao, Status.ERRO.name), empresa=d.empresa,
        contrato=d.contrato, medicao=d.medicao, nota_fiscal=d.nota_fiscal,
        avisos=tuple(item.avisos),
        erro=item.motivo if item.situacao in (ERRO, BLOQUEADO) else "",
        hash_sha256=item.hash_sha256, tamanho=tamanho, duplicado=bool(item.duplicidade))


def renomear(itens: list[ItemPdf], ao_progredir: AoProgredir | None = None,
             cancelado: Callable[[], bool] | None = None) -> ResultadoRenomeacao:
    """Renomeia os PDFs PRONTOS (os demais ficam como estão e não são registrados).
    Lança exceção SEM tocar em arquivos se o histórico não abrir. ``cancelado()`` é
    consultado antes de cada PDF: o atual sempre termina."""
    alvos = [item for item in itens if item.pronto]
    total = len(alvos)
    execucao_id = historico.novo_id()
    raizes = list(dict.fromkeys(item.origem.parent for item in alvos))
    historico.iniciar_execucao(execucao_id, "", "", raizes, regra_nomenclatura=DESCRICAO_PADRAO,
                               processo=historico.PROCESSO_PDF)
    eventos.registrar(eventos.INFO, eventos.PROCESSAMENTO_INICIO,
                      f"renomear {len(alvos)} PDF(s)", execucao_id=execucao_id,
                      acao="renomear")
    registros: list[historico.PdfRenomeado] = []
    feitos: list[ItemPdf] = []
    try:
        for item in alvos:
            if cancelado is not None and cancelado():
                break
            try:
                tamanho = item.origem.stat().st_size
            except OSError:
                tamanho = None
            _executar_item(item)
            registros.append(_registro(item, tamanho))
            feitos.append(item)
            if ao_progredir is not None:
                ao_progredir(len(feitos), total, item.origem.name)
    except BaseException as erro:
        try:
            historico.concluir_renomeacao(execucao_id, registros)
            historico.marcar_falha(execucao_id)
        finally:
            eventos.registrar(eventos.ERROR, eventos.PROCESSAMENTO_FIM, f"interrompido: {erro}",
                              execucao_id=execucao_id, acao="renomear",
                              resultado=historico.ROTULOS_SITUACAO[historico.FALHOU])
        raise

    falhas: list[str] = []
    try:
        situacao = historico.concluir_renomeacao(execucao_id, registros)
    except Exception as erro:  # noqa: BLE001 - os arquivos JÁ foram renomeados
        situacao = historico.EM_ANDAMENTO
        falhas.append(f"histórico não atualizado: {erro}")
    nao_executados = total - len(feitos)
    alvos = feitos
    contagem = Counter(item.situacao for item in alvos)
    if not eventos.registrar_varios([
            {"nivel": eventos.INFO if item.situacao == RENOMEADO else eventos.ERROR
             if item.situacao == ERRO else eventos.WARNING,
             "evento": eventos.ARQUIVO_RENOMEADO if item.situacao == RENOMEADO
             else eventos.ERRO if item.situacao == ERRO else eventos.ARQUIVO_BLOQUEADO,
             "execucao_id": execucao_id, "arquivo": str(item.origem), "acao": "renomear",
             "resultado": item.rotulo_situacao,
             "mensagem": f"→ {item.destino.name}" if item.situacao == RENOMEADO and item.destino
             else item.motivo} for item in alvos]):
        falhas.append("eventos dos arquivos não registrados")
    eventos.registrar(eventos.ERROR if contagem[ERRO] else eventos.INFO,
                      eventos.PROCESSAMENTO_FIM,
                      f"{contagem[RENOMEADO]} PDF(s) renomeado(s), {contagem[BLOQUEADO]} "
                      f"bloqueado(s), {contagem[ERRO]} erro(s)"
                      + (f"; cancelado pelo usuário ({nao_executados} não executado(s))"
                         if nao_executados else ""), execucao_id=execucao_id,
                      acao="renomear",
                      resultado=historico.ROTULOS_SITUACAO.get(situacao, situacao))
    return ResultadoRenomeacao(execucao_id, situacao, contagem[RENOMEADO], contagem[ERRO],
                               contagem[BLOQUEADO], falhas, cancelado=bool(nao_executados),
                               nao_executados=nao_executados)
