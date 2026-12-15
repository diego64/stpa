"""=================================================================================================
 *  SPTA | tests/test_api_web — Api da interface web com arquivos de exemplo (sintéticos)
 *  Selecionar → adicionar, selecionar_pasta e selecionar_arquivos (diálogo simulado)
 *  Listar     → análise sem alterar o disco: linhas da tabela e resumo
 *  Processar  → aplica a análise com as regras existentes (destino, histórico e log CSV)
 *  Obs: banco local isolado em tmp_path (SPTA_DADOS); extratos de tests/construtores.py.
 *  ============================================================================================ """
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta.ponte_web import DIALOGO_ARQUIVOS, DIALOGO_PASTA, Api


@pytest.fixture(autouse=True)
def _dados_isolados(monkeypatch, tmp_path):
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))


def _extrato(pasta: Path, nome: str = "extrato.RET") -> Path:
    return gravar(pasta, nome, cnab200(date(2026, 12, 1), [Conta(lancamentos=[100])]),
                  datetime(2026, 12, 2, 8))


class _Janela:
    def __init__(self, escolha):
        self.escolha, self.pedidos = escolha, []

    def create_file_dialog(self, tipo, **opcoes):
        self.pedidos.append((tipo, opcoes))
        return self.escolha


def test_adicionar_aceita_extratos_e_recusa_outros(tmp_path):
    extrato = _extrato(tmp_path / "entrada")
    pdf = tmp_path / "nota.pdf"
    pdf.write_bytes(b"%PDF")
    resultado = Api().adicionar([str(extrato), str(pdf)])
    assert [a["c"] for a in resultado["aceitos"]] == [str(extrato)]
    assert resultado["recusados"][0]["n"] == "nota.pdf"
    assert "1 arquivo(s) adicionado(s)" in resultado["mensagem"]


def test_selecionar_pasta_e_arquivos_pelo_dialogo(tmp_path):
    pasta = tmp_path / "entrada"
    extrato = _extrato(pasta)
    _extrato(pasta / "sub", "outro.RET")

    janela = _Janela((str(pasta),))
    api = Api(janela)
    assert [a["n"] for a in api.selecionar_pasta(False)["aceitos"]] == ["extrato.RET"]
    assert len(api.selecionar_pasta(True)["aceitos"]) == 2
    assert janela.pedidos[0][0] == DIALOGO_PASTA

    janela = _Janela((str(extrato),))
    api.definir_janela(janela)
    assert [a["c"] for a in api.selecionar_arquivos()["aceitos"]] == [str(extrato)]
    tipo, opcoes = janela.pedidos[0]
    assert tipo == DIALOGO_ARQUIVOS and opcoes["allow_multiple"]

    api.definir_janela(_Janela(None))  # usuário cancelou
    assert api.selecionar_pasta() is None and api.selecionar_arquivos() is None


def test_listar_nao_altera_o_disco(tmp_path):
    pasta = tmp_path / "entrada"
    extrato = _extrato(pasta)
    antes = sorted(p.relative_to(pasta) for p in pasta.rglob("*"))
    resultado = Api().listar([str(pasta)])
    assert resultado["resumo"]["arquivos"] == 1 and resultado["resumo"]["prontos"] == 1
    linha, = resultado["linhas"]
    assert linha["n"] == "extrato.RET" and linha["c"] == str(extrato)
    assert linha["novo"].endswith(".txt") and linha["layout"]
    assert sorted(p.relative_to(pasta) for p in pasta.rglob("*")) == antes


def test_processar_aplica_a_ultima_analise(tmp_path):
    pasta = tmp_path / "entrada"
    extrato = _extrato(pasta)
    api = Api()
    assert "erro" in api.processar()  # sem análise, nada acontece
    novo = api.listar([str(pasta)])["linhas"][0]["novo"]
    resultado = api.processar()
    assert resultado["execucao_id"] and not resultado["cancelado"]
    assert (pasta / novo).is_file() and not extrato.exists()
    assert resultado["resumo"]["concluidos"] == 1
    assert all(Path(log).is_file() for log in resultado["logs"])
