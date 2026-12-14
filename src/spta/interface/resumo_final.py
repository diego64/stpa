"""=================================================================================================
 *  SPTA | interface/resumo_final — números e CSV do resumo mostrado ao fim do processamento
 *  ResumoFinal  → contagens (processados, copiados, erros, bloqueados, não executados por
 *                 cancelamento, com aviso), duração, logs e ID no Histórico
 *  gravar_csv   → uma linha por item, separador ";" e UTF-8 com BOM (abre direto no Excel)
 *  Obs: regras puras (sem Tk); a janela fica em componentes/janela_resumo.
 *  ============================================================================================ """
from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from spta.dominio import ItemPlano, Status
from spta.exportacao import celula_segura
from spta.interface.apresentacao import SEPARADOR_AVISOS, alertas
from spta.interface.progresso import texto_duracao

SEPARADOR_CSV = ";"  # padrão do Excel em português
CABECALHO_CSV = ("Arquivo original", "Caminho de origem", "Novo caminho", "Layout",
                 "Agência", "Conta", "Status", "Detalhe", "Validação", "Avisos", "SHA-256")
PREFIXO_CSV = "SPTA_resumo_"


@dataclass(frozen=True)
class ResumoFinal:
    itens: tuple[ItemPlano, ...]
    duracao_s: float
    logs: tuple[Path, ...] = ()
    execucao_id: str = ""
    cancelado: bool = False
    falhas_de_registro: tuple[str, ...] = field(default_factory=tuple)

    def _contar(self, *status: Status) -> int:
        return sum(1 for item in self.itens if item.status in status)

    @property
    def movidos(self) -> int:
        return self._contar(Status.MOVIDO)

    @property
    def copiados(self) -> int:
        return self._contar(Status.COPIADO)

    @property
    def concluidos(self) -> int:
        return self.movidos + self.copiados

    @property
    def erros(self) -> int:
        return self._contar(Status.ERRO)

    @property
    def bloqueados(self) -> int:
        return self._contar(Status.BLOQUEADO)

    @property
    def ignorados(self) -> int:
        return self._contar(Status.IGNORADO)

    @property
    def nao_executados(self) -> int:
        return sum(1 for item in self.itens if item.pronto)

    @property
    def com_aviso(self) -> int:
        return sum(1 for item in self.itens if item.concluido and alertas(item))

    @property
    def problemas(self) -> list[ItemPlano]:
        """Itens que pedem atenção: primeiro erros e bloqueios, depois (se cancelado) os não
        executados."""
        graves = [item for item in self.itens if item.status in (Status.ERRO, Status.BLOQUEADO)]
        return graves + [item for item in self.itens if item.pronto]

    texto_cancelado = ("Os arquivos já organizados ficaram no destino. Os não executados "
                       "continuam na pasta de origem: selecione-a de novo para continuar.")

    def linhas_problema(self) -> list[tuple[str, str]]:
        """(situação, texto) de cada item que pede atenção, para a janela de resumo."""
        return [("NÃO EXECUTADO" if item.pronto else item.status.value,
                 item.origem.name + (f" — {item.detalhe}" if item.detalhe else ""))
                for item in self.problemas]

    def gravar_csv(self, caminho: Path) -> int:
        return gravar_csv(caminho, self.itens)

    def nome_csv(self) -> str:
        return nome_sugerido()

    @property
    def titulo(self) -> str:
        if self.cancelado:
            return "Processamento cancelado"
        if self.erros or self.bloqueados:
            return "Processamento concluído com erros"
        if self.com_aviso:
            return "Processamento concluído com avisos"
        return "Processamento concluído"

    @property
    def tipo(self) -> str:
        """Tipo do aviso flutuante: sucesso | aviso | erro."""
        if self.erros or self.bloqueados:
            return "erro"
        return "aviso" if self.cancelado or self.com_aviso else "sucesso"

    def frase(self) -> str:
        """Uma linha para o rodapé e o aviso flutuante."""
        partes = [f"{self.concluidos} processado(s)"]
        if self.erros + self.bloqueados:
            partes.append(f"{self.erros + self.bloqueados} com erro/bloqueado(s)")
        if self.com_aviso:
            partes.append(f"{self.com_aviso} com aviso")
        if self.cancelado:
            partes.append(f"{self.nao_executados} não executado(s)")
        return " · ".join(partes) + f" · {texto_duracao(self.duracao_s)}"

    def contagens(self) -> list[tuple[str, int, str]]:
        """(rótulo, valor, paleta) para os cartões do resumo."""
        linhas = [("Processados", self.movidos, "verde"),
                  ("Copiados (várias contas)", self.copiados, "verde"),
                  ("Erros", self.erros, "vermelho"),
                  ("Bloqueados", self.bloqueados, "vermelho"),
                  ("Com aviso", self.com_aviso, "laranja")]
        if self.ignorados:
            linhas.append(("Ignorados", self.ignorados, "cinza"))
        if self.cancelado:
            linhas.append(("Não executados", self.nao_executados, "laranja"))
        return linhas


def linha_csv(item: ItemPlano) -> list[str]:
    return [item.origem.name, str(item.origem), str(item.destino or ""), item.layout,
            item.conta.agencia if item.conta else "", item.conta.numero if item.conta else "",
            item.status.value, item.detalhe, item.validacao,
            SEPARADOR_AVISOS.join(item.avisos), item.hash_sha256 or ""]


def gravar_csv(caminho: Path, itens: Iterable[ItemPlano]) -> int:
    """Grava o CSV e devolve quantas linhas de itens foram escritas."""
    quantidade = 0
    with open(caminho, "w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.writer(arquivo, delimiter=SEPARADOR_CSV)
        escritor.writerow(CABECALHO_CSV)
        for item in itens:
            escritor.writerow([celula_segura(v) for v in linha_csv(item)])
            quantidade += 1
    return quantidade


def nome_sugerido(agora: datetime | None = None) -> str:
    return f"{PREFIXO_CSV}{(agora or datetime.now()):%Y%m%d_%H%M%S}.csv"
