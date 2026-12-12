"""=================================================================================================
 *  SPTA | interface/tabela_modelo — regras puras da tabela de arquivos (sem Tk, testáveis)
 *  Colunas     → definição, larguras (mínimo + peso; a largura escolhida pelo usuário fica
 *                fixa), ordem (a seleção fica sempre na 1ª posição) e configuração salva
 *  Filtro rápido → Todos | Sucesso | Avisos | Erros, por categoria da linha
 *  Virtualização → faixa_visivel: só as linhas na tela (mais uma margem) são desenhadas
 *  Ícones      → um ícone por tipo de selo (o status não depende só da cor)
 *  Genérica    → DefinicaoTabela diz as colunas, o conteúdo de cada célula (Celula), a
 *                ordenação e o que é editável; a tabela de Dados bancários usa a padrão e a
 *                de Renomear PDF a sua. ConfigColunas guarda ordem, larguras e colunas ocultas
 *  Remoção     → remover_origem: tira da lista TODOS os itens do mesmo arquivo de origem
 *                (um arquivo com várias contas é processado junto: tirar só uma conta mudaria
 *                a regra do executor de copiar para mover)
 *  ============================================================================================ """
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spta.interface.apresentacao import LinhaTabela, TipoBadge
from spta.planejador import PlanoDaPasta


@dataclass(frozen=True)
class Coluna:
    chave: str      # atributo de LinhaTabela usado para exibir/ordenar
    titulo: str
    largura: int    # largura padrão/mínima (px base, a 100%)
    peso: float = 0  # fração do espaço que sobrar
    ocultavel: bool = False  # aparece no menu do cabeçalho para mostrar/ocultar
    oculta: bool = False     # começa oculta


@dataclass(frozen=True)
class Celula:
    """O que uma célula mostra. As cores são lidas do tema na hora de desenhar."""
    texto: str = ""
    badge: TipoBadge | None = None   # selo com ícone + texto (status)
    icone: str = ""                  # ícone antes do texto
    cor_icone: str = ""
    cor: str = ""                    # "" = cor do texto padrão
    vazia: bool = False              # mostra "—" apagado
    obrigatoria: bool = False        # campo obrigatório vazio: fundo de aviso + ícone + texto
    invalida: bool = False           # preenchida com valor inválido: ícone de erro
    dica: str = ""                   # dica fixa da célula
    dica_se_cortado: bool = False    # mostra o texto completo quando houver reticências


class DefinicaoTabela:
    """Base: diz à TabelaArquivos o que mostrar. Sobrescreva o que precisar."""
    colunas: tuple[Coluna, ...] = ()
    editaveis: frozenset[str] = frozenset()
    icone_vazio = "documentos"

    def celula(self, linha: Any, chave: str) -> Celula:
        return Celula(str(getattr(linha, chave, "")))

    def ordenar(self, linha: Any, chave: str) -> tuple:
        return (0, str(getattr(linha, chave, "")).casefold())

    def mesmo_item(self, antigo: Any, novo: Any) -> bool:
        return antigo is novo

    # edição na célula
    def pode_editar(self, linha: Any) -> bool:
        return True

    def valor_editavel(self, linha: Any, chave: str) -> str:
        return str(getattr(linha, chave, ""))

    def aceita(self, chave: str, texto: str) -> bool:
        return True

    def transformar(self, chave: str, texto: str) -> str:
        return texto

    def limpar(self, chave: str, texto: str) -> tuple[str, str]:
        """(texto aceito, explicação do que mudou) — usado ao colar."""
        return texto, ""


COLUNA_SELECAO = "selecao"
LARGURA_MINIMA_COLUNA = 48
# Mais espaço para nomes e avisos; menos para Layout, Conta e Status.
COLUNAS: tuple[Coluna, ...] = (
    Coluna(COLUNA_SELECAO, "", 40),
    Coluna("arquivo_original", "Arquivo original", 160, 3),
    Coluna("novo_nome", "Novo nome", 100, 2),
    Coluna("destino", "Destino", 90, 1),
    Coluna("layout", "Layout", 72),
    Coluna("conta", "Conta", 116),
    Coluna("validacao", "Validação", 118),
    Coluna("status", "Status", 104),
    Coluna("avisos", "Avisos", 140, 3),
)
POR_CHAVE = {c.chave: c for c in COLUNAS}

