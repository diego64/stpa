"""=================================================================================================
 *  SPTA | tests/test_progresso_resumo — Fase 5: progresso, cancelamento seguro e resumo final
 *  Serviço    → sem os novos parâmetros nada muda; com eles: progresso por arquivo de origem,
 *               cancelamento entre arquivos (nunca no meio), itens não iniciados ficam PRONTO
 *               e o histórico registra a ação "nenhuma" para eles
 *  Progresso  → tempo restante, textos e Acompanhamento (relógio falso)
 *  Resumo     → contagens, título/tipo e CSV (separador ";", UTF-8 com BOM)
 *  ============================================================================================ """
from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import historico, servico
from spta.dominio import Status
from spta.interface import progresso
from spta.interface.resumo_final import CABECALHO_CSV, ResumoFinal, gravar_csv

DIA = date(2026, 12, 3)
CHEGADA = datetime(2026, 12, 4, 10, 0)


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    pasta = tmp_path / "EXTRATO"
    pasta.mkdir()
    for i in range(4):
        gravar(pasta, f"a{i}.RET", cnab200(DIA, [Conta(numero=f"{9000 + i}", dv="1",
                                                       lancamentos=[100 + i])]), CHEGADA)
    # um arquivo com duas contas: copiado por conta (nunca interrompido no meio)
    gravar(pasta, "multi.RET", cnab200(DIA, [Conta(numero="10831", dv="6", lancamentos=[5]),
                                             Conta(numero="204655", dv="5", lancamentos=[7])]),
           CHEGADA)
    return pasta


# --- serviço ------------------------------------------------------------------------------ #
def test_progresso_conta_arquivos_de_origem(raiz: Path):
    chamadas = []
    resultado = servico.processar(servico.analisar([raiz]),
                                  ao_progredir=lambda f, t, n: chamadas.append((f, t, n)))
    assert [f for f, _t, _n in chamadas] == [1, 2, 3, 4, 5]
    assert {t for _f, t, _n in chamadas} == {5}  # 5 arquivos (o multi conta uma vez)
    assert not resultado.cancelado and resultado.nao_executados == 0


def test_cancelar_para_entre_arquivos_e_registra_o_estado_real(raiz: Path):
    planos = servico.analisar([raiz])
    feitos = []
    resultado = servico.processar(planos, ao_progredir=lambda f, t, n: feitos.append(n),
                                  cancelado=lambda: len(feitos) >= 2)
    itens = planos[0].itens
    concluidos = [i for i in itens if i.concluido]
    pendentes = [i for i in itens if i.status is Status.PRONTO]
    assert len(feitos) == 2
    assert resultado.cancelado and resultado.nao_executados == len(pendentes) > 0
    assert {i.origem for i in concluidos}.isdisjoint({i.origem for i in pendentes})
    assert all(not i.origem.exists() for i in concluidos)  # movidos de verdade
    assert all(i.origem.exists() for i in pendentes)       # intactos na origem
    assert len(resultado.logs) == 1  # o log da pasta registra o que aconteceu
    execucao = historico.obter_execucao(resultado.execucao_id)
    assert execucao.processados == sum(1 for i in concluidos if i.status is Status.MOVIDO)
    assert execucao.total == len(itens)
    acoes = {r.caminho_original: r.acao for r in
             historico.arquivos_da_execucao(resultado.execucao_id)}
    assert {acoes[str(i.origem)] for i in pendentes} == {historico.ACAO_NENHUMA}
    assert historico.ACAO_NENHUMA not in {acoes[str(i.origem)] for i in concluidos}


def test_cancelar_antes_de_comecar_nao_mexe_em_nada(raiz: Path):
    antes = sorted(p.name for p in raiz.iterdir())
    planos = servico.analisar([raiz])
    resultado = servico.processar(planos, cancelado=lambda: True)
    assert resultado.cancelado
    assert all(i.status is Status.PRONTO for i in planos[0].itens)
    assert sorted(p.name for p in raiz.iterdir()) == antes
    assert resultado.logs == []


