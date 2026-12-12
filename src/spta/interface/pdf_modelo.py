"""=================================================================================================
 *  SPTA | interface/pdf_modelo — regras puras da tela Renomear PDF (sem Tk, testáveis)
 *  Entrada    → expandir_entrada: arquivos e pastas (com ou sem subpastas) viram a lista de
 *               PDFs, sem repetir; o resto é ignorado com o motivo (o aviso mostra quais)
 *  Status     → Pronto | Incompleto | Bloqueado | Erro | Renomeado | Já no padrão, sempre com
 *               ícone + texto (nunca só cor). Filtro: Todos, Incompletos, Prontos,
 *               Bloqueados (inclui Erro) e Renomeados
 *  Busca      → arquivo, empresa, contrato, medição e NF (sem diferenciar maiúsculas/acentos)
 *  Lote       → planejar_aplicacao / aplicar: quantos serão afetados e quantos valores já
 *               preenchidos seriam sobrescritos (a tela pede confirmação nesse caso)
 *               preencher_para_baixo (Ctrl+D): a 1ª linha marcada (ou a de cima) é copiada
 *  Sugestões  → sugerir_do_nome: contrato, medição e NF tirados do nome atual do arquivo por
 *               expressões regulares (configuráveis); um nome já no padrão devolve os 4 campos.
 *               Nunca preenche sozinho: a tela mostra e o usuário aceita
 *  Memória    → empresas e contratos já usados (histórico + lista atual) para autocompletar;
 *               ao escolher a empresa, os contratos dela vêm primeiro
 *  Navegação  → posição "3 de 25" e próximo PDF incompleto (Enter no último campo)
 *  Planilha   → planejar_importacao: casa as linhas pelo nome do arquivo e resume o resultado
 *  Desfazer   → ultima_renomeacao_desfazivel: a execução de PDF mais recente que ainda tem
 *               arquivos a devolver (o desfazer em si é o mesmo do Histórico: tudo ou nada)
 *  ============================================================================================ """
from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from spta import historico, renomeacao
from spta.interface.apresentacao import TipoBadge
from spta.renomeacao import CAMPOS, DadosPdf, ItemPdf

# ------------------------------------------------------------------------ entrada
MOTIVO_NAO_PDF = "não é PDF"
MOTIVO_INEXISTENTE = "não encontrado"
MOTIVO_JA_NA_LISTA = "já está na lista"


@dataclass
class Entrada:
    pdfs: list[Path] = field(default_factory=list)
    ignorados: list[tuple[Path, str]] = field(default_factory=list)  # (caminho, motivo)
    repetidos: int = 0


def chave_caminho(caminho: str | Path) -> str:
    return os.path.normcase(os.path.abspath(str(caminho))).casefold()


def _pdfs_da_pasta(pasta: Path, subpastas: bool) -> Iterable[Path]:
    try:
        arquivos = pasta.rglob("*") if subpastas else pasta.iterdir()
        return sorted((p for p in arquivos if p.is_file() and renomeacao.eh_pdf(p)),
                      key=lambda p: str(p).casefold())
    except OSError:
        return []


def expandir_entrada(caminhos: Iterable[str | Path], ja_carregados: Iterable[str | Path] = (),
                     subpastas: bool = False) -> Entrada:
    """PDFs (de arquivos soltos e pastas), sem repetir os da lista atual. Lê o disco."""
    resultado = Entrada()
    vistos = {chave_caminho(c) for c in ja_carregados}
    for bruto in caminhos:
        caminho = Path(bruto)
        if caminho.is_dir():
            candidatos = list(_pdfs_da_pasta(caminho, subpastas))
        elif caminho.is_file():
            if not renomeacao.eh_pdf(caminho):
                resultado.ignorados.append((caminho, MOTIVO_NAO_PDF))
                continue
            candidatos = [caminho]
        else:
            resultado.ignorados.append((caminho, MOTIVO_INEXISTENTE))
            continue
        for pdf in candidatos:
            chave = chave_caminho(pdf)
            if chave in vistos:
                resultado.repetidos += 1
                continue
            vistos.add(chave)
            resultado.pdfs.append(pdf)
    return resultado


