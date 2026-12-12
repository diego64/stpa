"""=================================================================================================
 *  SPTA | interface/cli — linha de comando
 *  SPTA.exe --cli <pasta ou arquivo> [...] [--subpastas] → mostra o plano (simulação)
 *  Com --executar                                        → aplica o plano e grava o log
 *  --banco itau                                          → usa o modelo de outro banco (bb)
 *  --json                                                → o plano (e a execução) como JSON
 *  SPTA.exe --pendencias [--dias 5] [--banco bb]          → extratos faltando (dias úteis)
 *  SPTA.exe --resumo [--horas 24] [--enviar]             → resumo do dia; envia por e-mail/Teams
 *  SPTA.exe --contas [--json]                            → cadastro de contas
 *  SPTA.exe --arquivar PASTA [--manter-meses 3] [--executar] → meses antigos em zip
 *  Valores (--de/--ate/--banco/--conta filtram):
 *      --importar-valores PASTA  → grava saldos/lançamentos de extratos já organizados
 *      --saldos                  → confere se os saldos emendam dia a dia
 *      --relatorio-saldos ARQ.xlsx | --exportar-ofx PASTA | --exportar-csv ARQ.csv
 *      --buscar "texto ou valor" → procura lançamentos (ex.: "PIX", "1.234,56")
 *  Obs: sem nenhum item pronto, --executar não grava log nem histórico (uso agendado).
 *       Caminho indisponível (ex.: unidade G: do Google Drive fechada) vira evento de ERRO.
 *  ============================================================================================ """
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from spta import eventos, pendencias, servico
from spta.bancos import BANCO_PADRAO, Banco
from spta.dominio import ItemPlano
from spta.planejador import caminhos_inexistentes

CODIGO_SUCESSO, CODIGO_FALHA_ENVIO, CODIGO_CAMINHO_INVALIDO = 0, 1, 2


def formatar_linha(item: ItemPlano, raiz: Path) -> str:
    destino = item.destino.relative_to(raiz) if item.destino else "-"
    avisos = " | ".join(item.avisos)
    return f"[{item.descricao_status}] {item.origem.name} -> {destino} ({item.layout}) {avisos}"


def motivo_caminho_invalido(caminho: Path) -> str:
    """Distingue unidade inteira indisponível (Google Drive fechado, usuário deslogado, rede
    fora) de pasta que não existe numa unidade que está lá."""
    unidade = Path(caminho).anchor
    if unidade and not os.path.exists(unidade):
        return (f"Unidade {unidade.rstrip(chr(92))} indisponível: {caminho} (Google Drive/OneDrive "
                f"fechado, usuário deslogado ou rede fora do ar)")
    return f"Pasta ou arquivo não encontrado: {caminho}"


def item_para_dict(item: ItemPlano, raiz: Path) -> dict:
    """O item como dados (saída --json): mesmos campos que o texto, sem formatação."""
    return {
        "origem": str(item.origem),
        "destino": str(item.destino.relative_to(raiz)) if item.destino else None,
        "status": item.status.name,
        "detalhe": item.detalhe,
        "layout": item.layout,
        "conta": ({"agencia": item.conta.agencia, "numero": item.conta.numero}
                  if item.conta else None),
        "data_referencia": item.data_referencia.isoformat() if item.data_referencia else None,
        "sha256": item.hash_sha256,
        "duplicidade": item.duplicidade,
        "validacao": item.validacao,
        "avisos": list(item.avisos),
    }


def mostrar_pendencias(dias: int = pendencias.DIAS_CONFERIDOS, banco: str | None = None,
                       formato_json: bool = False) -> int:
    """Confere os extratos faltando, registra o evento e mostra o resultado."""
    resultado = pendencias.verificar(dias=dias, banco=banco)
    pendencias.registrar_evento(resultado)
    if formato_json:
        print(json.dumps({
            "dias_conferidos": [d.isoformat() for d in resultado.dias_conferidos],
            "contas_esperadas": resultado.contas_esperadas,
            "pendencias": [{"dia": p.dia.isoformat(), "banco": p.conta.banco,
                            "conta": p.conta.numero} for p in resultado.pendencias],
        }, ensure_ascii=False, indent=1))
        return CODIGO_SUCESSO
    print(resultado.resumo)
    for pendencia in resultado.pendencias:
        print(f"  {pendencia}")
    return CODIGO_SUCESSO


def mostrar_resumo(horas: int = 24, enviar: bool = False) -> int:
    """Mostra o resumo das últimas ``horas``; com ``enviar``, manda pelos canais configurados
    (notificacao.json). Falha de envio vira evento e código 1, sem exceção."""
    from spta import notificacao

    resumo = notificacao.montar_resumo(horas)
    print(resumo.assunto)
    print(resumo.texto)
    if not enviar:
        return CODIGO_SUCESSO
    if notificacao.carregar_config() is None:
        print(f"\nNada enviado: crie {notificacao.caminho_config()} (veja o README).")
        return CODIGO_SUCESSO
    resultados = notificacao.enviar(resumo)
    if not resultados:
        print("\nNada enviado: sem novidade (enviar_sem_novidade = false) ou sem canal.")
    for resultado in resultados:
        print(("OK: " if resultado.ok else "FALHA: ") + resultado.mensagem)
    return CODIGO_SUCESSO if all(r.ok for r in resultados) else CODIGO_FALHA_ENVIO