def test_cancelamento_pedido_depois_do_fim_nao_conta(raiz: Path):
    resultado = servico.processar(servico.analisar([raiz]), cancelado=lambda: False)
    assert not resultado.cancelado


# --- progresso ---------------------------------------------------------------------------- #
def test_estimar_e_textos():
    assert progresso.estimar_restante(1.0, 5, 10) is None  # cedo demais
    assert progresso.estimar_restante(10.0, 0, 10) is None
    assert progresso.estimar_restante(10.0, 5, 10) == pytest.approx(10.0)
    assert progresso.texto_restante(None).startswith("calculando")
    assert progresso.texto_restante(4) == "menos de 10 s restantes"
    assert progresso.texto_restante(33) == "cerca de 35 s restantes"
    assert progresso.texto_restante(150) == "cerca de 2 min restantes"
    assert progresso.texto_restante(70) == "cerca de 1 min restante"
    assert progresso.texto_duracao(12.4) == "12 s"
    assert progresso.texto_duracao(65) == "1 min 05 s"
    assert progresso.texto_duracao(3720) == "1 h 02 min"


def test_acompanhamento_e_texto_de_progresso():
    agora = [100.0]
    acompanhamento = progresso.Acompanhamento(relogio=lambda: agora[0])
    assert progresso.texto_progresso(acompanhamento.ler()).startswith("Conferindo")
    agora[0] += 20
    acompanhamento.informar(1200, 2400, "x.RET")
    retrato = acompanhamento.ler()
    assert retrato.fracao == 0.5 and retrato.restante == pytest.approx(20)
    assert progresso.texto_progresso(retrato) == (
        "Processando 1.200 de 2.400 · x.RET · cerca de 20 s restantes")
    acompanhamento.cancelar()
    assert acompanhamento.cancelado
    assert progresso.texto_progresso(acompanhamento.ler()).startswith("Cancelando")


# --- resumo final ------------------------------------------------------------------------- #
def test_resumo_final_e_csv(raiz: Path, tmp_path: Path):
    planos = servico.analisar([raiz])
    feitos = []
    resultado = servico.processar(planos, ao_progredir=lambda f, t, n: feitos.append(n),
                                  cancelado=lambda: len(feitos) >= 1)
    itens = tuple(planos[0].itens)
    resumo = ResumoFinal(itens, 65, tuple(resultado.logs), resultado.execucao_id,
                         resultado.cancelado)
    assert resumo.titulo == "Processamento cancelado" and resumo.tipo == "aviso"
    assert resumo.concluidos + resumo.nao_executados == len(itens)
    assert len(resumo.problemas) == resumo.nao_executados
    assert "não executado(s)" in resumo.frase() and resumo.frase().endswith("1 min 05 s")
    assert ("Não executados", resumo.nao_executados, "laranja") in resumo.contagens()

    destino = tmp_path / "resumo.csv"
    assert gravar_csv(destino, itens) == len(itens)
    assert destino.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(destino, encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))
    assert tuple(linhas[0]) == CABECALHO_CSV
    assert all(len(linha) == len(CABECALHO_CSV) for linha in linhas)
    assert {linha[6] for linha in linhas[1:]} <= {s.value for s in Status}


def test_problemas_mostram_erros_antes_dos_nao_executados(raiz: Path):
    gravar(raiz, "DEB001.C100.2026120899.9.RET", "conteudo invalido\r\n", CHEGADA)
    planos = servico.analisar([raiz])
    resultado = servico.processar(planos, cancelado=lambda: True)
    resumo = ResumoFinal(tuple(planos[0].itens), 1, cancelado=resultado.cancelado)
    assert resumo.problemas[0].origem.name == "DEB001.C100.2026120899.9.RET"
    assert resumo.tipo == "erro"


def test_resumo_sem_problemas_e_com_erro():
    assert ResumoFinal((), 3).titulo == "Processamento concluído"
    assert ResumoFinal((), 3).tipo == "sucesso"
