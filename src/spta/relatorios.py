"""=================================================================================================
 *  SPTA | relatorios — relatório de saldos (XLSX) e exportação de lançamentos (OFX e CSV)
 *  XLSX → abas Saldos (por conta e dia, com créditos, débitos e conferência), Lançamentos e
 *         Divergências (saldo que não emenda com o dia anterior)
 *  OFX  → um arquivo por conta (OFX 1.02, padrão aceito pelos ERPs e sistemas contábeis)
 *  CSV  → todos os lançamentos (separador ;, vírgula decimal, utf-8 com BOM para o Excel)
 *  Obs: os dados vêm do banco local (spta.valores); nenhum extrato é alterado. Arquivos novos.
 *  ============================================================================================ """
from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from spta import valores
from spta.bancos import banco_por_codigo
from spta.exportacao import Planilha, celula_segura, gravar_xlsx

LIMITE_EXPORTACAO = 1_000_000


@dataclass(frozen=True)
class Periodo:
    desde: date | None = None
    ate: date | None = None

    def __str__(self) -> str:
        inicio = f"{self.desde:%d/%m/%Y}" if self.desde else "início"
        fim = f"{self.ate:%d/%m/%Y}" if self.ate else "hoje"
        return f"{inicio} a {fim}"


def _lancamentos(periodo: Periodo, banco: str | None,
                 conta: str | None = None) -> list[valores.RegistroLancamento]:
    registros = valores.consultar_lancamentos(desde=periodo.desde, ate=periodo.ate, banco=banco,
                                              conta=conta, limite=LIMITE_EXPORTACAO)
    return sorted(registros, key=lambda r: (r.banco, r.conta, r.data, r.id))


# =========================================================================== XLSX
def planilhas_de_saldos(periodo: Periodo, banco: str | None = None) -> list[Planilha]:
    saldos = valores.consultar_saldos(periodo.desde, periodo.ate, banco)
    lancamentos = _lancamentos(periodo, banco)
    totais: dict[tuple[str, str, date], list[Decimal]] = defaultdict(
        lambda: [Decimal(0), Decimal(0), 0])
    for lanc in lancamentos:
        total = totais[(lanc.banco, lanc.conta, lanc.data)]
        total[0 if lanc.valor >= 0 else 1] += lanc.valor
        total[2] += 1

    linhas_saldo = []
    for s in saldos:
        creditos, debitos, quantidade = totais[(s.banco, s.conta, s.data)]
        confere = ("" if s.saldo_anterior is None or s.saldo_final is None else
                   "OK" if s.saldo_anterior + creditos + debitos == s.saldo_final else "NÃO FECHA")
        linhas_saldo.append([s.banco, s.agencia, s.conta, f"{s.data:%d/%m/%Y}", s.saldo_anterior,
                             creditos, debitos, s.saldo_final, quantidade, confere, s.caminho])
    linhas_lanc = [[r.banco, r.agencia, r.conta, f"{r.data:%d/%m/%Y}", r.valor,
                    "C" if r.valor >= 0 else "D", r.descricao, r.documento]
                   for r in lancamentos]
    linhas_div = [[d.banco, d.conta, f"{d.dia_anterior:%d/%m/%Y}", d.saldo_final_anterior,
                   f"{d.dia:%d/%m/%Y}", d.saldo_anterior, d.diferenca]
                  for d in valores.conferir_continuidade(periodo.desde, periodo.ate, banco)]
    return [
        Planilha("Saldos", ["Banco", "Agência", "Conta", "Data", "Saldo anterior", "Créditos",
                            "Débitos", "Saldo final", "Lançamentos", "Confere", "Arquivo"],
                 linhas_saldo),
        Planilha("Lançamentos", ["Banco", "Agência", "Conta", "Data", "Valor", "D/C",
                                 "Descrição", "Documento"], linhas_lanc),
        Planilha("Divergências", ["Banco", "Conta", "Dia anterior", "Saldo final anterior",
                                  "Dia", "Saldo anterior", "Diferença"], linhas_div),
    ]


def exportar_saldos_xlsx(destino: Path, periodo: Periodo, banco: str | None = None) -> int:
    """Grava o XLSX e devolve quantas linhas de saldo foram exportadas."""
    planilhas = planilhas_de_saldos(periodo, banco)
    destino.parent.mkdir(parents=True, exist_ok=True)
    gravar_xlsx(destino, planilhas)
    return len(planilhas[0].linhas)


# =========================================================================== OFX
def _ofx_data(dia: date) -> str:
    return f"{dia:%Y%m%d}120000[-3:BRT]"


def _ofx_texto(texto: str, tamanho: int = 255) -> str:
    """Texto seguro para OFX 1.02 (SGML, cp1252): sem < > & e sem quebra de linha."""
    limpo = " ".join(texto.split())[:tamanho]
    return escape(limpo).encode("cp1252", errors="replace").decode("cp1252")