def listar_contas(formato_json: bool = False) -> int:
    """Cadastro de contas e as contas já vistas nos extratos ainda sem cadastro."""
    from spta import cadastro

    contas, sem_cadastro = cadastro.listar(), cadastro.contas_conhecidas()
    if formato_json:
        print(json.dumps({
            "cadastradas": [{"banco": c.banco, "agencia": c.agencia, "conta": c.conta,
                             "apelido": c.apelido, "empresa": c.empresa, "cnpj": c.cnpj}
                            for c in contas],
            "sem_cadastro": [{"banco": b, "agencia": a, "conta": n} for b, a, n in sem_cadastro],
        }, ensure_ascii=False, indent=1))
        return CODIGO_SUCESSO
    print(f"{len(contas)} conta(s) cadastrada(s)")
    for conta in contas:
        print(f"  {conta.banco:5} {conta.conta:>10}  {conta.apelido:20} {conta.empresa:30} "
              f"{conta.cnpj_formatado}")
    if sem_cadastro:
        print(f"{len(sem_cadastro)} conta(s) vista(s) nos extratos sem cadastro:")
        for banco, agencia, numero in sem_cadastro:
            print(f"  {banco:5} {numero:>10}  agência {agencia or '-'}")
    return CODIGO_SUCESSO


def arquivar(raiz: Path, manter_meses: int, executar: bool = False) -> int:
    """Sem ``executar`` só lista os meses que seriam arquivados."""
    from spta import arquivamento

    if not raiz.is_dir():
        mensagem = motivo_caminho_invalido(raiz)
        print(mensagem, file=sys.stderr)
        return CODIGO_CAMINHO_INVALIDO
    try:
        meses = arquivamento.meses_arquivaveis(raiz, manter_meses)
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return CODIGO_CAMINHO_INVALIDO
    if not meses:
        print(f"Nada a arquivar em {raiz} (mantendo os últimos {manter_meses} meses).")
        return CODIGO_SUCESSO
    if not executar:
        print(f"Seriam arquivados ({len(meses)}): " + ", ".join(p.name for p in meses))
        print("Use --executar para arquivar.")
        return CODIGO_SUCESSO
    resultados = arquivamento.arquivar_antigos(raiz, manter_meses)
    for r in resultados:
        print(f"{r.zip.name}: {r.arquivos} arquivo(s), {r.bytes_originais:,} → "
              f"{r.bytes_zip:,} bytes ({r.economia:.0%} menor)  histórico {r.execucao_id}"
              + (f"  ATENÇÃO: {len(r.mantidos)} mantido(s) na pasta" if r.mantidos else ""))
    falharam = len(meses) - len(resultados)
    if falharam:
        print(f"{falharam} mês(es) não arquivado(s): veja Logs → Eventos.", file=sys.stderr)
    return CODIGO_SUCESSO if not falharam else CODIGO_FALHA_ENVIO


# =========================================================================== valores
def interpretar_valor(texto: str):
    """'1.234,56' | '65,62' | '65.62' → Decimal; None se não for um valor."""
    from decimal import Decimal, InvalidOperation

    limpo = texto.strip().replace("R$", "").replace(" ", "")
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return Decimal(limpo) if limpo and limpo[-1].isdigit() else None
    except InvalidOperation:
        return None


def importar_valores(pasta: Path, banco: Banco) -> int:
    from spta import valores

    if not pasta.is_dir():
        print(f"Pasta não encontrada: {pasta}", file=sys.stderr)
        return CODIGO_CAMINHO_INVALIDO
    resultado = valores.importar_pasta(pasta, banco)
    mensagem = (f"{resultado.arquivos_lidos} arquivo(s) lido(s), {resultado.reconhecidos} "
                f"extrato(s) {banco.sigla}, {resultado.contas_gravadas} conta(s) com valores "
                f"gravados de {pasta}")
    eventos.registrar(eventos.INFO, eventos.VALORES_IMPORTADOS, mensagem,
                      acao="importar valores")
    print(mensagem)
    return CODIGO_SUCESSO


def conferir_saldos(periodo, banco: str | None = None, formato_json: bool = False) -> int:
    from spta import valores

    divergencias = valores.conferir_continuidade(periodo.desde, periodo.ate, banco)
    resumo = (f"{len(divergencias)} divergência(s) de saldo ({periodo})" if divergencias
              else f"saldos conferidos: todos emendam ({periodo})")
    eventos.registrar(eventos.WARNING if divergencias else eventos.INFO,
                      eventos.SALDO_DIVERGENTE,
                      resumo + "".join(f"; {d}" for d in divergencias[:20]),
                      acao="conferir saldos",
                      resultado="divergente" if divergencias else "ok")
    if formato_json:
        print(json.dumps([{"banco": d.banco, "conta": d.conta,
                           "dia_anterior": d.dia_anterior.isoformat(),
                           "saldo_final_anterior": str(d.saldo_final_anterior),
                           "dia": d.dia.isoformat(), "saldo_anterior": str(d.saldo_anterior)}
                          for d in divergencias], ensure_ascii=False, indent=1))
    else:
        print(resumo)
        for divergencia in divergencias:
            print(f"  {divergencia}")
    return CODIGO_SUCESSO


