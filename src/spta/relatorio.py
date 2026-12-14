"""=================================================================================================
 *  SPTA | relatorio — log CSV de cada execução (origem → destino)
 *  gravar_log → SPTA_log_AAAAMMDD_HHMMSS.csv na pasta processada (separador ;, utf-8-sig)
 *  ============================================================================================ """
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from spta.dominio import ItemPlano
from spta.exportacao import celula_segura

PREFIXO_LOG = "SPTA_log_"
CABECALHO = ["arquivo_original", "arquivo_novo", "layout", "status", "avisos"]
SEPARADOR_CSV = ";"  # padrão do Excel em português
SEPARADOR_AVISOS = " | "


def gravar_log(raiz: Path, plano: list[ItemPlano]) -> Path:
    caminho = raiz / f"{PREFIXO_LOG}{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(caminho, "w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.writer(arquivo, delimiter=SEPARADOR_CSV)
        escritor.writerow(CABECALHO)
        for item in plano:
            escritor.writerow([celula_segura(str(v)) for v in (
                item.origem, item.destino or "", item.layout, item.descricao_status,
                SEPARADOR_AVISOS.join(item.avisos))])
    return caminho