def ofx_da_conta(banco: str, agencia: str, conta: str,
                 lancamentos: Sequence[valores.RegistroLancamento],
                 saldo_final: Decimal | None, dia_saldo: date | None,
                 periodo: Periodo) -> str:
    datas = [r.data for r in lancamentos]
    inicio = periodo.desde or (min(datas) if datas else dia_saldo or date.today())
    fim = periodo.ate or (max(datas) if datas else dia_saldo or date.today())
    try:
        compe = banco_por_codigo(banco).compe
    except KeyError:
        compe = banco
    transacoes = "".join(
        f"<STMTTRN><TRNTYPE>{'CREDIT' if r.valor >= 0 else 'DEBIT'}"
        f"<DTPOSTED>{_ofx_data(r.data)}<TRNAMT>{r.valor}<FITID>SPTA{r.id}"
        + (f"<CHECKNUM>{_ofx_texto(r.documento, 32)}" if r.documento else "")
        + f"<MEMO>{_ofx_texto(r.descricao) or '-'}</STMTTRN>\n"
        for r in lancamentos)
    saldo = (f"<LEDGERBAL><BALAMT>{saldo_final}<DTASOF>{_ofx_data(dia_saldo or fim)}"
             f"</LEDGERBAL>\n" if saldo_final is not None else "")
    return (
        "OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\nSECURITY:NONE\nENCODING:USASCII\n"
        "CHARSET:1252\nCOMPRESSION:NONE\nOLDFILEUID:NONE\nNEWFILEUID:NONE\n\n"
        "<OFX>\n<SIGNONMSGSRSV1><SONRS><STATUS><CODE>0<SEVERITY>INFO</STATUS>"
        f"<DTSERVER>{datetime.now():%Y%m%d%H%M%S}[-3:BRT]<LANGUAGE>POR</SONRS>"
        "</SIGNONMSGSRSV1>\n<BANKMSGSRSV1><STMTTRNRS><TRNUID>1<STATUS><CODE>0"
        "<SEVERITY>INFO</STATUS>\n<STMTRS><CURDEF>BRL\n"
        f"<BANKACCTFROM><BANKID>{compe}<BRANCHID>{agencia}<ACCTID>{conta}"
        "<ACCTTYPE>CHECKING</BANKACCTFROM>\n"
        f"<BANKTRANLIST><DTSTART>{_ofx_data(inicio)}<DTEND>{_ofx_data(fim)}\n"
        f"{transacoes}</BANKTRANLIST>\n{saldo}</STMTRS></STMTTRNRS></BANKMSGSRSV1>\n</OFX>\n")


def exportar_ofx(pasta: Path, periodo: Periodo, banco: str | None = None,
                 conta: str | None = None) -> list[Path]:
    """Um OFX por conta com lançamentos ou saldo no período: <banco>_<conta>_<de>_<ate>.ofx."""
    pasta.mkdir(parents=True, exist_ok=True)
    por_conta: dict[tuple[str, str], list[valores.RegistroLancamento]] = defaultdict(list)
    agencias: dict[tuple[str, str], str] = {}
    for r in _lancamentos(periodo, banco, conta):
        por_conta[(r.banco, r.conta)].append(r)
        agencias[(r.banco, r.conta)] = r.agencia
    ultimos_saldos: dict[tuple[str, str], valores.RegistroSaldo] = {}
    for s in valores.consultar_saldos(periodo.desde, periodo.ate, banco, conta):
        ultimos_saldos[(s.banco, s.conta)] = s  # em ordem de data: fica o último
        agencias.setdefault((s.banco, s.conta), s.agencia)
    gerados = []
    for chave in sorted(set(por_conta) | set(ultimos_saldos)):
        banco_conta, numero = chave
        saldo = ultimos_saldos.get(chave)
        texto = ofx_da_conta(banco_conta, agencias.get(chave, ""), numero, por_conta[chave],
                             saldo.saldo_final if saldo else None, saldo.data if saldo else None,
                             periodo)
        datas = [r.data for r in por_conta[chave]] + ([saldo.data] if saldo else [])
        nome = (f"{banco_conta}_{numero}_{min(datas):%Y%m%d}_{max(datas):%Y%m%d}.ofx")
        destino = pasta / nome
        destino.write_bytes(texto.encode("cp1252", errors="replace"))
        gerados.append(destino)
    return gerados


# =========================================================================== CSV
def exportar_lancamentos_csv(destino: Path, periodo: Periodo, banco: str | None = None,
                             conta: str | None = None) -> int:
    registros = _lancamentos(periodo, banco, conta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(["Banco", "Agência", "Conta", "Data", "Valor", "D/C", "Descrição",
                           "Documento"])
        for r in registros:
            escritor.writerow([r.banco, r.agencia, r.conta, f"{r.data:%d/%m/%Y}",
                               f"{r.valor:.2f}".replace(".", ","), "C" if r.valor >= 0 else "D",
                               celula_segura(r.descricao), celula_segura(r.documento)])
    return len(registros)