def exportar(tipo: str, destino: Path, periodo, banco: str | None = None,
             conta: str | None = None) -> int:
    """tipo: 'xlsx' (relatório de saldos), 'ofx' (um por conta, numa pasta) ou 'csv'."""
    from spta import relatorios

    try:
        if tipo == "xlsx":
            linhas = relatorios.exportar_saldos_xlsx(destino, periodo, banco)
            mensagem = f"Relatório de saldos ({linhas} linha(s), {periodo}): {destino}"
        elif tipo == "ofx":
            arquivos = relatorios.exportar_ofx(destino, periodo, banco, conta)
            mensagem = f"{len(arquivos)} arquivo(s) OFX ({periodo}) em {destino}"
        else:
            linhas = relatorios.exportar_lancamentos_csv(destino, periodo, banco, conta)
            mensagem = f"{linhas} lançamento(s) ({periodo}): {destino}"
    except OSError as erro:
        mensagem = f"Não foi possível gravar {destino}: {erro}"
        eventos.registrar(eventos.ERROR, eventos.EXPORTACAO, mensagem, arquivo=str(destino),
                          acao=f"exportar {tipo}", resultado="falhou")
        print(mensagem, file=sys.stderr)
        return CODIGO_CAMINHO_INVALIDO
    eventos.registrar(eventos.INFO, eventos.EXPORTACAO, mensagem, arquivo=str(destino),
                      acao=f"exportar {tipo}")
    print(mensagem)
    return CODIGO_SUCESSO


def buscar_lancamentos(termo: str, periodo, banco: str | None = None,
                       conta: str | None = None, formato_json: bool = False) -> int:
    from spta import valores

    valor = interpretar_valor(termo)
    registros = valores.consultar_lancamentos(
        texto="" if valor is not None else termo, valor=valor, desde=periodo.desde,
        ate=periodo.ate, banco=banco, conta=conta)
    if formato_json:
        print(json.dumps([{"banco": r.banco, "conta": r.conta, "data": r.data.isoformat(),
                           "valor": str(r.valor), "descricao": r.descricao,
                           "documento": r.documento, "arquivo": r.caminho}
                          for r in registros], ensure_ascii=False, indent=1))
        return CODIGO_SUCESSO
    print(f"{len(registros)} lançamento(s) para {termo!r}")
    for r in registros:
        print(f"  {r.data:%d/%m/%Y}  {r.banco} {r.conta:>10}  "
              f"{valores.formatar_valor(r.valor):>15}  {r.descricao}  {r.documento}")
    return CODIGO_SUCESSO


def executar_cli(caminhos: list[Path], executar: bool = False,
                 incluir_subpastas: bool = False, banco: Banco = BANCO_PADRAO,
                 formato_json: bool = False) -> int:
    """Aceita pastas e arquivos. Sem ``executar`` apenas simula e mostra o plano.
    ``formato_json``: imprime um único JSON (planos, log e id da execução) em vez de linhas."""
    if invalidos := caminhos_inexistentes(caminhos):
        for caminho in invalidos:
            mensagem = motivo_caminho_invalido(caminho)
            print(mensagem, file=sys.stderr)
            # a tarefa agendada não tem console: o evento é o que aparece em Logs e no resumo
            eventos.registrar(eventos.ERROR, eventos.ERRO, mensagem, arquivo=str(caminho),
                              acao="analisar", resultado="caminho indisponível")
        return CODIGO_CAMINHO_INVALIDO

    planos = servico.analisar(caminhos, incluir_subpastas, banco)
    resultado = None
    nada_a_processar = executar and not any(item.pronto for plano in planos
                                            for item in plano.itens)
    if executar and not nada_a_processar:
        resultado = servico.processar(planos, banco)

    if formato_json:
        print(json.dumps({
            "banco": banco.codigo,
            "executado": resultado is not None,
            "execucao_id": resultado.execucao_id if resultado else None,
            "logs": [str(log) for log in resultado.logs] if resultado else [],
            "planos": [{"raiz": str(plano.raiz),
                        "itens": [item_para_dict(item, plano.raiz) for item in plano.itens]}
                       for plano in planos],
        }, ensure_ascii=False, indent=1))
        return CODIGO_SUCESSO

    if nada_a_processar:
        print("Nada a processar: nenhum arquivo pronto.")
    elif resultado is not None:
        for log in resultado.logs:
            print("Log:", log)
        print("Histórico:", resultado.execucao_id)
    for plano in planos:
        for item in plano.itens:
            print(formatar_linha(item, plano.raiz))
    return CODIGO_SUCESSO