def descrever_entrada(entrada: Entrada, limite: int = 5) -> str:
    """Aviso dos ignorados e repetidos ('' se não houver)."""
    partes = []
    if entrada.ignorados:
        nomes = [f"{c.name or c} ({motivo})" for c, motivo in entrada.ignorados[:limite]]
        if len(entrada.ignorados) > limite:
            nomes.append(f"e mais {len(entrada.ignorados) - limite}")
        partes.append(f"{len(entrada.ignorados)} item(ns) ignorado(s): " + ", ".join(nomes))
    if entrada.repetidos:
        partes.append(f"{entrada.repetidos} PDF(s) já estavam na lista")
    return ".\n".join(partes)


def tem_dados(itens: Iterable[ItemPdf]) -> int:
    """Quantos PDFs (ainda não renomeados) têm algum campo preenchido."""
    return sum(1 for i in itens if i.situacao != renomeacao.RENOMEADO and not i.dados.vazio)


# ------------------------------------------------------------------------ status
INCOMPLETO = "Incompleto"
ROTULOS_STATUS = {renomeacao.PENDENTE: INCOMPLETO, renomeacao.PRONTO: "Pronto",
                  renomeacao.BLOQUEADO: "Bloqueado", renomeacao.ERRO: "Erro",
                  renomeacao.RENOMEADO: "Renomeado", renomeacao.IGNORADO: "Já no padrão"}
BADGE_STATUS = {renomeacao.PENDENTE: TipoBadge.AVISO, renomeacao.PRONTO: TipoBadge.INFO,
                renomeacao.BLOQUEADO: TipoBadge.ERRO, renomeacao.ERRO: TipoBadge.ERRO,
                renomeacao.RENOMEADO: TipoBadge.SUCESSO, renomeacao.IGNORADO: TipoBadge.NEUTRO}
ICONE_STATUS = {renomeacao.PENDENTE: "editar", renomeacao.PRONTO: "relogio",
                renomeacao.BLOQUEADO: "bloqueado", renomeacao.ERRO: "erro",
                renomeacao.RENOMEADO: "sucesso", renomeacao.IGNORADO: "info"}
GRAVIDADE = {renomeacao.ERRO: 0, renomeacao.BLOQUEADO: 1, renomeacao.PENDENTE: 2,
             renomeacao.PRONTO: 3, renomeacao.IGNORADO: 4, renomeacao.RENOMEADO: 5}

TODOS, INCOMPLETOS, PRONTOS, BLOQUEADOS, RENOMEADOS = (
    "todos", "incompletos", "prontos", "bloqueados", "renomeados")
FILTROS = (TODOS, INCOMPLETOS, PRONTOS, BLOQUEADOS, RENOMEADOS)
ROTULOS_FILTRO = {TODOS: "Todos", INCOMPLETOS: "Incompletos", PRONTOS: "Prontos",
                  BLOQUEADOS: "Bloqueados", RENOMEADOS: "Renomeados"}
DICAS_FILTRO = {TODOS: "Mostra todos os PDFs da lista.",
                INCOMPLETOS: "Falta preencher ou corrigir algum campo.",
                PRONTOS: "Campos válidos e nome livre: serão renomeados.",
                BLOQUEADOS: "Não serão renomeados (conflito, caminho longo, erro...).",
                RENOMEADOS: "Já renomeados nesta tela."}
_CATEGORIA = {renomeacao.PENDENTE: INCOMPLETOS, renomeacao.PRONTO: PRONTOS,
              renomeacao.BLOQUEADO: BLOQUEADOS, renomeacao.ERRO: BLOQUEADOS,
              renomeacao.RENOMEADO: RENOMEADOS}


def categoria(item: ItemPdf) -> str:
    """Filtro a que o PDF pertence ('' = Já no padrão: só aparece em Todos)."""
    return _CATEGORIA.get(item.situacao, "")


def contar(itens: Iterable[ItemPdf]) -> dict[str, int]:
    contagem = dict.fromkeys(FILTROS, 0)
    for item in itens:
        contagem[TODOS] += 1
        if cat := categoria(item):
            contagem[cat] += 1
    return contagem


