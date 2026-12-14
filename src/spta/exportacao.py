"""=================================================================================================
 *  SPTA | exportacao — exporta o histórico para CSV (Excel pt-BR) ou XLSX, sem dependências
 *  CSV   → UTF-8 com BOM, separador ";" (abre direto no Excel em português)
 *  XLSX  → planilhas "Execuções" e "Arquivos", gerado com zipfile (Office Open XML mínimo)
 *  Segurança → celula_segura: texto que começa com = + - @ tab CR (ou as versões de largura
 *              total ＝ ＋ － ＠, mesmo após espaços) recebe ' na frente (evita fórmula/DDE no
 *              Excel); usada também pelos outros CSVs do SPTA. Só "-" ou "+" sozinhos ficam;
 *              grava num arquivo temporário e só troca no final (nunca deixa arquivo pela metade)
 *  ============================================================================================ """
from __future__ import annotations

import csv
import os
import tempfile
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from spta import eventos, historico

SEPARADOR_CSV = ";"
FORMATO_DATA = "%d/%m/%Y %H:%M:%S"
_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r", "\uff1d", "\uff0b", "\uff0d", "\uff20")
_SINAIS_SOZINHOS = ("-", "+")  # ex.: layout "-" (não reconhecido) não é fórmula
Valor = str | int | float | Decimal | None  # Decimal vira número exato no XLSX


@dataclass
class Planilha:
    nome: str
    cabecalho: list[str]
    linhas: list[list[Valor]]


CABECALHO_EXECUCOES = ["ID", "Processo", "Tipo", "Início", "Término", "Usuário", "Estação", "Banco",
                       "Situação", "Itens", "Processados", "Copiados", "Ignorados", "Erros",
                       "Bloqueados", "Com aviso", "Duplicados", "Desfeitos", "Desfaz a execução",
                       "Pastas", "Nomenclatura", "Versão"]
CABECALHO_ARQUIVOS = ["ID da execução", "Data/hora", "Banco", "Arquivo original",
                      "Caminho original", "Nome final", "Caminho final", "Layout", "Agência",
                      "Conta", "Status", "Ação", "Avisos", "Erro", "Duplicado", "Desfeito em",
                      "SHA-256", "Tamanho (bytes)", "Empresa", "Contrato", "Medição",
                      "Nota fiscal"]


def celula_segura(valor: Valor) -> Valor:
    """Texto que o Excel/LibreOffice leria como fórmula recebe ' na frente. Números (int,
    float, Decimal) passam como estão: use isto só em colunas de TEXTO."""
    if not isinstance(valor, str) or valor in _SINAIS_SOZINHOS:
        return valor
    if valor.startswith(_INICIO_DE_FORMULA) or valor.lstrip(" ").startswith(_INICIO_DE_FORMULA):
        return "'" + valor
    return valor


_texto_seguro = celula_segura  # nome antigo (uso interno)


def _linha_execucao(e: historico.Execucao) -> list[Valor]:
    return [e.id, e.rotulo_processo, e.rotulo_tipo, e.iniciada_em.strftime(FORMATO_DATA),
            e.concluida_em.strftime(FORMATO_DATA) if e.concluida_em else "", e.usuario,
            e.estacao, e.banco_nome, e.rotulo_situacao, e.total, e.processados, e.copiados,
            e.ignorados, e.erros, e.bloqueados, e.com_aviso, e.duplicados, e.desfeitos,
            e.execucao_origem, " | ".join(e.raizes), e.regra_nomenclatura, e.versao_app]


def _linha_arquivo(r: historico.RegistroArquivo) -> list[Valor]:
    return [r.execucao_id, r.processado_em.strftime(FORMATO_DATA) if r.processado_em else "",
            r.banco_nome, r.nome_original, r.caminho_original, r.nome_final, r.caminho_final,
            r.layout, r.agencia, r.conta, r.rotulo_status, r.acao, " | ".join(r.avisos), r.erro,
            "sim" if r.duplicado else "", r.desfeito_em or "", r.hash_sha256, r.tamanho,
            r.empresa, r.contrato, r.medicao, r.nota_fiscal]


def planilhas_do_historico(filtro: historico.FiltroHistorico) -> list[Planilha]:
    """Todas as execuções que atendem ao filtro (não só a página) e seus arquivos."""
    execucoes: list[historico.Execucao] = []
    pagina = 0
    while True:
        lote, total = historico.buscar_execucoes(filtro, pagina, 500)
        execucoes += lote
        pagina += 1
        if not lote or len(execucoes) >= total:
            break
    arquivos = [_linha_arquivo(r) for e in execucoes for r in historico.arquivos_da_execucao(e.id)]
    return [Planilha("Execuções", CABECALHO_EXECUCOES, [_linha_execucao(e) for e in execucoes]),
            Planilha("Arquivos", CABECALHO_ARQUIVOS, arquivos)]


