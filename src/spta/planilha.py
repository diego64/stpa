"""=================================================================================================
 *  SPTA | planilha — leitura de planilhas CSV e Excel (.xlsx) sem dependências externas
 *  CSV   → separador ; , ou tab (detectado), UTF-8 (com ou sem BOM) ou Windows-1252
 *  XLSX  → lê a 1ª aba direto do arquivo (zip + XML): textos, números e células vazias.
 *          Fórmulas valem pelo último valor salvo pelo Excel. Não lê .xls (formato antigo).
 *  ler   → lista de linhas (listas de texto); a 1ª é o cabeçalho
 *  Obs: somente leitura; o arquivo nunca é alterado.
 *  Segurança → arquivo de até TAMANHO_MAXIMO_ARQUIVO; no .xlsx cada parte lida descompacta no
 *              máximo TAMANHO_MAXIMO_PARTE (barra "zip bomb"); XML sem DTD/entidades
 *  ============================================================================================ """
from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

EXTENSOES = (".csv", ".txt", ".xlsx")
LIMITE_LINHAS = 100_000
TAMANHO_MAXIMO_ARQUIVO = 50 * 1024 * 1024   # planilha de importação nunca chega perto disso
TAMANHO_MAXIMO_PARTE = 200 * 1024 * 1024    # XML descompactado de uma parte do .xlsx
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}


class ErroPlanilha(ValueError):  # noqa: N818 - nome em português
    """Planilha que não pôde ser lida (formato, codificação ou arquivo danificado)."""


def ler(caminho: str | Path) -> list[list[str]]:
    caminho = Path(caminho)
    try:
        tamanho = caminho.stat().st_size
    except OSError as erro:
        raise ErroPlanilha(f"não foi possível abrir o arquivo: {erro}") from erro
    if tamanho > TAMANHO_MAXIMO_ARQUIVO:
        raise ErroPlanilha(f"arquivo grande demais para importar ({tamanho:,} bytes; "
                           f"máximo {TAMANHO_MAXIMO_ARQUIVO:,})")
    extensao = caminho.suffix.lower()
    if extensao == ".xls":
        raise ErroPlanilha("formato .xls (Excel 97-2003) não é suportado: salve como .xlsx "
                           "ou .csv")
    if extensao == ".xlsx":
        return _ler_xlsx(caminho)
    return _ler_csv(caminho)


# ------------------------------------------------------------------------ CSV
def _decodificar(dados: bytes) -> str:
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise ErroPlanilha("codificação do arquivo não reconhecida")


def _ler_csv(caminho: Path) -> list[list[str]]:
    try:
        texto = _decodificar(caminho.read_bytes())
    except OSError as erro:
        raise ErroPlanilha(f"não foi possível abrir o arquivo: {erro}") from erro
    amostra = texto[:4096]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
        separador = dialeto.delimiter
    except csv.Error:
        separador = ";" if amostra.count(";") >= amostra.count(",") else ","
    linhas = []
    for linha in csv.reader(io.StringIO(texto), delimiter=separador):
        if any(celula.strip() for celula in linha):
            linhas.append([celula.strip() for celula in linha])
        if len(linhas) > LIMITE_LINHAS:
            break
    return linhas


# ------------------------------------------------------------------------ XLSX
def _coluna(referencia: str) -> int:
    letras = re.match(r"[A-Z]+", referencia.upper())
    numero = 0
    for letra in letras.group(0) if letras else "A":
        numero = numero * 26 + ord(letra) - 64
    return numero - 1


def _numero(texto: str) -> str:
    """'123.0' -> '123'; '1.5E+3' -> '1500'; outros ficam como estão."""
    try:
        valor = float(texto)
    except ValueError:
        return texto
    return str(int(valor)) if valor.is_integer() else texto


def _xml(arquivo: zipfile.ZipFile, nome: str) -> ElementTree.Element:
    """Lê uma parte do .xlsx com teto de tamanho descompactado e sem DTD (entidades)."""
    info = arquivo.getinfo(nome)
    if info.file_size > TAMANHO_MAXIMO_PARTE:
        raise ErroPlanilha(f"parte {nome} grande demais ({info.file_size:,} bytes descompactada)")
    with arquivo.open(info) as entrada:  # o tamanho declarado pode mentir: lê com limite
        dados = entrada.read(TAMANHO_MAXIMO_PARTE + 1)
    if len(dados) > TAMANHO_MAXIMO_PARTE:
        raise ErroPlanilha(f"parte {nome} grande demais (descompactada)")
    if b"<!DOCTYPE" in dados[:4096].upper():  # o Excel nunca grava DTD; evita entidades
        raise ErroPlanilha(f"parte {nome} com DTD não é aceita")
    return ElementTree.fromstring(dados)


def _primeira_aba(arquivo: zipfile.ZipFile) -> str:
    livro = _xml(arquivo, "xl/workbook.xml")
    aba = livro.find("m:sheets/m:sheet", _NS)
    if aba is None:
        raise ErroPlanilha("a planilha não tem abas")
    rid = aba.get(f"{{{_NS['r']}}}id")
    relacoes = _xml(arquivo, "xl/_rels/workbook.xml.rels")
    for relacao in relacoes.findall("rel:Relationship", _NS):
        if relacao.get("Id") == rid:
            alvo = relacao.get("Target", "").lstrip("/")
            return alvo if alvo.startswith("xl/") else f"xl/{alvo}"
    return "xl/worksheets/sheet1.xml"


def _ler_xlsx(caminho: Path) -> list[list[str]]:
    try:
        with zipfile.ZipFile(caminho) as arquivo:
            compartilhados = []
            if "xl/sharedStrings.xml" in arquivo.namelist():
                raiz = _xml(arquivo, "xl/sharedStrings.xml")
                compartilhados = ["".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t"))
                                  for si in raiz.findall("m:si", _NS)]
            aba = _xml(arquivo, _primeira_aba(arquivo))
    except (OSError, zipfile.BadZipFile, KeyError, ElementTree.ParseError) as erro:
        raise ErroPlanilha(f"arquivo Excel inválido ou danificado: {erro}") from erro
    linhas = []
    for linha in aba.iterfind("m:sheetData/m:row", _NS):
        celulas: dict[int, str] = {}
        for posicao, celula in enumerate(linha.findall("m:c", _NS)):
            tipo, valor = celula.get("t", "n"), celula.find("m:v", _NS)
            if tipo == "s" and valor is not None and (valor.text or "").isdigit():
                indice = int(valor.text)
                texto = compartilhados[indice] if indice < len(compartilhados) else ""
            elif tipo == "inlineStr":
                texto = "".join(t.text or "" for t in celula.iter(f"{{{_NS['m']}}}t"))
            elif valor is None:
                texto = ""
            elif tipo in ("str", "b", "e"):
                texto = valor.text or ""
            else:
                texto = _numero(valor.text or "")
            coluna = _coluna(celula.get("r", "")) if celula.get("r") else posicao
            celulas[coluna] = texto.strip()
        if any(celulas.values()):
            largura = max(celulas) + 1
            linhas.append([celulas.get(n, "") for n in range(largura)])
        if len(linhas) > LIMITE_LINHAS:
            break
    return linhas