def _sem_acentos(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold()


def corresponde(item: ItemPdf, termo: str) -> bool:
    termo = _sem_acentos(termo.strip())
    if not termo:
        return True
    d = item.dados
    alvo = " ".join([item.origem.name, item.destino.name if item.destino else "",
                     d.empresa, d.contrato, d.medicao, d.nota_fiscal])
    return termo in _sem_acentos(alvo)


def filtrar(itens: Iterable[ItemPdf], filtro: str = TODOS, termo: str = "") -> list[ItemPdf]:
    return [i for i in itens if (filtro == TODOS or categoria(i) == filtro)
            and corresponde(i, termo)]


def campos_faltando(item: ItemPdf) -> set[str]:
    """Campos obrigatórios vazios (o destaque da célula) — não vale para os renomeados."""
    if item.situacao in (renomeacao.RENOMEADO, renomeacao.IGNORADO):
        return set()
    return {c for c in CAMPOS if not getattr(item.dados, c).strip()}


def campos_invalidos(item: ItemPdf) -> dict[str, str]:
    """{campo: motivo} dos preenchidos mas inválidos."""
    if item.situacao == renomeacao.RENOMEADO:
        return {}
    erros = renomeacao.validar(item.dados)
    return {c: m for c, m in erros.items() if getattr(item.dados, c).strip()}


# ------------------------------------------------------------------------ lote
@dataclass
class Aplicacao:
    afetados: list[ItemPdf]
    sobrescritos: int        # valores já preenchidos (e diferentes) que seriam trocados
    valor: str = ""          # preencher para baixo: o valor copiado


def _editaveis(itens: Iterable[ItemPdf]) -> list[ItemPdf]:
    return [i for i in itens if i.situacao != renomeacao.RENOMEADO]


def planejar_aplicacao(alvos: Iterable[ItemPdf], valores: dict[str, str],
                       so_vazios: bool = False) -> Aplicacao:
    """Quem muda ao aplicar ``valores`` ({campo: valor}) nos ``alvos``."""
    afetados, sobrescritos = [], 0
    for item in _editaveis(alvos):
        muda = False
        for campo, valor in valores.items():
            atual = getattr(item.dados, campo).strip()
            if so_vazios and atual:
                continue
            if atual != valor:
                muda = True
                sobrescritos += bool(atual)
        if muda:
            afetados.append(item)
    return Aplicacao(afetados, sobrescritos)


def aplicar(alvos: Iterable[ItemPdf], valores: dict[str, str], so_vazios: bool = False) -> int:
    """Aplica e devolve quantos PDFs mudaram (o chamador replaneja)."""
    plano = planejar_aplicacao(alvos, valores, so_vazios)
    for item in plano.afetados:
        novos = {c: v for c, v in valores.items()
                 if not (so_vazios and getattr(item.dados, c).strip())}
        item.dados = DadosPdf(**{**vars(item.dados), **novos})
    return len(plano.afetados)


def preencher_para_baixo(ordem: Sequence[ItemPdf], marcados: Iterable[ItemPdf],
                         campo: str) -> Aplicacao | None:
    """Ctrl+D como numa planilha: com vários marcados, o valor do 1º (na ordem exibida) vai
    para os demais; com um só, ele recebe o valor da linha de cima. None = nada a copiar."""
    marcados = set(map(id, marcados))
    posicoes = [n for n, item in enumerate(ordem) if id(item) in marcados]
    if not posicoes:
        return None
    if len(posicoes) == 1:
        if posicoes[0] == 0:
            return None
        origem, destinos = ordem[posicoes[0] - 1], [ordem[posicoes[0]]]
    else:
        origem, destinos = ordem[posicoes[0]], [ordem[n] for n in posicoes[1:]]
    valor = getattr(origem.dados, campo).strip()
    if not valor:
        return None
    plano = planejar_aplicacao(destinos, {campo: valor})
    plano.valor = valor
    return plano


# ------------------------------------------------------------------------ sugestões do nome
_SEP = r"[\s._\-:#nº°o]*"
PADROES_SUGESTAO = {
    "contrato": rf"(?<![a-z])(?:contrato|contr|ct){_SEP}(\d{{1,20}})",
    "medicao": rf"(?<![a-z])(?:medi[cç][aã]o|medicao|med|bm){_SEP}(\d{{1,20}})",
    "nota_fiscal": rf"(?<![a-z])(?:nota[\s._\-]*fiscal|nfs-?e|nf-?e|nfse|nfe|nf){_SEP}"
                   rf"(\d{{1,20}})",
}
_NOME_PADRAO = re.compile(r"^(?P<empresa>[^\W\d_]+(?: [^\W\d_]+)*) - CONTRATO - "
                          r"(?P<contrato>\d+) - MEDICAO - (?P<medicao>\d+) - "
                          r"NF (?P<nota_fiscal>\d+)\.pdf$", re.IGNORECASE)


def compilar_padroes(padroes: dict | None) -> dict[str, re.Pattern]:
    """Padrões válidos (os inválidos ou de campos desconhecidos são ignorados)."""
    resultado = {}
    for campo, texto in {**PADROES_SUGESTAO, **(padroes or {})}.items():
        if campo not in CAMPOS or not isinstance(texto, str):
            continue
        try:
            resultado[campo] = re.compile(texto, re.IGNORECASE)
        except re.error:
            if campo in PADROES_SUGESTAO:
                resultado[campo] = re.compile(PADROES_SUGESTAO[campo], re.IGNORECASE)
    return resultado


def sugerir_do_nome(nome: str, padroes: dict[str, re.Pattern] | None = None) -> dict[str, str]:
    """{campo: valor} encontrados no nome do arquivo (só os que passam na validação)."""
    if casado := _NOME_PADRAO.match(nome):
        return {c: (casado[c].upper() if c == "empresa" else casado[c]) for c in CAMPOS}
    padroes = padroes if padroes is not None else compilar_padroes(None)
    base = Path(nome).stem
    sugestoes = {}
    for campo, padrao in padroes.items():
        if (casado := padrao.search(base)) and casado.groups():
            valor, _motivo = renomeacao.limpar_texto(campo, casado.group(1))
            if valor:
                sugestoes[campo] = valor
    return sugestoes


def sugestoes_pendentes(item: ItemPdf, sugestoes: dict[str, str]) -> dict[str, str]:
    """Só o que ainda está vazio ou diferente (o que vale mostrar como sugestão)."""
    return {c: v for c, v in sugestoes.items() if getattr(item.dados, c).strip() != v}


# ------------------------------------------------------------------------ texto do PDF
_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_NF_TEXTO = re.compile(r"(?:NFS-?e|NF-?e|nota\s+fiscal(?:\s+eletr[oô]nica)?(?:\s+de\s+servi"
                       r"[cç]os?)?|\bNF\b)[^\d\n]{0,25}(\d{1,9})", re.IGNORECASE)
_CONTRATO_TEXTO = re.compile(r"contrato[^\d\n]{0,20}(\d{1,20})", re.IGNORECASE)


def formatar_cnpj(digitos: str) -> str:
    d = re.sub(r"\D", "", digitos)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else digitos


def sugestoes_do_texto(texto: str) -> dict[str, list[str]]:
    """{'nota_fiscal': [...], 'contrato': [...], 'cnpj': [...]} achados no texto do PDF."""
    def unicos(valores: Iterable[str], limite: int = 3) -> list[str]:
        return list(dict.fromkeys(v.lstrip("0") or "0" for v in valores))[:limite]

    return {"nota_fiscal": unicos(m.group(1) for m in _NF_TEXTO.finditer(texto)),
            "contrato": unicos(m.group(1) for m in _CONTRATO_TEXTO.finditer(texto)),
            "cnpj": list(dict.fromkeys(formatar_cnpj(m.group(0))
                                       for m in _CNPJ.finditer(texto)))[:3]}


# ------------------------------------------------------------------------ memória (autocompletar)
LIMITE_EMPRESAS, LIMITE_CONTRATOS = 300, 50


@dataclass
class Memoria:
    """Empresas (mais recentes primeiro) e os contratos de cada uma."""
    contratos: dict[str, list[str]] = field(default_factory=dict)

    def registrar(self, empresa: str, contrato: str = "") -> None:
        empresa = " ".join(empresa.split()).upper()
        if not empresa:
            return
        lista = self.contratos.pop(empresa, [])
        if contrato := contrato.strip():
            lista = [contrato, *(c for c in lista if c != contrato)][:LIMITE_CONTRATOS]
        self.contratos = {empresa: lista, **self.contratos}
        if len(self.contratos) > LIMITE_EMPRESAS:
            self.contratos = dict(list(self.contratos.items())[:LIMITE_EMPRESAS])

    def registrar_varios(self, pares: Iterable[tuple[str, str]]) -> None:
        for empresa, contrato in reversed(list(pares)):  # o 1º da lista fica no topo
            self.registrar(empresa, contrato)

    def empresas(self, prefixo: str = "", limite: int = 8) -> list[str]:
        termo = _sem_acentos(prefixo.strip())
        nomes = list(self.contratos)
        inicio = [n for n in nomes if _sem_acentos(n).startswith(termo)]
        meio = [n for n in nomes if termo and termo in _sem_acentos(n) and n not in inicio]
        return [n for n in [*inicio, *meio] if n != prefixo.strip().upper()][:limite]

    def contratos_de(self, empresa: str, prefixo: str = "", limite: int = 8) -> list[str]:
        empresa = " ".join(empresa.split()).upper()
        proprios = self.contratos.get(empresa, [])
        outros = [c for lista in self.contratos.values() for c in lista if c not in proprios]
        todos = list(dict.fromkeys([*proprios, *outros]))
        return [c for c in todos if c.startswith(prefixo.strip()) and c != prefixo.strip()][
            :limite]


# ------------------------------------------------------------------------ navegação
def posicao(ordem: Sequence[ItemPdf], item: ItemPdf | None) -> int | None:
    return next((n for n, i in enumerate(ordem) if i is item), None)


def texto_posicao(ordem: Sequence[ItemPdf], item: ItemPdf | None) -> str:
    n = posicao(ordem, item)
    return f"{n + 1} de {len(ordem)}" if n is not None else f"— de {len(ordem)}"


def proximo_incompleto(ordem: Sequence[ItemPdf], item: ItemPdf | None) -> ItemPdf | None:
    """Próximo PDF Incompleto depois do atual (dá a volta na lista)."""
    inicio = posicao(ordem, item)
    inicio = -1 if inicio is None else inicio
    for passo in range(1, len(ordem) + 1):
        candidato = ordem[(inicio + passo) % len(ordem)]
        if candidato is not item and candidato.situacao == renomeacao.PENDENTE:
            return candidato
    return None


# ------------------------------------------------------------------------ ordenação
def chave_ordenacao(item: ItemPdf, coluna: str) -> tuple:
    d = item.dados
    if coluna == "status":
        return (GRAVIDADE.get(item.situacao, 9), item.origem.name.casefold())
    if coluna in ("contrato", "medicao", "nota_fiscal"):
        valor = getattr(d, coluna).strip()
        return (0, int(valor), "") if valor.isdigit() else (1, 0, valor)
    if coluna == "empresa":
        return (0 if d.empresa.strip() else 1, d.empresa.casefold())
    if coluna == "novo_nome":
        return (0 if item.destino else 1, item.destino.name.casefold() if item.destino else "")
    return (0, item.origem.name.casefold())


# ------------------------------------------------------------------------ importar planilha
CABECALHOS = {
    "arquivo": ("arquivo", "nome do arquivo", "arquivo atual", "nome arquivo", "nome",
                "arquivo original", "pdf", "nome do pdf"),
    "empresa": ("empresa", "nome da empresa", "razao social", "fornecedor"),
    "contrato": ("contrato", "n contrato", "numero do contrato", "nº contrato"),
    "medicao": ("medicao", "medição", "n medicao", "numero da medicao", "bm"),
    "nota_fiscal": ("nf", "nota fiscal", "nota", "n nf", "numero da nf", "nfe", "nfs-e",
                    "nfse", "nº nf"),
}


@dataclass
class Importacao:
    preenchidos: list[tuple[ItemPdf, dict[str, str]]] = field(default_factory=list)
    nao_encontrados: list[str] = field(default_factory=list)  # nomes da planilha sem PDF
    sem_linha: int = 0            # PDFs da lista que a planilha não cita
    sobrescritos: int = 0         # valores já preenchidos (e diferentes) que seriam trocados
    ajustes: list[str] = field(default_factory=list)  # valores limpos (caracteres removidos)
    erro: str = ""


def _normalizar_cabecalho(texto: str) -> str:
    return " ".join(_sem_acentos(texto).replace("º", " ").replace("°", " ")
                    .replace(".", " ").replace("_", " ").split())


def mapear_cabecalho(cabecalho: Sequence[str]) -> dict[str, int]:
    """{campo: índice da coluna} reconhecendo variações de nome (acentos, maiúsculas)."""
    normalizados = [_normalizar_cabecalho(c) for c in cabecalho]
    mapa = {}
    for campo, nomes in CABECALHOS.items():
        aceitos = {_normalizar_cabecalho(n) for n in nomes}
        for indice, texto in enumerate(normalizados):
            if texto in aceitos and indice not in mapa.values():
                mapa[campo] = indice
                break
    return mapa


def _chave_nome(nome: str) -> str:
    nome = nome.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return nome[:-4] if nome.endswith(".pdf") else nome


def planejar_importacao(itens: Sequence[ItemPdf], linhas: Sequence[Sequence[str]]) -> Importacao:
    """Casa as linhas da planilha com os PDFs pelo nome do arquivo (com ou sem .pdf, sem
    diferenciar maiúsculas). Células vazias não apagam o que já foi digitado."""
    resultado = Importacao()
    if not linhas:
        resultado.erro = "a planilha está vazia"
        return resultado
    mapa = mapear_cabecalho(linhas[0])
    if "arquivo" not in mapa:
        resultado.erro = ("coluna com o nome do arquivo não encontrada (use um cabeçalho como "
                          "\"Arquivo\" ou \"Nome do arquivo\")")
        return resultado
    if not set(CAMPOS) & set(mapa):
        resultado.erro = "nenhuma coluna de empresa, contrato, medição ou NF encontrada"
        return resultado
    por_nome = {_chave_nome(i.origem.name): i for i in _editaveis(itens)}
    usados: set[int] = set()
    for linha in linhas[1:]:
        def celula(campo: str, linha=linha) -> str:
            indice = mapa.get(campo)
            return linha[indice].strip() if indice is not None and indice < len(linha) else ""

        nome = celula("arquivo")
        if not nome:
            continue
        item = por_nome.get(_chave_nome(nome))
        if item is None:
            resultado.nao_encontrados.append(nome)
            continue
        valores = {}
        for campo in CAMPOS:
            if bruto := celula(campo):
                limpo, motivo = renomeacao.limpar_texto(campo, bruto)
                if motivo:
                    resultado.ajustes.append(f"{item.origem.name}: {bruto} → {limpo or '(vazio)'}")
                if limpo:
                    valores[campo] = limpo
        if valores:
            usados.add(id(item))
            resultado.sobrescritos += sum(
                1 for c, v in valores.items()
                if getattr(item.dados, c).strip() and getattr(item.dados, c).strip() != v)
            resultado.preenchidos.append((item, valores))
    resultado.sem_linha = sum(1 for i in _editaveis(itens) if id(i) not in usados)
    return resultado


def aplicar_importacao(importacao: Importacao) -> int:
    for item, valores in importacao.preenchidos:
        item.dados = DadosPdf(**{**vars(item.dados), **valores})
    return len(importacao.preenchidos)


# ------------------------------------------------------------------------ desfazer
def ultima_renomeacao_desfazivel() -> historico.Execucao | None:
    """A renomeação de PDF mais recente com arquivos ainda não devolvidos (lê o histórico)."""
    execucoes, _total = historico.buscar_execucoes(
        historico.FiltroHistorico(processo=historico.PROCESSO_PDF), tamanho=20)
    for execucao in execucoes:
        if execucao.tipo != historico.PROCESSAMENTO:
            continue
        return execucao if execucao.processados + execucao.copiados > execucao.desfeitos \
            else None
    return None