# =========================================================================== gravação
def _gravar_atomico(destino: Path, escrever) -> None:
    destino = Path(destino)
    descritor, temporario = tempfile.mkstemp(prefix=".spta_exportando_", dir=destino.parent)
    os.close(descritor)
    try:
        escrever(Path(temporario))
        os.replace(temporario, destino)  # o usuário já confirmou a substituição no diálogo
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def gravar_csv(destino: Path, planilha: Planilha) -> None:
    def escrever(caminho: Path) -> None:
        with open(caminho, "w", encoding="utf-8-sig", newline="") as saida:
            escritor = csv.writer(saida, delimiter=SEPARADOR_CSV)
            escritor.writerow(planilha.cabecalho)
            escritor.writerows([_texto_seguro(v) for v in linha] for linha in planilha.linhas)
    _gravar_atomico(destino, escrever)


def _coluna(indice: int) -> str:
    letras = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _celula(ref: str, valor: Valor, estilo: int = 0) -> str:
    s = f' s="{estilo}"' if estilo else ""
    if valor is None or valor == "":
        return f'<c r="{ref}"{s}/>'
    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
        return f'<c r="{ref}"{s}><v>{valor}</v></c>'
    texto = escape(str(_texto_seguro(valor)))
    texto = "".join(c for c in texto if c in "\t\n\r" or ord(c) >= 32)  # XML não aceita controle
    return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{texto}</t></is></c>'


def _xml_planilha(planilha: Planilha) -> str:
    larguras = [max([len(str(t)) for t in [planilha.cabecalho[i]]
                     + [linha[i] for linha in planilha.linhas[:200]]] + [8])
                for i in range(len(planilha.cabecalho))]
    colunas = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{min(60, w + 2)}" '
                      f'customWidth="1"/>' for i, w in enumerate(larguras))
    linhas = ['<row r="1">' + "".join(_celula(f"{_coluna(i)}1", v, 1)
                                      for i, v in enumerate(planilha.cabecalho)) + "</row>"]
    for n, linha in enumerate(planilha.linhas, start=2):
        linhas.append(f'<row r="{n}">' + "".join(_celula(f"{_coluna(i)}{n}", v)
                                                 for i, v in enumerate(linha)) + "</row>")
    ultima = f"{_coluna(len(planilha.cabecalho) - 1)}{max(1, len(planilha.linhas) + 1)}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{colunas}</cols><sheetData>{"".join(linhas)}</sheetData>'
            f'<autoFilter ref="A1:{ultima}"/></worksheet>')


_TIPOS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
          'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
          'officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-'
          'officedocument.spreadsheetml.styles+xml"/>{planilhas}</Types>')
_RAIZ = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
         'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
_ESTILOS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
            '<cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>')


def gravar_xlsx(destino: Path, planilhas: Sequence[Planilha]) -> None:
    def escrever(caminho: Path) -> None:
        with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as pacote:
            pacote.writestr("[Content_Types].xml", _TIPOS.format(planilhas="".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/'
                f'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(planilhas) + 1))))
            pacote.writestr("_rels/.rels", _RAIZ)
            pacote.writestr("xl/workbook.xml", (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets>' + "".join(
                    f'<sheet name="{escape(p.nome[:31])}" sheetId="{i}" r:id="rId{i}"/>'
                    for i, p in enumerate(planilhas, start=1)) + '</sheets>'
                + ('<definedNames>' + "".join(
                    f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
                    f"'{escape(p.nome[:31])}'!$A$1:${_coluna(len(p.cabecalho) - 1)}$"
                    f"{max(1, len(p.linhas) + 1)}</definedName>"
                    for i, p in enumerate(planilhas)) + '</definedNames>')
                + '</workbook>'))
            pacote.writestr("xl/_rels/workbook.xml.rels", (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                'relationships">' + "".join(
                    f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/'
                    f'officeDocument/2006/relationships/worksheet" '
                    f'Target="worksheets/sheet{i}.xml"/>'
                    for i in range(1, len(planilhas) + 1))
                + f'<Relationship Id="rId{len(planilhas) + 1}" Type="http://schemas.'
                  f'openxmlformats.org/officeDocument/2006/relationships/styles" '
                  f'Target="styles.xml"/></Relationships>'))
            pacote.writestr("xl/styles.xml", _ESTILOS)
            for i, planilha in enumerate(planilhas, start=1):
                pacote.writestr(f"xl/worksheets/sheet{i}.xml", _xml_planilha(planilha))
    _gravar_atomico(destino, escrever)


def exportar_historico(destino: Path, filtro: historico.FiltroHistorico) -> tuple[int, int]:
    """Grava CSV (só os arquivos, com os dados da execução) ou XLSX (duas planilhas).
    Retorna (execuções, arquivos) exportados."""
    destino = Path(destino)
    execucoes, arquivos = planilhas_do_historico(filtro)
    if destino.suffix.lower() == ".csv":
        gravar_csv(destino, arquivos)
    else:
        gravar_xlsx(destino, [execucoes, arquivos])
    eventos.registrar(eventos.INFO, eventos.EXPORTACAO,
                      f"{len(execucoes.linhas)} execução(ões), {len(arquivos.linhas)} arquivo(s)",
                      arquivo=str(destino), acao="exportar", resultado="ok")
    return len(execucoes.linhas), len(arquivos.linhas)
