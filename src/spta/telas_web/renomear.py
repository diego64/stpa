"""=================================================================================================
 *  SPTA | telas_web/renomear — tela Renomear PDF (padrão de medição) na interface web
 *  Fluxo      → 1. Carregar (diálogos, arrastar, últimos usados, importar planilha)
 *               → 2. Preencher (tabela/painel, lote, preencher para baixo, sugestões do nome e
 *               do conteúdo, empresas e contratos já usados) → 3. Renomear (confirmação,
 *               progresso, cancelar, resumo) e desfazer a última renomeação
 *  Estado     → a lista (ItemPdf) fica aqui no Python; o JavaScript recebe pdf_estado() depois
 *               de cada ação e manda só índices e valores digitados; uma chamada por vez (trava)
 *  Regras     → spta.renomeacao (validação, conferência final, nunca sobrescreve, histórico) e
 *               interface.pdf_modelo (regras da tela: filtros, lote, planilha, sugestões)
 *  Persistência → as mesmas preferências da tela antiga (filtro, subpastas, sugestões
 *               automáticas, "não mostrar a confirmação", últimas pastas)
 *  ============================================================================================ """
from __future__ import annotations

import base64
import contextlib
import functools
import struct
import threading
import time
from pathlib import Path
from typing import Any

from spta import preferencias, renomeacao
from spta.renomeacao import CAMPOS, DadosPdf, ItemPdf
from spta.telas_web.comum import TarefaEmSegundoPlano

P_ULTIMAS = "renomear_pdf.ultimas_pastas"
P_FILTRO = "renomear_pdf.filtro"
P_SUBPASTAS = "renomear_pdf.subpastas"
P_SEM_CONFIRMAR = "renomear_pdf.sem_confirmar_lote_pequeno"
P_AUTO = "renomear_pdf.preencher_sugestoes"
P_PADROES = "renomear_pdf.padroes_sugestao"
TIPOS_PDF = ("Arquivos PDF (*.pdf)",)
TIPOS_PLANILHA = ("Planilhas (*.csv;*.xlsx;*.txt)", "CSV (*.csv)", "Excel (*.xlsx)")
LARGURA_PREVIA_PDF = 600
DICA_RENOMEAR_DESABILITADO = "Preencha todos os campos de ao menos um PDF."
LEGENDAS = {"todos": "PDFs na lista. Clique para ver todos.",
            "prontos": "Campos válidos e nome livre: serão renomeados. Clique para filtrar.",
            "incompletos": "Falta preencher ou corrigir algum campo. Clique para filtrar.",
            "bloqueados": "Não serão renomeados: conflito de nome, caminho longo ou erro. "
                          "Clique para filtrar.",
            "renomeados": "Renomeados nesta tela (estão no Histórico). Clique para filtrar."}
SITUACAO_JS = {renomeacao.PENDENTE: "a", renomeacao.PRONTO: "p", renomeacao.BLOQUEADO: "e",
               renomeacao.ERRO: "e", renomeacao.RENOMEADO: "s", renomeacao.IGNORADO: "n"}


def _pref(chave: str, padrao: Any) -> Any:
    try:
        return preferencias.obter(chave, padrao)
    except Exception:  # noqa: BLE001 - sem banco local, o padrão
        return padrao


def _definir(chave: str, valor: Any) -> None:
    with contextlib.suppress(Exception):
        preferencias.definir(chave, valor)


