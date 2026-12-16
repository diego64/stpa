"""=================================================================================================
 *  SPTA | telas_web/arquivos — tela Arquivos bancários com dados reais (no pywebview)
 *  Fluxo      → selecionar (diálogo, arrastar, favoritos, últimos usados) → listar (análise
 *               SOMENTE LEITURA: servico.analisar) → processar (servico.processar, com
 *               progresso e cancelamento seguro) → resumo (interface.resumo_final)
 *  Banco      → o último usado fica na preferência "processamento.banco" (o mesmo da tela antiga)
 *  Linhas     → interface.apresentacao.montar_linhas; s = sucesso, a = aviso, e = erro/bloqueado,
 *               n = ignorado, p = pronto (sem selo, como a referência)
 *  Obs: as mensagens são as mesmas da tela antiga (interface/paginas/processamento).
 *  ============================================================================================ """
from __future__ import annotations

import contextlib
from datetime import datetime
from pathlib import Path
from typing import Any

from spta import favoritos, nomenclatura, preferencias, servico, soltos_web
from spta.bancos import BANCO_PADRAO, BANCOS, Banco, banco_por_codigo
from spta.interface import apresentacao, selecao
from spta.telas_web.comum import FORMATO_DATA_HORA, TarefaEmSegundoPlano

PREFERENCIA_BANCO = "processamento.banco"
TIPOS_EXTRATO = ("Extratos bancários (*.rem;*.ret;*.cnab;*.txt)",)


def banco_inicial() -> Banco:
    try:
        return banco_por_codigo(str(preferencias.obter(PREFERENCIA_BANCO, BANCO_PADRAO.codigo)))
    except (KeyError, Exception):  # noqa: BLE001 - sem banco local, o padrão
        return BANCO_PADRAO


def _situacao(linha: apresentacao.LinhaTabela) -> str:
    badge = linha.badge
    if badge == apresentacao.TipoBadge.ERRO or linha.validacao == "BLOQUEADO":
        return "e"
    if linha.tem_alerta or badge == apresentacao.TipoBadge.AVISO:
        return "a"
    if badge == apresentacao.TipoBadge.SUCESSO:
        return "s"
    if badge == apresentacao.TipoBadge.NEUTRO:
        return "n"
    return "p"


def _megabytes(caminho: Path) -> float:
    try:
        return caminho.stat().st_size / 1048576
    except OSError:
        return 0.0


def _linha_js(linha: apresentacao.LinhaTabela) -> dict[str, Any]:
    from spta.interface.componentes.painel_detalhes import campos_do_painel

    origem = linha.item.origem
    return {"i": linha.indice, "n": linha.arquivo_original, "c": str(origem),
            "m": _megabytes(origem), "s": _situacao(linha), "novo": linha.novo_caminho,
            "layout": linha.layout.strip(" -"), "conta": linha.conta, "status": linha.status,
            "validacao": linha.validacao, "tsv": linha.como_tsv(),
            "pesquisa": " ".join(linha.campos_pesquisa()).lower(),
            "campos": [[r, v or "—"] for r, v in campos_do_painel(linha)]}


def _favorito_js(f: favoritos.Favorito) -> dict[str, Any]:
    return {"id": f.id, "rotulo": f.rotulo, "caminho": f.caminho, "existe": f.existe}