ICONE_BADGE = {TipoBadge.SUCESSO: "sucesso", TipoBadge.AVISO: "aviso", TipoBadge.ERRO: "erro",
               TipoBadge.INFO: "relogio", TipoBadge.NEUTRO: "info"}


# ------------------------------------------------------------------------ colunas
@dataclass
class ConfigColunas:
    ordem: list[str]
    larguras: dict[str, int]  # só as que o usuário ajustou (px base)
    definicao: tuple[Coluna, ...] = COLUNAS
    ocultas: set[str] = field(default_factory=set)

    @classmethod
    def padrao(cls, definicao: tuple[Coluna, ...] = COLUNAS) -> ConfigColunas:
        return cls([c.chave for c in definicao], {}, definicao,
                   {c.chave for c in definicao if c.oculta})

    @classmethod
    def de_dict(cls, dados: Any, definicao: tuple[Coluna, ...] = COLUNAS) -> ConfigColunas:
        """Lê a configuração salva tolerando valores antigos ou inválidos."""
        config = cls.padrao(definicao)
        if not isinstance(dados, dict):
            return config
        por_chave = config.por_chave
        ordem = [c for c in dados.get("ordem", []) if c in por_chave and c != COLUNA_SELECAO]
        ordem = list(dict.fromkeys(ordem))
        faltando = [c.chave for c in definicao
                    if c.chave not in ordem and c.chave != COLUNA_SELECAO]
        config.ordem = [COLUNA_SELECAO, *ordem, *faltando]
        larguras = dados.get("larguras", {})
        if isinstance(larguras, dict):
            config.larguras = {c: max(LARGURA_MINIMA_COLUNA, int(v)) for c, v in larguras.items()
                               if c in por_chave and c != COLUNA_SELECAO
                               and isinstance(v, int | float)}
        ocultas = dados.get("ocultas")
        if isinstance(ocultas, list):
            config.ocultas = {c for c in ocultas if c in por_chave and por_chave[c].ocultavel}
        return config

    def como_dict(self) -> dict:
        return {"ordem": [c for c in self.ordem if c != COLUNA_SELECAO],
                "larguras": dict(self.larguras), "ocultas": sorted(self.ocultas)}

    @property
    def por_chave(self) -> dict[str, Coluna]:
        return {c.chave: c for c in self.definicao}

    @property
    def colunas(self) -> list[Coluna]:
        """As visíveis, na ordem escolhida."""
        por_chave = self.por_chave
        return [por_chave[c] for c in self.ordem if c not in self.ocultas]

    def alternar(self, chave: str) -> bool:
        """Mostra/oculta uma coluna ocultável."""
        coluna = self.por_chave.get(chave)
        if coluna is None or not coluna.ocultavel:
            return False
        self.ocultas ^= {chave}
        return True

    def mover(self, chave: str, destino: int) -> bool:
        """Leva a coluna para a posição ``destino`` entre as visíveis (a seleção não sai da
        1ª posição). As ocultas ficam no fim da ordem."""
        visiveis = [c for c in self.ordem if c not in self.ocultas]
        if chave == COLUNA_SELECAO or chave not in visiveis:
            return False
        atual = visiveis.index(chave)
        destino = max(1, min(len(visiveis) - 1, destino))
        if destino == atual:
            return False
        visiveis.pop(atual)
        visiveis.insert(destino, chave)
        self.ordem = [*visiveis, *(c for c in self.ordem if c in self.ocultas)]
        return True


def calcular_larguras(colunas: Sequence[Coluna], larguras_usuario: dict[str, int],
                      disponivel: int, px: Callable[[float], int]) -> list[int]:
    """Largura de cada coluna em pixels de tela. As ajustadas pelo usuário ficam fixas; as
    demais recebem o mínimo e dividem a sobra pelo peso."""
    larguras = [px(larguras_usuario.get(c.chave, c.largura)) for c in colunas]
    pesos = [0 if c.chave in larguras_usuario else c.peso for c in colunas]
    sobra, total_pesos = disponivel - sum(larguras), sum(pesos)
    if sobra > 0 and total_pesos:
        extras = [int(sobra * p / total_pesos) for p in pesos]
        ultimo = max(i for i, p in enumerate(pesos) if p)
        extras[ultimo] += sobra - sum(extras)  # sem sobra de 1 px por arredondamento
        larguras = [lg + ex for lg, ex in zip(larguras, extras, strict=True)]
    return larguras