def ppm_para_bmp(ppm: bytes) -> bytes:
    """PPM (P6, 8 bits) → BMP de 24 bits: o navegador mostra BMP sem biblioteca extra."""
    partes, posicao = [], 0
    while len(partes) < 4:
        while ppm[posicao:posicao + 1].isspace():
            posicao += 1
        if ppm[posicao:posicao + 1] == b"#":
            posicao = ppm.index(b"\n", posicao) + 1
            continue
        fim = posicao
        while not ppm[fim:fim + 1].isspace():
            fim += 1
        partes.append(ppm[posicao:fim])
        posicao = fim
    largura, altura = int(partes[1]), int(partes[2])
    pixels = ppm[posicao + 1:posicao + 1 + largura * altura * 3]
    preenchimento = (4 - (largura * 3) % 4) % 4
    linhas = []
    for y in range(altura - 1, -1, -1):  # BMP guarda de baixo para cima, em BGR
        linha = bytearray(pixels[y * largura * 3:(y + 1) * largura * 3])
        linha[0::3], linha[2::3] = linha[2::3], linha[0::3]
        linhas.append(bytes(linha) + b"\0" * preenchimento)
    corpo = b"".join(linhas)
    cabecalho = struct.pack("<2sIHHI", b"BM", 54 + len(corpo), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, largura, altura, 1, 24, 0, len(corpo), 2835, 2835,
                       0, 0)
    return cabecalho + info + corpo


def _travado(metodo):
    """Uma chamada por vez na lista: o pywebview roda cada chamada do JS numa thread, e o
    planejar() de uma edição não pode correr junto com a leitura do estado de outra."""
    @functools.wraps(metodo)
    def envolto(self, *args, **kwargs):
        with self._trava_pdf:
            return metodo(self, *args, **kwargs)
    return envolto


