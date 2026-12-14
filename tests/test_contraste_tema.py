"""=================================================================================================
 *  SPTA | tests/test_contraste_tema — contraste mínimo das paletas clara e escura (Fase 3)
 *  Texto   → >= 4.5:1 (WCAG AA) sobre as superfícies onde aparece
 *  Gráfico → >= 3:1 (ícones, contorno de seleção e foco: AZUL_FORTE)
 *  Obs: TEXTO_DESABILITADO fica de fora (controle inativo; a WCAG não exige).
 *  ============================================================================================ """
from __future__ import annotations

import pytest

from spta.interface.contraste import MINIMO_GRAFICO, MINIMO_TEXTO, razao
from spta.interface.tema import PALETAS

SUPERFICIES = ("FUNDO", "BRANCO", "CINZA_CLARO", "CABECALHO_TABELA")
TEXTOS_NEUTROS = ("TEXTO", "TEXTO_SECUNDARIO", "TEXTO_PLACEHOLDER", "CINZA")
TEXTOS_COLORIDOS = ("AZUL_TEXTO", "VERDE", "LARANJA", "VERMELHO")
SOBRE_FUNDO_COLORIDO = (("SOBRE_DESTAQUE", "AZUL"), ("SOBRE_DESTAQUE", "AZUL_HOVER"),
                        ("SOBRE_COR", "AZUL_MARINHO"),
                        ("SOBRE_COR", "FUNDO_DICA"), ("TEXTO_MENU", "AZUL_MARINHO"),
                        ("TEXTO_MENU_FRACO", "AZUL_MARINHO"), ("AZUL_ESCURO", "AZUL_CLARO"),
                        ("VERDE_ESCURO", "VERDE_CLARO"), ("LARANJA_ESCURO", "LARANJA_CLARO"),
                        ("VERMELHO_ESCURO", "VERMELHO_CLARO"), ("CINZA", "CINZA_CLARO"),
                        ("TEXTO_SECUNDARIO", "AZUL_CLARO"),
                        ("VERMELHO", "VERMELHO_CLARO"),  # botão "perigo" com o mouse em cima
                        # partes do nome do PDF (prévia e chips do padrão)
                        ("PARTE_EMPRESA", "PARTE_EMPRESA_FUNDO"),
                        ("PARTE_CONTRATO", "PARTE_CONTRATO_FUNDO"),
                        ("PARTE_MEDICAO", "PARTE_MEDICAO_FUNDO"),
                        ("PARTE_NF", "PARTE_NF_FUNDO"),
                        ("TEXTO", "PARTE_EMPRESA_FUNDO"), ("TEXTO", "PARTE_NF_FUNDO"),
                        # célula obrigatória vazia na tabela de PDFs
                        ("LARANJA_ESCURO", "LARANJA_CLARO"), ("TEXTO", "LINHA_SELECIONADA"),
                        # menu lateral: item com o mouse em cima
                        ("TEXTO_MENU", "AZUL_MARINHO_HOVER"),
                        # cabeçalho e barra de status grafite: link/ícone verde-limão e
                        # ícone do estado (sucesso, aviso, erro)
                        ("AZUL", "AZUL_MARINHO"), ("SUCESSO_SOBRE_GRAFITE", "AZUL_MARINHO"),
                        ("AVISO_SOBRE_GRAFITE", "AZUL_MARINHO"),
                        ("ERRO_SOBRE_GRAFITE", "AZUL_MARINHO"))
CASOS_TEXTO = [(t, s) for t in (*TEXTOS_NEUTROS, *TEXTOS_COLORIDOS) for s in SUPERFICIES]


@pytest.mark.parametrize("nome", list(PALETAS))
@pytest.mark.parametrize(("texto", "fundo"), [*CASOS_TEXTO, *SOBRE_FUNDO_COLORIDO])
def test_texto_legivel(nome, texto, fundo):
    paleta = PALETAS[nome]
    assert razao(paleta[texto], paleta[fundo]) >= MINIMO_TEXTO, f"{nome}: {texto} sobre {fundo}"


@pytest.mark.parametrize("nome", list(PALETAS))
@pytest.mark.parametrize("superficie", ("FUNDO", "BRANCO"))
def test_contorno_de_selecao_e_foco_visivel(nome, superficie):
    """O verde-limão (AZUL) é preenchimento; anel de foco e borda de seleção usam AZUL_FORTE."""
    paleta = PALETAS[nome]
    assert razao(paleta["AZUL_FORTE"], paleta[superficie]) >= MINIMO_GRAFICO


def test_as_duas_paletas_tem_as_mesmas_chaves():
    claro, escuro = PALETAS.values()
    assert set(claro) == set(escuro)


@pytest.mark.parametrize("nome", list(PALETAS))
@pytest.mark.parametrize("superficie", ("FUNDO", "BRANCO", "CINZA_CLARO"))
def test_contorno_de_controles_visivel(nome, superficie):
    """WCAG 1.4.11: contorno de campos, botões secundários, chips e checkbox >= 3:1."""
    paleta = PALETAS[nome]
    assert razao(paleta["BORDA_CONTROLE"], paleta[superficie]) >= MINIMO_GRAFICO


@pytest.mark.parametrize("nome", list(PALETAS))
def test_botao_desabilitado_e_neutro_em_todas_as_variantes(nome):
    from spta.interface import tema
    from spta.interface.componentes.botao import VARIANTES, cores_da_variante

    anterior = tema.tema_atual()
    tema.aplicar_tema(nome)
    try:
        azuis = {tema.AZUL, tema.AZUL_HOVER, tema.AZUL_DESABILITADO}
        for variante in VARIANTES:
            *_resto, fundo_off, texto_off = cores_da_variante(variante)
            assert fundo_off not in azuis, variante  # desabilitado não parece clicável
            assert texto_off == tema.TEXTO_DESABILITADO
        assert {"primario", "secundario", "perigo", "texto"} <= set(VARIANTES)
    finally:
        tema.aplicar_tema(anterior)