def posicao_de_soltar(larguras: Sequence[int], x: float) -> int:
    """Índice onde uma coluna arrastada até ``x`` deve entrar (pelo meio de cada coluna)."""
    inicio = 0
    for indice, largura in enumerate(larguras):
        if x < inicio + largura / 2:
            return indice
        inicio += largura
    return len(larguras)


# ------------------------------------------------------------------------ virtualização
def faixa_visivel(topo: float, altura_visivel: float, altura_linha: int, total: int,
                  margem: int = 5) -> range:
    """Linhas a desenhar para a janela [topo, topo + altura_visivel], com folga."""
    if total <= 0 or altura_linha <= 0:
        return range(0)
    primeira = max(0, int(topo // altura_linha) - margem)
    ultima = min(total, int((topo + altura_visivel) // altura_linha) + 1 + margem)
    return range(primeira, ultima)


# ------------------------------------------------------------------------ filtro rápido
TODOS, SUCESSO, AVISOS, ERROS = "todos", "sucesso", "avisos", "erros"
CATEGORIAS = (TODOS, SUCESSO, AVISOS, ERROS)
ROTULOS_CATEGORIA = {TODOS: "Todos", SUCESSO: "Sucesso", AVISOS: "Avisos", ERROS: "Erros"}
DICAS_CATEGORIA = {
    TODOS: "Mostra todos os itens.",
    SUCESSO: "Itens prontos ou processados sem nenhum aviso.",
    AVISOS: "Itens com aviso (ex.: duplicidade, validação com aviso), mas sem erro.",
    ERROS: "Itens com erro ou bloqueados pela validação.",
}


def categoria(linha: LinhaTabela) -> str:
    """'erros', 'avisos', 'sucesso' ou '' (ignorado: só aparece em Todos)."""
    if linha.badge is TipoBadge.ERRO or linha.badge_validacao is TipoBadge.ERRO:
        return ERROS
    if (linha.badge is TipoBadge.AVISO or linha.tem_alerta
            or linha.badge_validacao is TipoBadge.AVISO):
        return AVISOS
    if linha.badge in (TipoBadge.SUCESSO, TipoBadge.INFO):
        return SUCESSO
    return ""


def contar_categorias(linhas: Iterable[LinhaTabela]) -> dict[str, int]:
    contagem = dict.fromkeys(CATEGORIAS, 0)
    for linha in linhas:
        contagem[TODOS] += 1
        if cat := categoria(linha):
            contagem[cat] += 1
    return contagem


def filtrar_categoria(linhas: Iterable[LinhaTabela], escolhida: str) -> list[LinhaTabela]:
    if escolhida not in CATEGORIAS or escolhida == TODOS:
        return list(linhas)
    return [linha for linha in linhas if categoria(linha) == escolhida]


# ------------------------------------------------------------------------ ordenação
def chave_ordenacao(linha: LinhaTabela, chave: str) -> tuple:
    """Status e Validação ordenam pela gravidade (erro primeiro), depois pelo texto."""
    gravidade = {TipoBadge.ERRO: 0, TipoBadge.AVISO: 1, TipoBadge.INFO: 2,
                 TipoBadge.SUCESSO: 3, TipoBadge.NEUTRO: 4}
    if chave == "status":
        return (gravidade[linha.badge], linha.status.casefold())
    if chave == "validacao":
        return (gravidade[linha.badge_validacao], linha.validacao.casefold())
    return (0, str(getattr(linha, chave, "")).casefold())


# ------------------------------------------------------------------------ lista de planos
def remover_origem(planos: Iterable[PlanoDaPasta], origem: Path) -> list[PlanoDaPasta]:
    """Planos sem os itens de ``origem`` (planos que ficarem vazios saem da lista)."""
    resultado = []
    for plano in planos:
        itens = [item for item in plano.itens if item.origem != origem]
        if itens:
            resultado.append(PlanoDaPasta(plano.raiz, itens, plano.regra))
    return resultado


def itens_da_origem(planos: Iterable[PlanoDaPasta], origem: Path) -> int:
    return sum(1 for plano in planos for item in plano.itens if item.origem == origem)
