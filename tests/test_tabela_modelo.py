"""=================================================================================================
 *  SPTA | tests/test_tabela_modelo — regras puras da tabela (Fase 4)
 *  Colunas (ordem, larguras, configuração salva), virtualização, filtro rápido, ordenação por
 *  gravidade, remoção de itens por arquivo de origem, cabeçalho TSV e campos do painel
 *  ============================================================================================ """
from __future__ import annotations

from pathlib import Path

from spta.dominio import ItemPlano, Status
from spta.interface import tabela_modelo as tm
from spta.interface.apresentacao import CABECALHO_TSV, montar_linhas
from spta.interface.componentes.painel_detalhes import campos_do_painel
from spta.planejador import PlanoDaPasta

RAIZ = Path("C:/dados")


def _item(nome: str, status: Status = Status.PRONTO, avisos=(), validacao="PRONTO",
          detalhe="") -> ItemPlano:
    destino = RAIZ / "12.2026" / f"{nome}.txt" if status is not Status.ERRO else None
    return ItemPlano(RAIZ / f"{nome}.RET", destino, "CNAB240", status, detalhe=detalhe,
                     avisos=list(avisos), validacao=validacao)


def _linhas(*itens: ItemPlano):
    return montar_linhas([PlanoDaPasta(RAIZ, list(itens))])


# --- colunas ------------------------------------------------------------------------------ #
def test_config_padrao_tem_selecao_primeiro_e_todas_as_colunas():
    config = tm.ConfigColunas.padrao()
    assert config.ordem[0] == tm.COLUNA_SELECAO
    assert sorted(config.ordem) == sorted(c.chave for c in tm.COLUNAS)


def test_config_salva_tolera_lixo_e_completa_colunas_novas():
    config = tm.ConfigColunas.de_dict({"ordem": ["avisos", "xyz", "avisos", "selecao"],
                                       "larguras": {"avisos": 10, "status": "x", "nada": 99,
                                                    "conta": 150.7}})
    assert config.ordem[:2] == [tm.COLUNA_SELECAO, "avisos"]
    assert len(config.ordem) == len(tm.COLUNAS)
    assert config.larguras == {"avisos": tm.LARGURA_MINIMA_COLUNA, "conta": 150}
    assert tm.ConfigColunas.de_dict("antigo").ordem == tm.ConfigColunas.padrao().ordem


def test_config_ida_e_volta():
    config = tm.ConfigColunas.padrao()
    config.mover("status", 1)
    config.larguras["avisos"] = 300
    copia = tm.ConfigColunas.de_dict(config.como_dict())
    assert copia.ordem == config.ordem and copia.larguras == {"avisos": 300}


def test_mover_coluna_nao_tira_a_selecao_da_primeira_posicao():
    config = tm.ConfigColunas.padrao()
    assert not config.mover(tm.COLUNA_SELECAO, 3)
    assert config.mover("avisos", 0)  # pedido para a posição 0 vira 1
    assert config.ordem[:2] == [tm.COLUNA_SELECAO, "avisos"]
    assert not config.mover("avisos", 1)  # já está lá


def test_larguras_proporcionais_e_fixas_quando_ajustadas():
    colunas = tm.ConfigColunas.padrao().colunas
    def identidade(v):
        return int(v)
    minimo = sum(c.largura for c in colunas)
    larguras = tm.calcular_larguras(colunas, {}, minimo + 900, identidade)
    assert sum(larguras) == minimo + 900  # sem sobra de arredondamento
    por_chave = dict(zip([c.chave for c in colunas], larguras, strict=True))
    minimos = {c.chave: c.largura for c in colunas}
    assert por_chave["layout"] == minimos["layout"]  # sem peso: fica no mínimo
    assert (por_chave["arquivo_original"] - minimos["arquivo_original"]
            > por_chave["destino"] - minimos["destino"])  # peso 3 > 1
    ajustadas = tm.calcular_larguras(colunas, {"avisos": 120}, minimo + 900, identidade)
    assert dict(zip([c.chave for c in colunas], ajustadas, strict=True))["avisos"] == 120
    assert tm.calcular_larguras(colunas, {}, 100, identidade) == [c.largura for c in colunas]


