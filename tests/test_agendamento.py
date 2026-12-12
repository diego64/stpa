"""=================================================================================================
 *  SPTA | tests/test_agendamento — regras do agendamento e a página (sem tocar no Agendador)
 *  Consulta   → interpretação do JSON do PowerShell (existe, nunca executou, várias ações)
 *  Registro   → validação dos campos e argumentos do registrar_tarefa.ps1 (EDI x pasta)
 *  Página     → monta no Tk e mostra uma tarefa fictícia (pula se não houver Tk/tela)
 *  ============================================================================================ """
from __future__ import annotations

import json
from pathlib import Path

import pytest

from spta import agendamento

JSON_TAREFA = json.dumps({
    "Estado": "Ready", "Ultima": "2026-12-07T10:00:00", "Resultado": 0,
    "Proxima": "2026-12-07T10:30:00",
    "Argumentos": ['--cli "G:\\EDI\\001\\EXTRATO" --banco bb --executar',
                   '--cli "G:\\EDI\\341\\EXTRATO" --banco itau --executar'],
    "Descricao": "SPTA"})


# --------------------------------------------------------------------------- consulta
def test_tarefa_inexistente():
    info = agendamento.interpretar_consulta("x", "")
    assert not info.existe and info.rotulo_estado == "Não registrada"


def test_tarefa_existente_com_duas_acoes():
    info = agendamento.interpretar_consulta("x", JSON_TAREFA)
    assert info.existe and info.rotulo_estado == "Pronta"
    assert info.rotulo_resultado == "sucesso" and not info.falhou
    assert len(info.argumentos) == 2


def test_nunca_executou_e_argumento_unico():
    dados = {"Estado": "Disabled", "Ultima": "1999-11-30T00:00:00", "Resultado": 0x41303,
             "Proxima": None, "Argumentos": "--resumo --enviar"}
    info = agendamento.interpretar_consulta("x", json.dumps(dados))
    assert info.ultima_execucao is None and info.rotulo_resultado == "ainda não executou"
    assert info.pausada and info.rotulo_estado == "Pausada"
    assert info.argumentos == ["--resumo --enviar"]


def test_falha_aparece():
    dados = {"Estado": "Ready", "Ultima": "2026-12-07T10:00:00", "Resultado": 1}
    info = agendamento.interpretar_consulta("x", json.dumps(dados))
    assert info.falhou and "falha" in info.rotulo_resultado


# --------------------------------------------------------------------------- registro
@pytest.fixture
def edi(tmp_path: Path) -> Path:
    for codigo in ("001", "341"):
        (tmp_path / "EDI" / codigo / "EXTRATO").mkdir(parents=True)
    return tmp_path / "EDI"


def test_validar_campos(tmp_path: Path):
    erros = agendamento.validar(agendamento.Parametros(str(tmp_path / "nao"), "25:00", 0,
                                                       "", "abc"))
    assert len(erros) == 4
    assert agendamento.validar(agendamento.Parametros(str(tmp_path), "08:00", 30,
                                                      "07:00")) == [
        "A hora de fim deve ser depois da hora de início."]
    assert agendamento.validar(agendamento.Parametros(str(tmp_path))) == []


def test_argumentos_pasta_edi_e_pasta_simples(edi: Path):
    args = agendamento.argumentos_registro(agendamento.Parametros(str(edi), hora_resumo="18:00"))
    assert args[:2] == ["-PastaEDI", str(edi)] and args[-2:] == ["-HoraResumo", "18:00"]
    simples = agendamento.argumentos_registro(
        agendamento.Parametros(f'"{edi / "001" / "EXTRATO"}"'), exe="C:/SPTA/SPTA.exe")
    assert simples[:2] == ["-Pasta", str(edi / "001" / "EXTRATO")]
    assert simples[-2:] == ["-Exe", "C:/SPTA/SPTA.exe"]


def test_script_de_registro_existe():
    assert agendamento.script_registro().is_file()


def test_registrar_invalido_nao_chama_powershell(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(agendamento, "_powershell", lambda *_: pytest.fail("não deveria rodar"))
    resultado = agendamento.registrar(agendamento.Parametros(""))
    assert not resultado.ok and "Informe a pasta" in resultado.saida


# --------------------------------------------------------------------------- página
def test_pasta_registrada_volta_para_a_edi():
    from spta.interface.paginas.agendamento import descrever_argumentos, pasta_registrada

    info = agendamento.interpretar_consulta("x", JSON_TAREFA)
    assert pasta_registrada(info.argumentos) == "G:\\EDI"
    assert descrever_argumentos(info.argumentos)[1] == "G:\\EDI\\341\\EXTRATO  (itau)"


def test_pagina_monta_e_mostra_tarefa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))
    try:
        raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela para o Tk")
    raiz.withdraw()
    try:
        from spta.interface import tema
        from spta.interface.paginas.agendamento import PaginaAgendamento

        tema.inicializar(raiz)  # fontes e estilos, como a janela principal faz
        pagina = PaginaAgendamento(raiz)
        quadro = pagina._quadros[agendamento.TAREFA_PRINCIPAL]
        quadro.mostrar(agendamento.interpretar_consulta(agendamento.TAREFA_PRINCIPAL,
                                                        JSON_TAREFA))
        assert quadro._valores["estado"].cget("text") == "Pronta"
        assert "341" in quadro._valores["acoes"].cget("text")
        quadro.mostrar(agendamento.InfoTarefa(agendamento.TAREFA_PRINCIPAL))
        assert quadro._valores["estado"].cget("text") == "Não registrada"
    finally:
        raiz.destroy()
