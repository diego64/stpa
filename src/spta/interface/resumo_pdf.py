"""=================================================================================================
 *  SPTA | interface/resumo_pdf — resumo ao fim de uma renomeação de PDFs (sem Tk, testável)
 *  Contagens → renomeados, bloqueados (na conferência final), com erro e não executados
 *              (cancelamento). Mesmo formato do resumo de Dados bancários (JanelaResumo)
 *  CSV       → todos os PDFs da renomeação: nome anterior, novo nome, pasta, campos, situação
 *              e motivo (separador ";" e UTF-8 com BOM, para abrir direto no Excel)
 *  ============================================================================================ """
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from spta import renomeacao
from spta.interface.pdf_modelo import ROTULOS_STATUS
from spta.interface.progresso import texto_duracao
from spta.renomeacao import ItemPdf

SEPARADOR_CSV = ";"
CABECALHO_CSV = ("Nome anterior", "Novo nome", "Pasta", "Empresa", "Contrato", "Medição",
                 "Nota fiscal", "Situação", "Motivo")
PREFIXO_CSV = "SPTA_renomear_pdf_"


@dataclass(frozen=True)
class ResumoPdf:
    itens: tuple[ItemPdf, ...]     # os PDFs que estavam prontos para renomear
    duracao_s: float
    execucao_id: str = ""
    cancelado: bool = False
    falhas_de_registro: tuple[str, ...] = field(default_factory=tuple)
    logs: tuple[Path, ...] = ()

    texto_cancelado = ("Os PDFs já renomeados ficaram com o nome novo. Os que faltaram "
                       "continuam na lista, prontos: clique em Renomear para continuar.")

    def _contar(self, *situacoes: str) -> int:
        return sum(1 for item in self.itens if item.situacao in situacoes)

    @property
    def renomeados(self) -> int:
        return self._contar(renomeacao.RENOMEADO)

    @property
    def bloqueados(self) -> int:
        return self._contar(renomeacao.BLOQUEADO)

    @property
    def erros(self) -> int:
        return self._contar(renomeacao.ERRO)

    @property
    def nao_executados(self) -> int:
        return self._contar(renomeacao.PRONTO)

    @property
    def problemas(self) -> list[ItemPdf]:
        graves = [i for i in self.itens if i.situacao in (renomeacao.ERRO, renomeacao.BLOQUEADO)]
        return graves + [i for i in self.itens if i.situacao == renomeacao.PRONTO]

    def linhas_problema(self) -> list[tuple[str, str]]:
        return [("NÃO EXECUTADO" if i.situacao == renomeacao.PRONTO
                 else ROTULOS_STATUS.get(i.situacao, i.situacao).upper(),
                 i.origem.name + (f" — {i.motivo}" if i.motivo else ""))
                for i in self.problemas]

    @property
    def titulo(self) -> str:
        if self.cancelado:
            return "Renomeação cancelada"
        if self.erros or self.bloqueados:
            return "Renomeação concluída com erros"
        return "Renomeação concluída"

    @property
    def tipo(self) -> str:
        if self.erros or self.bloqueados:
            return "erro"
        return "aviso" if self.cancelado else "sucesso"

    def frase(self) -> str:
        partes = [f"{self.renomeados} renomeado(s)", f"{self.bloqueados} bloqueado(s)",
                  f"{self.erros} com erro"]
        if self.cancelado:
            partes.append(f"{self.nao_executados} não executado(s)")
        return " · ".join(partes) + f" · {texto_duracao(self.duracao_s)}"

    def contagens(self) -> list[tuple[str, int, str]]:
        linhas = [("Renomeados", self.renomeados, "verde"),
                  ("Bloqueados", self.bloqueados, "vermelho"),
                  ("Com erro", self.erros, "vermelho")]
        if self.cancelado:
            linhas.append(("Não executados", self.nao_executados, "laranja"))
        return linhas

    @property
    def pastas(self) -> list[Path]:
        return list(dict.fromkeys(i.origem.parent for i in self.itens))

    # --- CSV ---------------------------------------------------------------- #
    def gravar_csv(self, caminho: Path) -> int:
        with open(caminho, "w", newline="", encoding="utf-8-sig") as arquivo:
            escritor = csv.writer(arquivo, delimiter=SEPARADOR_CSV)
            escritor.writerow(CABECALHO_CSV)
            for item in self.itens:
                d = item.dados.normalizados()
                escritor.writerow([item.origem.name, item.destino.name if item.destino else "",
                                   str(item.origem.parent), d.empresa, d.contrato, d.medicao,
                                   d.nota_fiscal, ROTULOS_STATUS.get(item.situacao,
                                                                     item.situacao),
                                   item.motivo])
        return len(self.itens)

    def nome_csv(self, agora: datetime | None = None) -> str:
        return f"{PREFIXO_CSV}{(agora or datetime.now()):%Y%m%d_%H%M%S}.csv"