class Arquivos:
    _planos: list
    _banco: Banco

    def _iniciar_arquivos(self) -> None:
        self._planos, self._caminhos, self._subpastas = [], [], False
        self._banco = BANCO_PADRAO
        self._tarefa_proc = TarefaEmSegundoPlano()
        self._acompanhamento = None
        self._ultimo_resumo = None
        self._ultimo_processamento = ""

    # ------------------------------------------------------------------ estado inicial
    def arquivos_estado(self) -> dict[str, Any]:
        self._banco = banco_inicial()
        return {"bancos": [{"codigo": b.codigo, "nome": b.nome, "compe": b.compe,
                            "sigla": b.sigla, "layouts": list(b.layouts),
                            "tem_formato": b.tem_formato} for b in BANCOS],
                "banco": self._banco.codigo, "nomenclatura": self._nomenclatura(),
                "ultimo": self._ultimo_processamento}

    def arquivos_banco(self, codigo: str) -> dict[str, Any]:
        self._banco = banco_por_codigo(codigo)
        with contextlib.suppress(Exception):
            preferencias.definir(PREFERENCIA_BANCO, codigo)
        return {"nomenclatura": self._nomenclatura()}

    def _nomenclatura(self) -> dict[str, Any]:
        try:
            ativa = nomenclatura.regra_ativa()
        except Exception:  # noqa: BLE001
            return {"texto": "Nomenclatura: indisponível (banco local)", "alerta": True,
                    "dica": "Não foi possível ler a regra ativa no banco local."}
        analisada = self._planos[0].regra if self._planos else ativa
        mesma = analisada.assinatura == ativa.assinatura
        real = (selecao.exemplo_real(apresentacao.montar_linhas(self._planos))
                if mesma else None)
        if real:
            texto = f"Nomenclatura: {ativa.nome}  →  {real.novo_caminho}  (1º arquivo)"
        else:
            texto = f"Nomenclatura: {ativa.nome}  →  {nomenclatura.exemplo(ativa)}  (exemplo)"
        if not mesma:
            texto += "   (a lista foi analisada com outra regra: clique em Reanalisar)"
        return {"texto": texto, "alerta": not mesma,
                "dica": selecao.explicar_nomenclatura(ativa, real)}

    # ------------------------------------------------------------------ selecionar
    def adicionar(self, caminhos: list[str], incluir_subpastas: bool = False,
                  ja_na_lista: list[str] | None = None) -> dict[str, Any]:
        """O que entra na lista (mesma regra do arrastar e soltar)."""
        return soltos_web.classificar(caminhos, incluir_subpastas, ja_na_lista or []).para_js()

    def selecionar_pasta(self, incluir_subpastas: bool = False,
                         ja_na_lista: list[str] | None = None) -> dict[str, Any] | None:
        """Diálogo de pasta do Windows; None se o usuário cancelar."""
        pasta = self.dialogo_pasta()
        if not pasta:
            return None
        return self.adicionar([pasta], incluir_subpastas, ja_na_lista)

    def selecionar_arquivos(self, ja_na_lista: list[str] | None = None) -> dict[str, Any] | None:
        """Diálogo de arquivos (vários) do Windows; None se o usuário cancelar."""
        escolha = self.dialogo_abrir(list(TIPOS_EXTRATO), multiplos=True)
        if not escolha:
            return None
        return self.adicionar(escolha, False, ja_na_lista)

    def arquivos_recentes(self) -> list[str]:
        try:
            return preferencias.ultimas_pastas()
        except Exception:  # noqa: BLE001
            return []

    # ------------------------------------------------------------------ listar (análise)
    def listar(self, caminhos: list[str], incluir_subpastas: bool = False,
               banco: str | None = None) -> dict[str, Any]:
        """Analisa sem alterar nada no disco: linhas da tabela, resumo e textos da tela."""
        from spta.planejador import caminhos_inexistentes

        if self._tarefa_proc.rodando:
            return {"erro": "Aguarde a operação em andamento terminar."}
        self._banco = banco_por_codigo(banco) if banco else self._banco
        alvos = [Path(c) for c in caminhos]
        if invalidos := caminhos_inexistentes(alvos):
            detalhe = "\n".join(map(str, invalidos))
            return {"erro": f"Pasta ou arquivo não encontrado.\n\n{detalhe}".strip()}
        self._caminhos, self._subpastas = [str(c) for c in caminhos], bool(incluir_subpastas)
        if alvos:
            with contextlib.suppress(Exception):
                preferencias.registrar_pastas(selecao.pastas_de(alvos))
        self._planos = servico.analisar(alvos, self._subpastas, self._banco) if alvos else []
        visao = self._visao()
        resumo = apresentacao.resumir(self._planos)
        if alvos:
            self.registrar_pastas_logs(plano.raiz for plano in self._planos)
            visao["mensagem"] = apresentacao.texto_resultado_analise(resumo)
            visao["estado"] = apresentacao.estado_apos_analise(resumo).value[0]
            if resumo.itens_com_erro:
                visao["aviso"] = (f"{resumo.itens_com_erro} item(ns) com erro ou bloqueado(s) "
                                  f"não serão processados. Use o filtro “Erros” para vê-los.")
        return visao

    def _visao(self) -> dict[str, Any]:
        linhas = apresentacao.montar_linhas(self._planos)
        resumo = apresentacao.resumir(self._planos)
        analisado = bool(self._planos)
        rodando = self._tarefa_proc.rodando
        etapa = selecao.etapa_atual(bool(self._caminhos), analisado, resumo.itens_prontos,
                                    processando=rodando)
        return {"linhas": [_linha_js(linha) for linha in linhas],
                "resumo": {"arquivos": resumo.total_arquivos, "itens": resumo.total_itens,
                           "prontos": resumo.itens_prontos,
                           "concluidos": resumo.itens_concluidos,
                           "erros": resumo.itens_com_erro, "bloqueados": resumo.itens_bloqueados,
                           "alertas": resumo.itens_com_alerta},
                "etapa": list(selecao.Etapa).index(etapa) + 1,
                "motivo": selecao.motivo_processar_desabilitado(
                    rodando, bool(self._caminhos), analisado, resumo.total_itens,
                    resumo.itens_prontos, self._banco.tem_formato),
                "caminhos": self._caminhos, "nomenclatura": self._nomenclatura(),
                "estado": apresentacao.EstadoProcessamento.AGUARDANDO.value[0]}

    def arquivos_remover(self, origem: str) -> dict[str, Any]:
        """Tira o arquivo só desta análise (nada é apagado do disco); todos os itens dele
        saem juntos. Se ele foi escolhido como arquivo, sai também da seleção."""
        from spta.interface import tabela_modelo

        if self._tarefa_proc.rodando:
            return {"erro": "Aguarde a operação em andamento terminar."}
        alvo = Path(origem)
        self._planos = tabela_modelo.remover_origem(self._planos, alvo)
        restantes = [c for c in self._caminhos if Path(c) != alvo]
        dica = "" if len(restantes) != len(self._caminhos) else " Reanalisar (F5) traz de volta."
        self._caminhos = restantes
        visao = self._visao()
        visao["mensagem"] = f"{alvo.name} removido da lista. Nada foi apagado do disco.{dica}"
        return visao

    def arquivos_limpar(self) -> dict[str, Any]:
        if not self._tarefa_proc.rodando:
            self._planos, self._caminhos = [], []
        return self._visao()

    # ------------------------------------------------------------------ processar
    def arquivos_confirmacao(self) -> dict[str, Any]:
        """Texto da confirmação de Processar (ou o motivo de não poder processar)."""
        resumo = apresentacao.resumir(self._planos)
        if self._tarefa_proc.rodando or not resumo.itens_prontos:
            return {"erro": "Nenhum item pronto para processar."}
        duplicados = sum(1 for plano in self._planos for item in plano.itens
                         if item.pronto and item.duplicidade)
        alerta = (f"ATENÇÃO: {duplicados} item(ns) com conteúdo já processado anteriormente "
                  f"(veja os avisos na lista).\n" if duplicados else "")
        if resumo.itens_validacao_aviso:
            alerta += (f"{resumo.itens_validacao_aviso} item(ns) com AVISO na validação "
                       f"(serão processados).\n")
        if resumo.itens_bloqueados:
            alerta += f"{resumo.itens_bloqueados} item(ns) BLOQUEADO(s) NÃO serão processados.\n"
        alerta += "\n" if alerta else ""
        try:
            ativa = nomenclatura.regra_ativa()
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ler a regra de nomenclatura ativa:\n\n{erro}\n\n"
                            f"Nenhum arquivo foi alterado."}
        if any(plano.regra.assinatura != ativa.assinatura for plano in self._planos):
            return {"erro": f"A regra de nomenclatura mudou depois da análise (agora: "
                            f"{ativa.nome}).\n\nClique em Reanalisar para ver os novos nomes "
                            f"antes de processar. Nenhum arquivo foi alterado.",
                    "nomenclatura": self._nomenclatura()}
        if not ativa.padrao:
            alerta += f"Nomenclatura: {ativa.nome} ({nomenclatura.exemplo(ativa)}).\n\n"
        return {"pergunta": f"Organizar {resumo.itens_prontos} item(ns)?\n\n{alerta}O conteúdo "
                            f"não será alterado, um log CSV será salvo na pasta e a execução "
                            f"ficará no Histórico."}

    def processar(self) -> dict[str, Any]:
        """Aplica a última análise com as regras existentes (sem progresso; usado nos testes)."""
        if not self._planos:
            return {"erro": "Analise os arquivos antes de processar."}
        resultado = servico.processar(self._planos, self._banco)
        return self._depois_de_processar(resultado, 0.0)

    def arquivos_processar_iniciar(self) -> dict[str, Any]:
        from spta.interface.progresso import Acompanhamento

        if not self._planos or self._tarefa_proc.rodando:
            return {"erro": "Nada a processar."}
        acompanhamento = Acompanhamento()
        self._acompanhamento = acompanhamento
        self._ultimo_processamento = datetime.now().strftime(FORMATO_DATA_HORA)
        planos, banco = self._planos, self._banco
        self._tarefa_proc.iniciar(lambda: servico.processar(
            planos, banco, ao_progredir=acompanhamento.informar,
            cancelado=lambda: acompanhamento.cancelado))
        return {"ultimo": self._ultimo_processamento}

    def arquivos_cancelar(self) -> None:
        if self._acompanhamento is not None and self._tarefa_proc.rodando:
            self._acompanhamento.cancelar()

    def arquivos_progresso(self) -> dict[str, Any]:
        from spta.interface.progresso import texto_progresso

        acompanhamento = self._acompanhamento
        if self._tarefa_proc.rodando and acompanhamento is not None:
            retrato = acompanhamento.ler()
            return {"rodando": True, "fracao": retrato.fracao,
                    "texto": texto_progresso(retrato), "cancelando": acompanhamento.cancelado}
        if acompanhamento is None:
            return {"rodando": False}
        self._acompanhamento = None
        decorrido = acompanhamento.ler().decorrido
        if self._tarefa_proc.erro is not None:
            erro = self._tarefa_proc.erro
            return {"rodando": False, "erro": f"Ocorreu um erro inesperado:\n\n{erro}"}
        return {"rodando": False, **self._depois_de_processar(self._tarefa_proc.resultado,
                                                               decorrido)}

    def _depois_de_processar(self, resultado: servico.ResultadoProcessamento,
                             decorrido: float) -> dict[str, Any]:
        from spta.interface.resumo_final import ResumoFinal

        resumo_final = ResumoFinal(
            itens=tuple(item for plano in self._planos for item in plano.itens),
            duracao_s=decorrido, logs=tuple(resultado.logs), execucao_id=resultado.execucao_id,
            cancelado=resultado.cancelado, falhas_de_registro=tuple(resultado.falhas_de_registro))
        self._ultimo_resumo = resumo_final
        self.registrar_pastas_logs(log.parent for log in resultado.logs)
        resumo = apresentacao.resumir(self._planos)
        estado = apresentacao.estado_apos_processamento(resumo).value[0]
        if resultado.cancelado:
            estado = apresentacao.EstadoProcessamento.AGUARDANDO.value[0]
        saida = {"execucao_id": resultado.execucao_id, "situacao": resultado.situacao,
                 "logs": [str(log) for log in resultado.logs], "cancelado": resultado.cancelado,
                 "nao_executados": resultado.nao_executados, **self._visao(),
                 "resumo_final": self.arquivos_resumo(), "estado": estado,
                 "mensagem": resumo_final.frase()}
        # como na tela antiga: depois de processar a lista volta ao início
        self._planos, self._caminhos = [], []
        return saida

    def arquivos_resumo(self) -> dict[str, Any] | None:
        resumo = self._ultimo_resumo
        if resumo is None:
            return None
        return {"titulo": resumo.titulo, "tipo": resumo.tipo, "frase": resumo.frase(),
                "contagens": [list(c) for c in resumo.contagens()],
                "problemas": [list(p) for p in resumo.linhas_problema()],
                "logs": [str(log) for log in resumo.logs], "execucao_id": resumo.execucao_id,
                "falhas": list(resumo.falhas_de_registro), "nome_csv": resumo.nome_csv()}

    def arquivos_exportar_resumo(self, destino: str) -> dict[str, str]:
        if self._ultimo_resumo is None:
            return {"erro": "Nenhum processamento nesta sessão."}
        try:
            linhas = self._ultimo_resumo.gravar_csv(Path(destino))
        except OSError as erro:
            return {"erro": f"Não foi possível salvar:\n\n{erro}"}
        return {"mensagem": f"{linhas} linha(s) salva(s) em {destino}"}

    # ------------------------------------------------------------------ favoritos
    def favoritos_listar(self) -> dict[str, Any]:
        try:
            lista = favoritos.listar()
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ler os favoritos:\n\n{erro}"}
        return {"favoritos": [_favorito_js(f) for f in lista],
                "recentes": self.arquivos_recentes()}

    def favoritos_usar(self, favorito_id: int) -> dict[str, str]:
        favorito = next((f for f in favoritos.listar() if f.id == int(favorito_id)), None)
        if favorito is None:
            return {"erro": "Favorito não encontrado."}
        if not favorito.existe:
            return {"erro": f"A pasta favorita não foi encontrada:\n\n{favorito.caminho}\n\n"
                            f"Verifique se ela foi movida ou se a unidade de rede está "
                            f"conectada."}
        with contextlib.suppress(Exception):  # não impede o uso da pasta
            favoritos.marcar_uso(favorito.id)
        return {"caminho": favorito.caminho}

    def favoritos_adicionar(self, pasta: str) -> dict[str, str]:
        try:
            favorito = favoritos.adicionar(pasta)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível adicionar o favorito:\n\n{erro}"}
        return {"mensagem": f"Pasta adicionada aos favoritos:\n\n{favorito.caminho}"}

    def favoritos_renomear(self, favorito_id: int, nome: str) -> dict[str, str]:
        try:
            favoritos.renomear(int(favorito_id), nome)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível renomear o favorito:\n\n{erro}"}
        return {}

    def favoritos_remover(self, favorito_id: int) -> dict[str, str]:
        try:
            favoritos.remover(int(favorito_id))
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível remover o favorito:\n\n{erro}"}
        return {}
