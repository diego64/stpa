"""=================================================================================================
 *  SPTA | tests/test_notificacao — resumo do dia e envio por e-mail/Teams
 *  E-mail → smtplib.SMTP substituído por um falso que registra as chamadas (nada sai da máquina)
 *  Teams  → urlopen substituído; confere a carga (cartão adaptável) e a exigência de https
 *  ============================================================================================ """
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from construtores import Conta, cnab200, gravar
from spta import app, eventos, notificacao, persistencia, servico

AGORA = datetime(2026, 12, 4, 18, 0)
CONFIG_EMAIL = {"servidor": "smtp.exemplo.com", "porta": 587, "seguranca": "starttls",
                "usuario": "robo@exemplo.com", "destinatarios": ["fin@exemplo.com"],
                "credencial": "SPTA/TESTE-INEXISTENTE"}


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPTA_DADOS", str(tmp_path / "dados"))
    monkeypatch.delenv(notificacao.VARIAVEL_SENHA, raising=False)


class SmtpFalso:
    chamadas: list = []

    def __init__(self, servidor, porta, timeout=None):
        SmtpFalso.chamadas = [("conectar", servidor, porta)]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context=None):
        SmtpFalso.chamadas.append(("starttls",))

    def login(self, usuario, senha):
        SmtpFalso.chamadas.append(("login", usuario, senha))

    def send_message(self, mensagem):
        SmtpFalso.chamadas.append(("enviar", mensagem["Subject"], mensagem["To"],
                                   mensagem.get_content()))


def processar_um(pasta: Path) -> None:
    gravar(pasta, "a.RET", cnab200(AGORA.date(), [Conta(lancamentos=[100])]), AGORA)
    servico.processar(servico.analisar([pasta]))


# --------------------------------------------------------------------------- resumo
def test_resumo_vazio_sem_novidade():
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    assert resumo.execucoes == 0 and not resumo.tem_novidade
    assert resumo.assunto.endswith("· OK")


def test_resumo_conta_processamentos(tmp_path: Path):
    processar_um(tmp_path / "e")
    resumo = notificacao.montar_resumo(com_pendencias=False)  # últimas 24 h até agora
    assert (resumo.execucoes, resumo.processados, resumo.erros) == (1, 1, 0)
    assert "Arquivos processados: 1" in resumo.texto


def test_evento_de_erro_vira_alerta():
    eventos.registrar(eventos.ERROR, eventos.ERRO, "pasta G: indisponível")
    resumo = notificacao.montar_resumo(com_pendencias=False)
    assert resumo.alertas == 1
    assert "pasta G: indisponível" in resumo.texto
    assert "1 alerta(s)" in resumo.assunto


# --------------------------------------------------------------------------- e-mail
def test_envia_email_com_senha_da_variavel(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(notificacao.smtplib, "SMTP", SmtpFalso)
    monkeypatch.setenv(notificacao.VARIAVEL_SENHA, "segredo")
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    resultados = notificacao.enviar(resumo, {"email": CONFIG_EMAIL})
    assert [r.ok for r in resultados] == [True]
    nomes = [c[0] for c in SmtpFalso.chamadas]
    assert nomes == ["conectar", "starttls", "login", "enviar"]
    assert SmtpFalso.chamadas[2] == ("login", "robo@exemplo.com", "segredo")
    assert SmtpFalso.chamadas[3][2] == "fin@exemplo.com"


def test_sem_senha_falha_sem_excecao_e_registra_evento(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(notificacao.smtplib, "SMTP", SmtpFalso)
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    resultado = notificacao.enviar(resumo, {"email": CONFIG_EMAIL})[0]
    assert not resultado.ok and "cmdkey /generic:SPTA/TESTE-INEXISTENTE" in resultado.mensagem
    with persistencia.conectar() as conexao:
        nivel, resultado_evento = conexao.execute(
            "SELECT nivel, resultado FROM eventos WHERE evento = ?",
            (eventos.NOTIFICACAO,)).fetchone()
    assert (nivel, resultado_evento) == (eventos.ERROR, "falhou")


def test_sem_novidade_nao_envia_se_configurado(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(notificacao.smtplib, "SMTP", SmtpFalso)
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    config = {"email": CONFIG_EMAIL, "enviar_sem_novidade": False}
    assert notificacao.enviar(resumo, config) == []


def test_credencial_inexistente_e_none():
    assert notificacao.ler_credencial("SPTA/NAO-EXISTE-12345") is None


# --------------------------------------------------------------------------- Teams
def test_teams_exige_https():
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    with pytest.raises(ValueError):
        notificacao.enviar_teams("http://inseguro", resumo)


def test_teams_envia_cartao_adaptavel(monkeypatch: pytest.MonkeyPatch):
    enviados = []

    class Resposta:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def urlopen(requisicao, timeout=None):
        enviados.append(json.loads(requisicao.data))
        return Resposta()

    monkeypatch.setattr(notificacao.urllib.request, "urlopen", urlopen)
    resumo = notificacao.montar_resumo(agora=AGORA, com_pendencias=False)
    resultados = notificacao.enviar(resumo, {"teams": {"webhook": "https://exemplo/fluxo"}})
    assert [r.ok for r in resultados] == [True]
    cartao = enviados[0]["attachments"][0]["content"]
    assert cartao["type"] == "AdaptiveCard"
    assert cartao["body"][0]["text"] == resumo.assunto


# --------------------------------------------------------------------------- CLI
def test_cli_resumo_sem_config_nao_envia(capsys: pytest.CaptureFixture[str]):
    assert app.main(["--resumo", "--enviar"]) == 0
    saida = capsys.readouterr().out
    assert "SPTA · Resumo" in saida and "Nada enviado" in saida
