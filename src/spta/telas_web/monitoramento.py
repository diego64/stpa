"""=================================================================================================
 *  SPTA | telas_web/monitoramento — tela Monitoramento: pastas monitoradas e arquivos detectados
 *  Monitores  → criar, alterar, excluir, ativar/pausar e verificar agora (spta.monitoramento)
 *  Detectados → abrir em Arquivos bancários (você confere e confirma) ou dispensar
 *  Regra      → nada é processado a partir daqui; o processamento automático está desabilitado
 *  Serviço    → o main_web liga o ServicoMonitoramento (como a janela antiga); a tela consulta
 *               monitor_versao e só relê o banco quando houve verificação nova
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path
from typing import Any

from spta import monitoramento

MOSTRAR_PENDENTES, MOSTRAR_TODOS = "Pendentes", "Todos (últimos 500)"


def _data(texto: str) -> str:
    """2026-12-03T15:17:07 → 03/12/2026 15:17:07"""
    if len(texto) < 19:
        return texto
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]} {texto[11:19]}"


def _tamanho(octetos: int) -> str:
    return f"{octetos / 1024:.1f} KB" if octetos >= 1024 else f"{octetos} B"


def _monitor_de(dados: dict[str, Any]) -> monitoramento.Monitor:
    return monitoramento.Monitor(
        nome=str(dados.get("nome", "")), pasta=str(dados.get("pasta", "")).strip(),
        banco=str(dados.get("banco", "")), layouts=tuple(dados.get("layouts") or ()),
        incluir_subpastas=bool(dados.get("incluir_subpastas")),
        intervalo=int(dados.get("intervalo") or monitoramento.INTERVALO_PADRAO),
        acao=str(dados.get("acao") or monitoramento.DETECTAR),
        ativo=bool(dados.get("ativo")), id=dados.get("id"))


class Monitoramento:
    _servico_monitor: Any = None

    def definir_servico_monitor(self, servico: Any) -> None:
        self._servico_monitor = servico

    def _recarregar_monitor(self) -> None:
        if self._servico_monitor is not None:
            self._servico_monitor.recarregar()

    def monitor_versao(self) -> int:
        return getattr(self._servico_monitor, "versao", 0)

    def monitor_dados(self, mostrar: str = MOSTRAR_PENDENTES) -> dict[str, Any]:
        try:
            monitores = monitoramento.listar_monitores()
            pendentes = monitoramento.pendentes_por_monitor()
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Banco local indisponível: {erro}"}
        lista = []
        for m in monitores:
            if m.ultimo_erro:
                situacao, tag = "Erro", "e"
            elif m.ativo:
                situacao, tag = "● Ativo", "s"
            else:
                situacao, tag = "Pausado", "n"
            lista.append({"id": m.id, "ativo": m.ativo, "tag": tag, "nome": m.nome,
                          "valores": [m.nome, m.pasta, m.banco_obj.nome, m.rotulo_layouts,
                                      m.rotulo_intervalo, m.rotulo_acao, situacao,
                                      _data(m.ultima_verificacao) or "—",
                                      pendentes.get(m.id, 0)],
                          "pasta": m.pasta, "rotulo_intervalo": m.rotulo_intervalo,
                          "rotulo_acao": m.rotulo_acao, "erro": m.ultimo_erro})
        try:
            arquivos = monitoramento.arquivos_detectados(
                apenas_pendentes=mostrar != MOSTRAR_TODOS)
        except Exception:  # noqa: BLE001
            arquivos = []
        detectados = []
        for a in arquivos:
            if a.situacao not in monitoramento.PENDENTES:
                tag = "n"
            elif a.validacao in ("BLOQUEADO", monitoramento.FORA_DO_LAYOUT):
                tag = "e"
            elif a.validacao == "AVISO" or a.duplicado:
                tag = "a"
            elif a.situacao == monitoramento.PRONTO:
                tag = "s"
            else:
                tag = ""
            detectados.append({
                "id": a.id, "monitor_id": a.monitor_id, "tag": tag,
                "pendente": a.situacao in monitoramento.PENDENTES,
                "valores": [_data(a.detectado_em) or "—", a.monitor_nome, a.nome,
                            _tamanho(a.tamanho), a.layout or "—", a.validacao or "—",
                            a.rotulo_situacao,
                            " | ".join(filter(None, ["conteúdo já visto (duplicado)"
                                                     if a.duplicado else "", a.resumo]))]})
        return {"aviso": monitoramento.MOTIVO_SEM_AUTOMATICO, "monitores": lista,
                "arquivos": detectados, "pendentes": sum(pendentes.values()),
                "versao": self.monitor_versao(),
                "mostrar": [MOSTRAR_PENDENTES, MOSTRAR_TODOS]}

    # ------------------------------------------------------------------ formulário
    def monitor_form(self, monitor_id: int | None = None) -> dict[str, Any]:
        from spta.bancos import BANCO_PADRAO, BANCOS
        from spta.interface.componentes.editor_monitor import DESCRICAO_ACAO

        monitor = (monitoramento.obter_monitor(int(monitor_id)) if monitor_id is not None
                   else None) or monitoramento.Monitor("", "", BANCO_PADRAO.codigo)
        return {"monitor": {"id": monitor.id, "nome": monitor.nome, "pasta": monitor.pasta,
                            "banco": monitor.banco, "layouts": list(monitor.layouts),
                            "incluir_subpastas": monitor.incluir_subpastas,
                            "intervalo": monitor.intervalo
                            if monitor.intervalo in monitoramento.INTERVALOS
                            else monitoramento.INTERVALO_PADRAO,
                            "acao": monitor.acao, "ativo": monitor.ativo},
                "bancos": [{"codigo": b.codigo, "nome": b.nome, "layouts": list(b.layouts)}
                           for b in BANCOS],
                "intervalos": [[s, r] for s, r in monitoramento.INTERVALOS.items()],
                "acoes": [[c, r] for c, r in monitoramento.ROTULOS_ACAO.items()],
                "descricoes": dict(DESCRICAO_ACAO),
                "automatico": monitoramento.MOTIVO_SEM_AUTOMATICO}

    def monitor_conferir(self, dados: dict[str, Any]) -> list[str]:
        return monitoramento.validar_monitor(_monitor_de(dados))

    def monitor_salvar(self, dados: dict[str, Any]) -> dict[str, Any]:
        monitor = _monitor_de(dados)
        if erros := monitoramento.validar_monitor(monitor):
            return {"erros": erros}
        try:
            salvo = monitoramento.salvar_monitor(monitor)
        except Exception as erro:  # noqa: BLE001 - mostra o motivo e mantém o formulário
            return {"erros": [str(erro)]}
        self._recarregar_monitor()
        return {"erros": [], "id": salvo.id}

    # ------------------------------------------------------------------ ações
    def monitor_excluir(self, monitor_id: int) -> dict[str, str]:
        try:
            monitoramento.excluir_monitor(int(monitor_id))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível excluir:\n\n{erro}"}
        finally:
            self._recarregar_monitor()
        return {}

    def monitor_definir_ativo(self, monitor_id: int, ativo: bool) -> dict[str, str]:
        try:
            monitoramento.definir_ativo(int(monitor_id), bool(ativo))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível alterar o monitor:\n\n{erro}"}
        self._recarregar_monitor()
        return {}

    def monitor_verificar(self, monitor_id: int) -> None:
        if self._servico_monitor is not None:
            self._servico_monitor.verificar_agora(int(monitor_id))

    def monitor_dispensar(self, ids: list[int]) -> int:
        return monitoramento.dispensar(int(i) for i in ids)

    def monitor_levar(self, ids: list[int]) -> dict[str, Any]:
        """Confere os arquivos antes de abrir em Arquivos bancários (mesmas regras)."""
        from spta.bancos import banco_por_codigo

        por_id = {a.id: a for a in monitoramento.arquivos_detectados(apenas_pendentes=True)}
        alvos = [por_id[int(i)] for i in ids if int(i) in por_id]
        if not alvos:
            return {"erro": "Nenhum arquivo pendente selecionado."}
        bancos = {a.banco for a in alvos}
        if len(bancos) > 1:
            return {"erro": "Os arquivos são de bancos diferentes. Selecione arquivos de um "
                            "único banco (ou um monitor)."}
        existentes = [a.caminho for a in alvos if Path(a.caminho).is_file()]
        sumidos = len(alvos) - len(existentes)
        if not existentes:
            self._recarregar_monitor()
            return {"erro": "Os arquivos não estão mais na pasta."}
        banco = banco_por_codigo(bancos.pop())
        if not banco.tem_formato:
            return {"erro": f"{banco.nome}: formato do arquivo ainda não cadastrado; não é "
                            f"possível processar."}
        return {"banco": banco.codigo, "caminhos": existentes,
                "aviso": f"{sumidos} arquivo(s) não estão mais na pasta e ficaram de fora."
                if sumidos else ""}
