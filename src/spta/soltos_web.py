"""=================================================================================================
 *  SPTA | soltos_web — o que entra na lista quando arquivos/pastas são soltos na interface web
 *  Formatos  → .rem, .ret, .cnab e .txt (qualquer caixa), os mesmos da dropzone da referência
 *  Tamanho   → até 100 MB por arquivo; acima disso é recusado com o tamanho e o limite
 *  Pastas    → só os arquivos da própria pasta; com "Incluir subpastas", as subpastas também.
 *              Sem a opção, informa quantas subpastas ficaram de fora
 *  Repetidos → o mesmo caminho (sem diferenciar maiúsculas no Windows) entra uma vez só
 *  Mensagem  → resumo em português para o rodapé: quantos entraram, recusados e o motivo
 *  Obs: só LÊ nomes e tamanhos (nada é aberto, copiado ou movido). A leitura e a validação do
 *       conteúdo continuam com as regras existentes (spta.servico), na etapa de análise.
 *  ============================================================================================ """
from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

EXTENSOES_ACEITAS = (".rem", ".ret", ".cnab", ".txt")
LIMITE_MB = 100
LIMITE_BYTES = LIMITE_MB * 1024 * 1024
MOSTRAR_RECUSADOS = 3

MOTIVO_FORMATO = "formato não aceito; use .rem, .ret, .cnab ou .txt"
MOTIVO_INEXISTENTE = "não encontrado"
MOTIVO_REPETIDO = "já está na lista"


def _mb(tamanho: int) -> str:
    return f"{tamanho / 1048576:.1f}".replace(".", ",") + " MB"


def motivo_tamanho(tamanho: int) -> str:
    return f"{_mb(tamanho)}; o limite é {LIMITE_MB} MB por arquivo"


@dataclass
class Soltos:
    aceitos: list[dict] = field(default_factory=list)     # {"n": nome, "c": caminho, "m": MB}
    recusados: list[dict] = field(default_factory=list)   # {"n": nome, "motivo": texto}
    outros_formatos: int = 0      # arquivos de outros formatos DENTRO de pastas soltas
    subpastas_ignoradas: int = 0  # subpastas não lidas porque "Incluir subpastas" está desmarcado

    def para_js(self) -> dict:
        return {"aceitos": self.aceitos, "recusados": self.recusados,
                "mensagem": mensagem(self)}


def _chave(caminho: Path) -> str:
    return os.path.normcase(os.path.abspath(caminho))


def _arquivos_da_pasta(pasta: Path, incluir_subpastas: bool, soltos: Soltos) -> list[Path]:
    if incluir_subpastas:
        return sorted((p for p in pasta.rglob("*") if p.is_file()), key=lambda p: str(p).lower())
    arquivos = []
    for item in sorted(pasta.iterdir(), key=lambda p: p.name.lower()):
        if item.is_dir():
            soltos.subpastas_ignoradas += 1
        elif item.is_file():
            arquivos.append(item)
    return arquivos


def classificar(caminhos: Iterable[str | Path], incluir_subpastas: bool = False,
                ja_na_lista: Iterable[str | Path] = ()) -> Soltos:
    """Separa o que pode entrar na lista do que é recusado (com o motivo)."""
    soltos = Soltos()
    vistos = {_chave(Path(c)) for c in ja_na_lista}

    def considerar(arquivo: Path, solto_direto: bool) -> None:
        if not arquivo.name.lower().endswith(EXTENSOES_ACEITAS):
            if solto_direto:
                soltos.recusados.append({"n": arquivo.name, "motivo": MOTIVO_FORMATO})
            else:
                soltos.outros_formatos += 1
            return
        chave = _chave(arquivo)
        if chave in vistos:
            soltos.recusados.append({"n": arquivo.name, "motivo": MOTIVO_REPETIDO})
            return
        try:
            tamanho = arquivo.stat().st_size
        except OSError as erro:
            soltos.recusados.append({"n": arquivo.name, "motivo": f"não foi possível ler ({erro})"})
            return
        if tamanho > LIMITE_BYTES:
            soltos.recusados.append({"n": arquivo.name, "motivo": motivo_tamanho(tamanho)})
            return
        vistos.add(chave)
        soltos.aceitos.append({"n": arquivo.name, "c": str(arquivo),
                               "m": round(tamanho / 1048576, 4)})

    for caminho in caminhos:
        caminho = Path(caminho)
        if caminho.is_dir():
            try:
                arquivos = _arquivos_da_pasta(caminho, incluir_subpastas, soltos)
            except OSError as erro:
                soltos.recusados.append({"n": caminho.name,
                                         "motivo": f"não foi possível ler a pasta ({erro})"})
                continue
            for arquivo in arquivos:
                considerar(arquivo, solto_direto=False)
        elif caminho.is_file():
            considerar(caminho, solto_direto=True)
        else:
            soltos.recusados.append({"n": caminho.name or str(caminho),
                                     "motivo": MOTIVO_INEXISTENTE})
    return soltos


def mensagem(soltos: Soltos) -> str:
    """Resumo para o rodapé (uma linha)."""
    partes = []
    total = len(soltos.aceitos)
    if total:
        partes.append(f"{total} arquivo(s) adicionado(s). Nada é alterado até clicar em "
                      f"Processar.")
    elif not soltos.recusados:
        partes.append("Nenhum arquivo .rem, .ret, .cnab ou .txt encontrado.")
    if soltos.recusados:
        itens = [f"{r['n']} ({r['motivo']})" for r in soltos.recusados[:MOSTRAR_RECUSADOS]]
        resto = len(soltos.recusados) - MOSTRAR_RECUSADOS
        if resto > 0:
            itens.append(f"e mais {resto}")
        partes.append(f"Recusado(s): {', '.join(itens)}.")
    if soltos.subpastas_ignoradas:
        partes.append(f"{soltos.subpastas_ignoradas} subpasta(s) ignorada(s): marque "
                      f"\"Incluir subpastas\" para incluí-las.")
    if soltos.outros_formatos:
        partes.append(f"{soltos.outros_formatos} arquivo(s) de outros formatos na pasta "
                      f"ficaram de fora.")
    return " ".join(partes)