class RenomearPdf:
    def _iniciar_renomear(self) -> None:
        self._trava_pdf = threading.RLock()
        from spta.interface import pdf_modelo

        self._pdfs: list[ItemPdf] = []
        self._memoria = pdf_modelo.Memoria()
        self._padroes = pdf_modelo.compilar_padroes(_pref(P_PADROES, None))
        self._texto_pdf: dict[str, dict[str, list[str]]] = {}
        self._tarefa_pdf = TarefaEmSegundoPlano()
        self._acomp_pdf = None
        self._prontos_pdf: list[ItemPdf] = []
        self._inicio_pdf = 0.0
        self._rodape_pdf = ""
        self._memoria_carregada = False

    # ------------------------------------------------------------------ apoio
    @staticmethod
    def _caminho_atual(item: ItemPdf) -> Path:
        if item.situacao == renomeacao.RENOMEADO and item.destino is not None:
            return item.destino
        return item.origem

    @staticmethod
    def _tamanho(caminho: Path) -> str:
        try:
            tamanho = caminho.stat().st_size
        except OSError:
            return "arquivo não encontrado"
        if tamanho < 1024 * 1024:
            return f"{max(1, round(tamanho / 1024))} KB"
        return f"{tamanho / (1024 * 1024):.1f} MB".replace(".", ",")

    def _item(self, indice: int) -> ItemPdf | None:
        indice = int(indice)
        return self._pdfs[indice] if 0 <= indice < len(self._pdfs) else None

    def _alvos(self, indices: list[int] | None) -> list[ItemPdf]:
        return [i for i in (self._item(n) for n in (indices or [])) if i is not None]

    def _carregar_memoria(self) -> None:
        if self._memoria_carregada:
            return
        self._memoria_carregada = True
        from spta import historico

        with contextlib.suppress(Exception):  # sem histórico, sem sugestões
            self._memoria.registrar_varios(historico.empresas_e_contratos())

    def _previa(self, item: ItemPdf) -> dict[str, Any]:
        from spta.interface.componentes.partes_nome import LIMITE, PERTO_DO_LIMITE

        if item.situacao == renomeacao.RENOMEADO and item.destino is not None:
            return {"partes": [["", item.destino.name, True]], "nome": item.destino.name,
                    "info": f"Renomeado. Nome anterior: {item.origem.name}",
                    "alerta": ["s", "Renomeado nesta sessão (pode ser desfeito)."]}
        partes = renomeacao.partes_do_nome(item.dados)
        completo = all(p for _c, _t, p in partes)
        nome = "".join(t for _c, t, _p in partes)
        caminho = len(str(item.origem.parent / nome))
        faltam = [renomeacao.ROTULOS_CAMPOS[c].lower() for c, _t, p in partes if c and not p]
        info = f"{len(nome)} caracteres · caminho completo: {caminho} de {LIMITE}"
        if faltam:
            info = f"Falta: {', '.join(faltam)} · " + info
        alerta = ["", ""]
        if item.situacao == renomeacao.BLOQUEADO and item.motivo:
            alerta = ["e", f"Bloqueado: {item.motivo}"]
        elif item.situacao == renomeacao.ERRO and item.motivo:
            alerta = ["e", f"Erro: {item.motivo}"]
        elif item.situacao == renomeacao.IGNORADO:
            alerta = ["n", "O arquivo já tem este nome: nada a renomear."]
        elif caminho > PERTO_DO_LIMITE:
            alerta = ["a", f"Perto do limite de {LIMITE} caracteres do Windows para o caminho "
                           f"completo."]
        return {"partes": [list(p) for p in partes], "nome": nome if completo else "",
                "info": info, "alerta": alerta}

    def _item_js(self, indice: int, item: ItemPdf) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        renomeado = item.situacao == renomeacao.RENOMEADO
        sugestoes = {} if renomeado else pdf_modelo.sugestoes_pendentes(
            item, pdf_modelo.sugerir_do_nome(item.origem.name, self._padroes))
        caminho = self._caminho_atual(item)
        achados = self._texto_pdf.get(pdf_modelo.chave_caminho(caminho)) or {}
        return {"i": indice, "nome": item.origem.name, "atual": caminho.name,
                "caminho": str(caminho), "pasta": str(caminho.parent),
                "info": f"{caminho.parent}  ·  {self._tamanho(caminho)}",
                "dados": {c: getattr(item.dados, c) for c in CAMPOS},
                "situacao": pdf_modelo.ROTULOS_STATUS.get(item.situacao, item.situacao),
                "s": SITUACAO_JS.get(item.situacao, "n"), "motivo": item.motivo,
                "categoria": pdf_modelo.categoria(item), "editavel": not renomeado,
                "novo": item.destino.name if item.destino else "",
                "faltando": sorted(pdf_modelo.campos_faltando(item)),
                "invalidos": pdf_modelo.campos_invalidos(item), "sugestoes": sugestoes,
                "conteudo": {c: achados.get(c, [])[:2] for c in ("nota_fiscal", "contrato")}
                | {"cnpj": achados.get("cnpj", [])[:1]},
                "busca": " ".join([item.origem.name, *(getattr(item.dados, c) for c in CAMPOS),
                                   item.destino.name if item.destino else ""]).lower(),
                "previa": self._previa(item)}

    def _rodape(self, contagem: dict[str, int]) -> str:
        from spta.interface import pdf_modelo

        if self._rodape_pdf:
            return self._rodape_pdf
        if not self._pdfs:
            return "Carregue PDFs para começar: botões acima, arrastar ou últimos usados."
        texto = (f"{contagem[pdf_modelo.PRONTOS]} pronto(s) · "
                 f"{contagem[pdf_modelo.INCOMPLETOS]} incompleto(s) · "
                 f"{contagem[pdf_modelo.BLOQUEADOS]} bloqueado(s) · "
                 f"{contagem[pdf_modelo.RENOMEADOS]} renomeado(s).")
        return texto if contagem[pdf_modelo.RENOMEADOS] else texto[:-1] + ". Nada foi " \
                                                                          "alterado ainda."

    def _desfazivel(self) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        try:
            execucao = pdf_modelo.ultima_renomeacao_desfazivel()
        except Exception:  # noqa: BLE001
            execucao = None
        if execucao is None:
            return {"id": "", "dica": "Nenhuma renomeação de PDF para desfazer."}
        quando = execucao.iniciada_em.strftime("%d/%m/%Y %H:%M") if getattr(
            execucao, "iniciada_em", None) else ""
        return {"id": execucao.id, "dica": f"Devolve os nomes anteriores da renomeação de "
                                           f"{quando} ({execucao.processados} PDF(s)) (Ctrl+Z)"}

    # ------------------------------------------------------------------ estado
    @_travado
    def pdf_estado(self) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        self._carregar_memoria()
        contagem = pdf_modelo.contar(self._pdfs)
        prontos = sum(1 for i in self._pdfs if i.pronto)
        filtro = _pref(P_FILTRO, pdf_modelo.TODOS)
        return {"itens": [self._item_js(n, i) for n, i in enumerate(self._pdfs)],
                "contagem": contagem, "legendas": LEGENDAS, "prontos": prontos,
                "filtros": [[f, pdf_modelo.ROTULOS_FILTRO[f]] for f in pdf_modelo.FILTROS],
                "filtro": filtro if filtro in pdf_modelo.FILTROS else pdf_modelo.TODOS,
                "subpastas": bool(_pref(P_SUBPASTAS, False)),
                "auto": bool(_pref(P_AUTO, False)), "rodando": self._tarefa_pdf.rodando,
                "rodape": self._rodape(contagem), "desfazer": self._desfazivel(),
                "dica_renomear": (f"Renomear {prontos} PDF(s) pronto(s) (Ctrl+Enter)"
                                  if prontos else DICA_RENOMEAR_DESABILITADO),
                "recentes": self._recentes_pdf(),
                "tem_dados": pdf_modelo.tem_dados(self._pdfs),
                "campos": [[c, renomeacao.ROTULOS_CAMPOS[c]] for c in CAMPOS],
                "padrao": renomeacao.DESCRICAO_PADRAO}

    @staticmethod
    def _recentes_pdf() -> list[str]:
        try:
            return preferencias.ultimas_pastas(P_ULTIMAS)
        except Exception:  # noqa: BLE001
            return []

    def pdf_preferencia(self, chave: str, valor: Any) -> None:
        nomes = {"filtro": P_FILTRO, "subpastas": P_SUBPASTAS, "auto": P_AUTO}
        if chave in nomes:
            _definir(nomes[chave], valor)

    # ------------------------------------------------------------------ carregar
    @_travado
    def pdf_adicionar(self, caminhos: list[str]) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        if self._tarefa_pdf.rodando:
            return {"aviso": "Aguarde a operação em andamento terminar para adicionar PDFs."}
        pastas = [c for c in caminhos if Path(c).is_dir()] or [str(Path(c).parent)
                                                               for c in caminhos[:1]]
        with contextlib.suppress(Exception):
            preferencias.registrar_pastas(pastas, P_ULTIMAS)
        entrada = pdf_modelo.expandir_entrada(caminhos, [i.origem for i in self._pdfs],
                                              bool(_pref(P_SUBPASTAS, False)))
        novos = renomeacao.carregar(entrada.pdfs) if entrada.pdfs else []
        resposta: dict[str, Any] = {"ignorados": pdf_modelo.descrever_entrada(entrada)}
        if not novos:
            if not entrada.ignorados and not entrada.repetidos:
                resposta["aviso"] = "Nenhum PDF encontrado na seleção."
            return resposta
        if _pref(P_AUTO, False):
            for item in novos:
                if sugestoes := pdf_modelo.sugerir_do_nome(item.origem.name, self._padroes):
                    item.dados = DadosPdf(**sugestoes)
        inicio = len(self._pdfs)
        self._pdfs.extend(novos)
        renomeacao.planejar(self._pdfs)
        primeiro = next((n for n, i in enumerate(novos) if i.situacao == renomeacao.PENDENTE), 0)
        self._rodape_pdf = ""
        return {**resposta, "mensagem": f"{len(novos)} PDF(s) adicionado(s) à lista.",
                "atual": inicio + primeiro}

    @_travado
    def pdf_limpar(self) -> None:
        if not self._tarefa_pdf.rodando:
            self._pdfs, self._rodape_pdf = [], ""

    @_travado
    def pdf_remover(self, indices: list[int]) -> dict[str, str]:
        alvos = {id(i) for i in self._alvos(indices)}
        if not alvos or self._tarefa_pdf.rodando:
            return {}
        self._pdfs = [i for i in self._pdfs if id(i) not in alvos]
        renomeacao.planejar(self._pdfs)  # um conflito de nome pode ter sumido
        return {"mensagem": f"{len(alvos)} PDF(s) removido(s) da lista (nada foi apagado do "
                            f"disco)."}

    @_travado
    def pdf_reavaliar(self) -> dict[str, str]:
        if not self._tarefa_pdf.rodando:
            renomeacao.planejar(self._pdfs)
        return {"mensagem": "Lista conferida de novo com o disco."}

    # ------------------------------------------------------------------ preencher
    @_travado
    def pdf_editar(self, indice: int, campo: str, valor: str) -> dict[str, str]:
        """Grava o valor digitado. Como a tela antiga: o que o campo não aceita (letras na NF,
        símbolos na empresa) sai pela mesma regra do colar, com a explicação."""
        item = self._item(indice)
        if item is None or campo not in CAMPOS or item.situacao == renomeacao.RENOMEADO:
            return {}
        motivo = ""
        if not renomeacao.texto_permitido(campo, valor):
            valor, motivo = renomeacao.limpar_texto(campo, valor)
        if campo == "empresa":
            valor = valor.upper()
        item.dados = DadosPdf(**{**vars(item.dados), campo: valor})
        renomeacao.planejar(self._pdfs)
        return {"valor": valor, "motivo": motivo}

    @_travado
    def pdf_aplicar_lote(self, valores: dict[str, str], todos: bool, indices: list[int],
                         so_vazios: bool = False, confirmado: bool = False) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        valores = {c: v for c, v in valores.items() if c in CAMPOS and v}
        if not valores:
            return {}
        alvos = self._pdfs if todos else self._alvos(indices)
        plano = pdf_modelo.planejar_aplicacao(alvos, valores, so_vazios)
        if not plano.afetados:
            return {"mensagem": "Nenhum PDF seria alterado (os valores já são esses)."}
        descricao = ", ".join(f"{renomeacao.ROTULOS_CAMPOS[c].lower()} \"{v}\""
                              for c, v in valores.items())
        if plano.sobrescritos and not confirmado:
            return {"confirmar": f"Aplicar {descricao} em {len(plano.afetados)} PDF(s)?\n\n"
                                 f"{plano.sobrescritos} valor(es) já preenchido(s) será(ão) "
                                 f"substituído(s)."}
        quantidade = pdf_modelo.aplicar(alvos, valores, so_vazios)
        renomeacao.planejar(self._pdfs)
        return {"mensagem": f"{descricao.capitalize()} aplicado(s) em {quantidade} PDF(s)."}

    @_travado
    def pdf_preencher_para_baixo(self, campo: str, ordem: list[int], marcados: list[int],
                                 confirmado: bool = False) -> dict[str, Any]:
        from spta.interface import pdf_modelo

        campo = campo if campo in CAMPOS else "empresa"
        plano = pdf_modelo.preencher_para_baixo(self._alvos(ordem), self._alvos(marcados), campo)
        nome = renomeacao.ROTULOS_CAMPOS[campo]
        if plano is None or not plano.afetados:
            return {"mensagem": f"Nada a copiar em {nome}: marque as linhas (a de cima tem o "
                                f"valor) ou fique numa linha abaixo de uma preenchida."}
        if plano.sobrescritos and not confirmado:
            return {"confirmar": f"Copiar {nome} para {len(plano.afetados)} PDF(s)?\n\n"
                                 f"{plano.sobrescritos} valor(es) já preenchido(s) será(ão) "
                                 f"substituído(s)."}
        pdf_modelo.aplicar(plano.afetados, {campo: plano.valor})
        renomeacao.planejar(self._pdfs)
        return {"mensagem": f"{nome}: \"{plano.valor}\" copiado para {len(plano.afetados)} "
                            f"PDF(s)."}

    @_travado
    def pdf_sugestoes_lote(self, indices: list[int]) -> dict[str, str]:
        from spta.interface import pdf_modelo

        alterados = 0
        for item in self._alvos(indices) if indices else self._pdfs:
            if item.situacao == renomeacao.RENOMEADO:
                continue
            sugestoes = pdf_modelo.sugerir_do_nome(item.origem.name, self._padroes)
            vazios = {c: v for c, v in sugestoes.items() if not getattr(item.dados, c).strip()}
            if vazios:
                item.dados = DadosPdf(**{**vars(item.dados), **vazios})
                alterados += 1
        renomeacao.planejar(self._pdfs)
        return {"mensagem": f"Sugestões do nome usadas em {alterados} PDF(s)." if alterados
                else "Nenhuma sugestão nova encontrada nos nomes dos arquivos."}

    def pdf_memoria(self, campo: str, prefixo: str, empresa: str = "") -> list[str]:
        self._carregar_memoria()
        if campo == "empresa":
            return self._memoria.empresas(prefixo)
        if campo == "contrato":
            return self._memoria.contratos_de(empresa, prefixo)
        return []

    # ------------------------------------------------------------------ planilha
    @_travado
    def pdf_importar_planilha(self, caminho: str, confirmado: bool = False) -> dict[str, Any]:
        from spta import planilha
        from spta.interface import pdf_modelo

        if not self._pdfs:
            return {"aviso": "Carregue os PDFs antes de importar os dados da planilha."}
        try:
            linhas = planilha.ler(caminho)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível ler a planilha:\n\n{erro}"}
        plano = pdf_modelo.planejar_importacao(self._pdfs, linhas)
        if plano.erro:
            return {"erro": f"Não foi possível usar a planilha {Path(caminho).name}:\n\n"
                            f"{plano.erro}."}
        if not plano.preenchidos:
            return {"aviso": "Nenhuma linha da planilha corresponde aos PDFs da lista (a "
                             "correspondência é pelo nome do arquivo)."
                             + self._lista_curta("Não encontrados", plano.nao_encontrados)}
        if plano.sobrescritos and not confirmado:
            return {"confirmar": f"A planilha vai preencher {len(plano.preenchidos)} PDF(s) e "
                                 f"trocar {plano.sobrescritos} valor(es) já digitado(s).\n\n"
                                 f"Continuar?"}
        quantidade = pdf_modelo.aplicar_importacao(plano)
        renomeacao.planejar(self._pdfs)
        return {"mensagem": f"{quantidade} PDF(s) preenchido(s) pela planilha.\n"
                            f"{len(plano.nao_encontrados)} linha(s) sem PDF correspondente na "
                            f"lista.\n{plano.sem_linha} PDF(s) da lista sem linha na planilha."
                            + self._lista_curta("Não encontrados", plano.nao_encontrados)
                            + self._lista_curta("Valores ajustados", plano.ajustes)}

    @staticmethod
    def _lista_curta(titulo: str, nomes: list[str], limite: int = 8) -> str:
        if not nomes:
            return ""
        linhas = "\n".join(f"• {n}" for n in nomes[:limite])
        resto = f"\n• ... e mais {len(nomes) - limite}" if len(nomes) > limite else ""
        return f"\n\n{titulo}:\n{linhas}{resto}"

    # ------------------------------------------------------------------ visualizar
    def pdf_visualizar(self, indice: int) -> dict[str, Any]:
        from spta.interface import pdf_modelo
        from spta.interface import visualizacao_pdf as visualizacao

        item = self._item(indice)
        if item is None:
            return {"texto": ""}
        if not visualizacao.disponivel():
            return {"texto": visualizacao.MENSAGEM_SEM_BIBLIOTECA}
        caminho = self._caminho_atual(item)
        resultado = visualizacao.gerar(caminho, LARGURA_PREVIA_PDF)
        if resultado.texto:
            self._texto_pdf[pdf_modelo.chave_caminho(caminho)] = pdf_modelo.sugestoes_do_texto(
                resultado.texto)
        if resultado.erro or not resultado.ppm:
            return {"texto": resultado.erro or "Sem visualização"}
        imagem = base64.b64encode(ppm_para_bmp(resultado.ppm)).decode("ascii")
        return {"imagem": f"data:image/bmp;base64,{imagem}",
                "texto": f"Página 1 de {resultado.paginas}. Para ver tudo, use \"Abrir PDF\"."}

    # ------------------------------------------------------------------ renomear
    @_travado
    def pdf_confirmacao(self) -> dict[str, Any]:
        from spta.interface import pdf_modelo
        from spta.interface.componentes.janela_confirmar_pdf import LOTE_PEQUENO

        prontos = [i for i in self._pdfs if i.pronto]
        if not prontos:
            return {"erro": DICA_RENOMEAR_DESABILITADO}
        avisos = []
        if duplicados := sum(1 for i in prontos if i.duplicidade):
            avisos.append(f"{duplicados} PDF(s) com conteúdo idêntico a outro já renomeado ou "
                          f"a outro desta lista.")
        longos = sum(1 for i in prontos if i.destino and len(str(i.destino))
                     > renomeacao.LIMITE_CAMINHO_WINDOWS - 25)
        if longos:
            avisos.append(f"{longos} PDF(s) com caminho perto do limite de "
                          f"{renomeacao.LIMITE_CAMINHO_WINDOWS} caracteres do Windows.")
        contagem = pdf_modelo.contar(self._pdfs)
        if contagem[pdf_modelo.INCOMPLETOS] or contagem[pdf_modelo.BLOQUEADOS]:
            avisos.append(f"{contagem[pdf_modelo.INCOMPLETOS]} incompleto(s) e "
                          f"{contagem[pdf_modelo.BLOQUEADOS]} bloqueado(s) NÃO serão "
                          f"renomeados.")
        pequeno = len(prontos) <= LOTE_PEQUENO
        return {"linhas": [[i.origem.name, i.destino.name if i.destino else ""]
                           for i in prontos],
                "avisos": avisos, "pequeno": pequeno,
                "pular": pequeno and bool(_pref(P_SEM_CONFIRMAR, False)) and not avisos}

    @_travado
    def pdf_renomear_iniciar(self, nao_mostrar: bool = False) -> dict[str, Any]:
        from spta.interface.progresso import Acompanhamento

        prontos = [i for i in self._pdfs if i.pronto]
        if not prontos or self._tarefa_pdf.rodando:
            return {"erro": DICA_RENOMEAR_DESABILITADO}
        if nao_mostrar:
            _definir(P_SEM_CONFIRMAR, True)
        acompanhamento = Acompanhamento()
        self._acomp_pdf, self._prontos_pdf = acompanhamento, prontos
        self._inicio_pdf = time.monotonic()
        itens = self._pdfs
        self._tarefa_pdf.iniciar(lambda: renomeacao.renomear(
            itens, ao_progredir=acompanhamento.informar,
            cancelado=lambda: acompanhamento.cancelado))
        return {}

    def pdf_cancelar(self) -> None:
        if self._acomp_pdf is not None and self._tarefa_pdf.rodando:
            self._acomp_pdf.cancelar()

    @_travado
    def pdf_progresso(self) -> dict[str, Any]:
        from spta.interface.progresso import texto_progresso
        from spta.interface.resumo_pdf import ResumoPdf

        acompanhamento = self._acomp_pdf
        if self._tarefa_pdf.rodando and acompanhamento is not None:
            retrato = acompanhamento.ler()
            if acompanhamento.cancelado:
                texto = "Cancelando…"
            else:
                texto = texto_progresso(retrato) if retrato.total else "Preparando…"
                if retrato.arquivo:
                    texto += f" · {retrato.arquivo}"
            return {"rodando": True, "fracao": retrato.fracao, "texto": texto[:90]}
        if acompanhamento is None:
            return {"rodando": False}
        self._acomp_pdf = None
        renomeacao.planejar(self._pdfs)
        if (erro := self._tarefa_pdf.erro) is not None:
            return {"rodando": False, "erro": f"Ocorreu um erro:\n\n{erro}\n\nNenhum arquivo foi "
                                              f"alterado além dos já indicados como renomeados. "
                                              f"Consulte o Histórico e os Logs."}
        resultado = self._tarefa_pdf.resultado
        prontos = self._prontos_pdf
        self._memoria.registrar_varios((i.dados.normalizados().empresa,
                                        i.dados.normalizados().contrato)
                                       for i in prontos if i.situacao == renomeacao.RENOMEADO)
        resumo = ResumoPdf(tuple(prontos), time.monotonic() - self._inicio_pdf,
                           resultado.execucao_id, resultado.cancelado,
                           tuple(resultado.falhas_de_registro))
        self._rodape_pdf = f"Última renomeação: {resumo.frase()}"
        return {"rodando": False, "resumo": {
            "titulo": resumo.titulo, "tipo": resumo.tipo, "frase": resumo.frase(),
            "contagens": [list(c) for c in resumo.contagens()],
            "problemas": [list(p) for p in resumo.linhas_problema()],
            "cancelado_texto": resumo.texto_cancelado if resumo.cancelado else "",
            "pastas": [str(p) for p in resumo.pastas], "execucao_id": resumo.execucao_id,
            "falhas": list(resumo.falhas_de_registro)}}

    # ------------------------------------------------------------------ desfazer
    def pdf_desfazer_planejar(self) -> dict[str, Any]:
        from spta import desfazer

        execucao_id = self._desfazivel()["id"]
        if not execucao_id:
            return {"aviso": "Nenhuma renomeação de PDF para desfazer."}
        try:
            plano = desfazer.planejar(execucao_id)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível conferir a renomeação:\n\n{erro}"}
        if not plano.permitido:
            motivos = "\n".join(f"• {motivo}" for motivo in plano.bloqueios[:15])
            return {"erro": f"Não foi possível desfazer: estes arquivos foram movidos, alterados "
                            f"ou o nome antigo já está em uso:\n\n{motivos}\n\nNenhum arquivo foi "
                            f"alterado (o desfazer é tudo ou nada)."}
        return {"id": execucao_id, "linhas": [list(x) for x in plano.linhas_confirmacao()]}

    @_travado
    def pdf_desfazer_executar(self, execucao_id: str) -> dict[str, Any]:
        from spta import desfazer
        from spta.interface import pdf_modelo

        try:
            plano = desfazer.planejar(execucao_id)
            resultado = desfazer.executar(execucao_id)
        except Exception as erro:  # noqa: BLE001
            return {"erro": f"Não foi possível desfazer: {erro}\n\nConsulte o Histórico."}
        devolvidos = {pdf_modelo.chave_caminho(op.caminho_original) for op in plano.operacoes}
        for item in self._pdfs:  # os da lista voltam a ser editáveis, com o nome antigo
            if (item.situacao == renomeacao.RENOMEADO
                    and pdf_modelo.chave_caminho(item.origem) in devolvidos):
                item.situacao = renomeacao.PENDENTE
        renomeacao.planejar(self._pdfs)
        self._rodape_pdf = ""
        if resultado.erros:
            detalhes = "\n".join(f"• {erro}" for erro in resultado.erros[:10])
            return {"erro": f"{resultado.desfeitos} PDF(s) voltaram ao nome anterior, mas houve "
                            f"erro em {len(resultado.erros)}:\n\n{detalhes}\n\nRegistrado no "
                            f"Histórico."}
        return {"mensagem": f"Renomeação desfeita: {resultado.desfeitos} PDF(s) com o nome "
                            f"anterior."}