def test_posicao_de_soltar_pelo_meio_da_coluna():
    assert tm.posicao_de_soltar([100, 100, 100], 40) == 0
    assert tm.posicao_de_soltar([100, 100, 100], 60) == 1
    assert tm.posicao_de_soltar([100, 100, 100], 290) == 3


# --- virtualização ------------------------------------------------------------------------ #
def test_faixa_visivel_desenha_so_o_necessario():
    assert tm.faixa_visivel(0, 320, 32, 10_000, margem=0) == range(0, 11)
    faixa = tm.faixa_visivel(32 * 5000, 320, 32, 10_000, margem=5)
    assert faixa == range(4995, 5016) and len(faixa) < 30
    assert tm.faixa_visivel(0, 320, 32, 3) == range(0, 3)
    assert tm.faixa_visivel(0, 320, 32, 0) == range(0)


# --- filtro rápido ------------------------------------------------------------------------ #
def test_categorias_e_contagem():
    linhas = _linhas(
        _item("ok"),
        _item("duplicado", avisos=["Possível duplicidade: mesmo conteúdo de X"]),
        _item("validacao_aviso", validacao="AVISO"),
        _item("erro", Status.ERRO, validacao="", detalhe="layout desconhecido"),
        _item("bloqueado", Status.BLOQUEADO, validacao="BLOQUEADO"),
        _item("ignorado", Status.IGNORADO, validacao=""),
    )
    assert [tm.categoria(linha) for linha in linhas] == [
        tm.SUCESSO, tm.AVISOS, tm.AVISOS, tm.ERROS, tm.ERROS, ""]
    assert tm.contar_categorias(linhas) == {tm.TODOS: 6, tm.SUCESSO: 1, tm.AVISOS: 2,
                                            tm.ERROS: 2}
    assert [linha.arquivo_original for linha in tm.filtrar_categoria(linhas, tm.ERROS)] == [
        "erro.RET", "bloqueado.RET"]
    assert len(tm.filtrar_categoria(linhas, tm.TODOS)) == 6
    assert len(tm.filtrar_categoria(linhas, "inexistente")) == 6


def test_ordenacao_de_status_por_gravidade():
    linhas = _linhas(_item("a"), _item("b", Status.ERRO, validacao=""),
                     _item("c", avisos=["Possível duplicidade"]))
    ordenadas = sorted(linhas, key=lambda linha: tm.chave_ordenacao(linha, "status"))
    assert [linha.arquivo_original for linha in ordenadas] == ["b.RET", "c.RET", "a.RET"]
    por_nome = sorted(linhas, key=lambda linha: tm.chave_ordenacao(linha, "arquivo_original"))
    assert [linha.arquivo_original for linha in por_nome] == ["a.RET", "b.RET", "c.RET"]


# --- remoção ------------------------------------------------------------------------------ #
def test_remover_origem_tira_todos_os_itens_do_arquivo_e_planos_vazios():
    multi_a, multi_b = _item("multi"), _item("multi")  # um arquivo com duas contas
    outro = _item("outro")
    planos = [PlanoDaPasta(RAIZ, [multi_a, multi_b, outro]),
              PlanoDaPasta(Path("D:/x"), [_item("multi")])]
    assert tm.itens_da_origem(planos, RAIZ / "multi.RET") == 3
    restantes = tm.remover_origem(planos, RAIZ / "multi.RET")
    assert len(restantes) == 1 and restantes[0].itens == [outro]
    assert restantes[0].itens[0] is outro  # mesmos objetos: a seleção pode ser remapeada
    assert len(planos[0].itens) == 3  # não altera os planos originais


# --- cópia e painel ----------------------------------------------------------------------- #
def test_cabecalho_tsv_tem_um_titulo_por_campo():
    linha = _linhas(_item("a"))[0]
    assert len(linha.como_tsv().split("\t")) == len(CABECALHO_TSV)


def test_campos_do_painel():
    linha = _linhas(_item("erro", Status.ERRO, validacao="", detalhe="layout desconhecido"))[0]
    campos = dict(campos_do_painel(linha))
    assert campos["Arquivo original"] == "erro.RET"
    assert campos["Pasta de origem"] == str(RAIZ)
    assert campos["Motivo do status"] == "layout desconhecido"
    assert campos["Novo caminho (relativo)"] == ""
    assert tm.ICONE_BADGE[linha.badge] == "erro"
