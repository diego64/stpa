"""=================================================================================================
 *  SPTA | app — ponto de entrada da aplicação
 *  Sem argumentos                    → abre a interface gráfica (Tkinter)
 *  --cli CAMINHO... [--subpastas]    → simula pela linha de comando (pastas e/ou arquivos)
 *  --executar                        → com --cli, aplica o plano de verdade
 *  --banco bb|itau                   → modelo de arquivo do banco (padrão: bb)
 *  --json                            → com --cli, saída em JSON (integrações e testes)
 *  --pendencias [--dias N]           → extratos faltando nos últimos N dias úteis
 *                                      (--banco só filtra se for informado)
 *  --resumo [--horas N] [--enviar]   → resumo do período; --enviar manda por e-mail/Teams
 *  --arquivar PASTA [--manter-meses N] [--executar] → meses antigos em zip (reversível)
 *  --contas [--json]                 → cadastro de contas (apelido, empresa, CNPJ)
 *  Valores                           → --importar-valores, --saldos, --relatorio-saldos,
 *                                      --exportar-ofx, --exportar-csv, --buscar
 *                                      (filtros: --de, --ate, --banco, --conta)
 *  ============================================================================================ """
from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path

from spta import __version__
from spta.bancos import BANCO_PADRAO, BANCOS, banco_por_codigo


def _criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="SPTA",
        description="Padroniza extratos bancários por mês, dia e conta.",
    )
    parser.add_argument("--banco", choices=[b.codigo for b in BANCOS],
                        default=None,  # None = padrão (bb) no --cli; todos no --pendencias
                        help=f"modelo de arquivo do banco (padrão: {BANCO_PADRAO.codigo})")
    parser.add_argument("--cli", metavar="CAMINHO", type=Path, nargs="+",
                        help="processa pastas e/ou arquivos pela linha de comando (sem janela)")
    parser.add_argument("--executar", action="store_true",
                        help="move os arquivos; sem esta opção apenas simula")
    parser.add_argument("--subpastas", action="store_true",
                        help="inclui os arquivos das subpastas")
    parser.add_argument("--json", action="store_true",
                        help="com --cli ou --pendencias, imprime o resultado como JSON")
    parser.add_argument("--pendencias", action="store_true",
                        help="mostra os extratos faltando nos últimos dias úteis (sem janela)")
    parser.add_argument("--dias", type=int, default=5, metavar="N",
                        help="com --pendencias, quantos dias úteis conferir (padrão: 5)")
    parser.add_argument("--arquivar", metavar="PASTA", type=Path,
                        help="guarda as pastas MM.AAAA antigas em zip (com --executar)")
    parser.add_argument("--manter-meses", type=int, default=3, metavar="N",
                        help="meses mais recentes que não são arquivados (padrão 3)")
    parser.add_argument("--contas", action="store_true",
                        help="lista o cadastro de contas (apelido, empresa, CNPJ)")
    parser.add_argument("--resumo", action="store_true",
                        help="mostra o resumo das últimas horas (processamentos, erros, "
                             "extratos faltando)")
    parser.add_argument("--horas", type=int, default=24, metavar="N",
                        help="com --resumo, o período em horas (padrão: 24)")
    parser.add_argument("--enviar", action="store_true",
                        help="com --resumo, envia por e-mail/Teams (notificacao.json)")
    valores = parser.add_argument_group("valores dos extratos (saldos e lançamentos)")
    valores.add_argument("--importar-valores", metavar="PASTA", type=Path,
                         help="lê extratos já organizados e grava saldos/lançamentos")
    valores.add_argument("--saldos", action="store_true",
                         help="confere se o saldo de cada dia emenda com o do dia anterior")
    valores.add_argument("--relatorio-saldos", metavar="ARQUIVO.xlsx", type=Path,
                         help="relatório de saldos, lançamentos e divergências em XLSX")
    valores.add_argument("--exportar-ofx", metavar="PASTA", type=Path,
                         help="um arquivo OFX por conta, para ERP/sistema contábil")
    valores.add_argument("--exportar-csv", metavar="ARQUIVO.csv", type=Path,
                         help="todos os lançamentos em CSV")
    valores.add_argument("--buscar", metavar="TEXTO_OU_VALOR",
                         help='procura lançamentos pela descrição/documento ou pelo valor')
    valores.add_argument("--de", type=_data, metavar="DD/MM/AAAA", help="início do período")
    valores.add_argument("--ate", type=_data, metavar="DD/MM/AAAA", help="fim do período")
    valores.add_argument("--conta", metavar="NUMERO", help="só esta conta (ex.: 7001-0)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _data(texto: str) -> date:
    """DD/MM/AAAA ou AAAA-MM-DD."""
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"data inválida: {texto!r} (use DD/MM/AAAA)")


def _comandos_de_valores(argumentos: argparse.Namespace) -> tuple[int] | None:
    """Executa o comando de valores pedido; None se nenhum foi pedido."""
    from spta.interface import cli
    from spta.relatorios import Periodo

    periodo = Periodo(argumentos.de, argumentos.ate)
    banco, conta = argumentos.banco, argumentos.conta
    if argumentos.importar_valores:
        return (cli.importar_valores(argumentos.importar_valores,
                                     banco_por_codigo(banco or BANCO_PADRAO.codigo)),)
    if argumentos.saldos:
        return (cli.conferir_saldos(periodo, banco, argumentos.json),)
    for tipo, destino in (("xlsx", argumentos.relatorio_saldos),
                          ("ofx", argumentos.exportar_ofx), ("csv", argumentos.exportar_csv)):
        if destino:
            return (cli.exportar(tipo, destino, periodo, banco, conta),)
    if argumentos.buscar:
        return (cli.buscar_lancamentos(argumentos.buscar, periodo, banco, conta,
                                       argumentos.json),)
    return None


def main(argv: list[str] | None = None) -> int:
    argumentos = _criar_parser().parse_args(argv)
    if argumentos.pendencias:
        from spta.interface.cli import mostrar_pendencias

        return mostrar_pendencias(argumentos.dias, argumentos.banco, argumentos.json)
    if argumentos.arquivar:
        from spta.interface.cli import arquivar

        return arquivar(argumentos.arquivar, argumentos.manter_meses, argumentos.executar)
    if argumentos.contas:
        from spta.interface.cli import listar_contas

        return listar_contas(argumentos.json)
    if argumentos.resumo:
        from spta.interface.cli import mostrar_resumo

        return mostrar_resumo(argumentos.horas, argumentos.enviar)
    if codigo := _comandos_de_valores(argumentos):
        return codigo[0]
    if argumentos.cli is None:
        from spta.interface.gui import iniciar_gui

        iniciar_gui()
        return 0

    from spta.interface.cli import executar_cli

    return executar_cli(argumentos.cli, executar=argumentos.executar,
                        incluir_subpastas=argumentos.subpastas,
                        banco=banco_por_codigo(argumentos.banco or BANCO_PADRAO.codigo),
                        formato_json=argumentos.json)
