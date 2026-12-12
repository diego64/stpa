"""=================================================================================================
 *  SPTA | bancos — cadastro dos bancos atendidos e do modelo de arquivo de cada um
 *  Banco            → nome, sigla, código COMPE, leitores do seu modelo e padrão de nome
 *  Resultado        → igual para todos: <raiz>/MM.AAAA/DD.MM/<conta sem DV>.txt
 *  Novo banco       → crie os leitores em spta/leitores e acrescente um Banco em BANCOS
 *  Sem formato     → banco cadastrado só com o código (leitores vazios): nenhum arquivo é lido
 *  Obs: só os leitores do banco selecionado são usados; arquivos de outro banco são ignorados.
 *  ============================================================================================ """
from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from spta.dominio import Extrato
from spta.leitores import LEITORES

LeitorExtrato = Callable[[str], Extrato | None]


@dataclass(frozen=True)
class Banco:
    codigo: str                                   # identificador usado na linha de comando
    nome: str
    sigla: str                                    # usada nas mensagens ("não é extrato BB")
    compe: str                                    # código do banco na compensação
    leitores: tuple[LeitorExtrato, ...] = ()      # o "modelo de arquivo" do banco; vazio = pendente
    re_nome_arquivo: re.Pattern[str] | None = None  # nome típico; conteúdo inválido → ERRO
    extensoes: tuple[str, ...] = ("*.RET", "*.ret")  # sugeridas na seleção de arquivos
    nome_curto: str = ""                          # para espaços pequenos (ex.: barra superior)

    @property
    def rotulo(self) -> str:
        return self.nome_curto or self.nome

    @property
    def tem_formato(self) -> bool:
        """False enquanto o formato do arquivo do banco não for cadastrado."""
        return bool(self.leitores)

    @property
    def layouts(self) -> tuple[str, ...]:
        """Nomes dos layouts do modelo, na ordem em que são testados."""
        return tuple(dict.fromkeys(getattr(sys.modules[ler.__module__], "LAYOUT", ler.__module__)
                                   for ler in self.leitores))

    def identificar(self, conteudo: str) -> Extrato | None:
        for ler in self.leitores:
            if extrato := ler(conteudo):
                return extrato
        return None


# Nome dos arquivos que o BB envia: DEB<nnn>.C<id>.<AAAAMMDD + seq>.<seq>[.RET]
RE_NOME_ARQUIVO_BB = re.compile(r"^DEB\d+\.C\d+\.\d{8}\d*\.\d+(\.RET)?$", re.I)

BANCO_DO_BRASIL = Banco(
    codigo="bb", nome="Banco do Brasil", sigla="BB", compe="001", leitores=LEITORES,
    re_nome_arquivo=RE_NOME_ARQUIVO_BB)

# Itaú, Bradesco e Caixa: só o código por enquanto; o formato do arquivo ainda não foi recebido.
ITAU = Banco(codigo="itau", nome="Itaú Unibanco", sigla="Itaú", compe="341")

BRADESCO = Banco(codigo="bradesco", nome="Bradesco", sigla="Bradesco", compe="237")

CAIXA = Banco(codigo="caixa", nome="Caixa Econômica Federal", sigla="Caixa", compe="104",
              nome_curto="Caixa")

BANCOS: tuple[Banco, ...] = (BANCO_DO_BRASIL, ITAU, BRADESCO, CAIXA)
BANCO_PADRAO = BANCO_DO_BRASIL


def banco_por_codigo(codigo: str) -> Banco:
    for banco in BANCOS:
        if banco.codigo == codigo:
            return banco
    raise KeyError(f"banco desconhecido: {codigo}")
