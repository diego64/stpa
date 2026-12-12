"""=================================================================================================
 *  SPTA | interface/tabela_pdf — colunas e células da tabela de Renomear PDF
 *  Colunas  → seleção | Arquivo atual (mais largo) | Empresa | Contrato | Medição | NF | Status
 *             | Novo nome (ocultável; começa oculta). Larguras mínimas cabem ao lado do painel
 *             sem rolagem horizontal; a sobra vai pelo peso
 *  Células  → campos editáveis (Empresa, Contrato, Medição, NF): vazio obrigatório com fundo de
 *             aviso + ícone + "Preencher"; inválido com ícone de erro e o motivo na dica
 *  Status   → selo com ícone + texto (Pronto, Incompleto, Bloqueado, Erro, Renomeado, Já no
 *             padrão); o motivo fica na dica
 *  Edição   → a digitação segue as regras de renomeacao (empresa só letras, sempre em
 *             MAIÚSCULAS; demais só números) e colar passa por limpar_texto
 *  ============================================================================================ """
from __future__ import annotations

from dataclasses import dataclass

from spta import renomeacao
from spta.interface import pdf_modelo, tema
from spta.interface.tabela_modelo import COLUNA_SELECAO, Celula, Coluna, DefinicaoTabela
from spta.renomeacao import CAMPOS, ItemPdf

COLUNAS_PDF: tuple[Coluna, ...] = (
    Coluna(COLUNA_SELECAO, "", 40),
    Coluna("arquivo", "Arquivo atual", 170, 3),
    Coluna("empresa", "Empresa", 120, 2),
    Coluna("contrato", "Contrato", 84, 1),
    Coluna("medicao", "Medição", 78),
    Coluna("nota_fiscal", "NF", 74, 1),
    Coluna("status", "Status", 118),
    Coluna("novo_nome", "Novo nome", 180, 2, ocultavel=True, oculta=True),
)


@dataclass(frozen=True)
class LinhaPdf:
    indice: int       # posição na lista da página (seleção)
    item: ItemPdf


class DefinicaoPdf(DefinicaoTabela):
    colunas = COLUNAS_PDF
    editaveis = frozenset(CAMPOS)
    icone_vazio = "arquivo"

    def celula(self, linha: LinhaPdf, chave: str) -> Celula:
        item = linha.item
        renomeado = item.situacao == renomeacao.RENOMEADO
        if chave == "arquivo":
            nome = item.destino.name if renomeado and item.destino else item.origem.name
            dica = (f"{nome}\nAntes: {item.origem.name}\nPasta: {item.origem.parent}"
                    if renomeado else f"{nome}\nPasta: {item.origem.parent}")
            if item.avisos:
                dica += "\n" + "\n".join(item.avisos)
            return Celula(nome, icone="aviso" if item.avisos else "",
                          cor_icone=tema.LARANJA, dica=dica)
        if chave == "status":
            dica = item.motivo or pdf_modelo.DICAS_FILTRO.get(pdf_modelo.categoria(item), "")
            return Celula(pdf_modelo.ROTULOS_STATUS.get(item.situacao, item.situacao),
                          badge=pdf_modelo.BADGE_STATUS[item.situacao],
                          icone=pdf_modelo.ICONE_STATUS[item.situacao], dica=dica)
        if chave == "novo_nome":
            if item.destino is None:
                return Celula(vazia=True, dica=item.motivo)
            return Celula(item.destino.name, dica_se_cortado=True,
                          cor=tema.TEXTO_SECUNDARIO if renomeado else "")
        valor = getattr(item.dados.normalizados(), chave)
        if chave in pdf_modelo.campos_faltando(item):
            return Celula(obrigatoria=True,
                          dica=f"Campo obrigatório: {renomeacao.ROTULOS_CAMPOS[chave]}")
        if motivo := pdf_modelo.campos_invalidos(item).get(chave):
            return Celula(valor, invalida=True,
                          dica=f"{renomeacao.ROTULOS_CAMPOS[chave]}: {motivo}")
        return Celula(valor, dica_se_cortado=True,
                      cor=tema.TEXTO_SECUNDARIO if renomeado else "")

    def ordenar(self, linha: LinhaPdf, chave: str) -> tuple:
        return pdf_modelo.chave_ordenacao(linha.item, chave)

    def mesmo_item(self, antigo: ItemPdf, novo: ItemPdf) -> bool:
        return pdf_modelo.chave_caminho(antigo.origem) == pdf_modelo.chave_caminho(novo.origem)

    def pode_editar(self, linha: LinhaPdf) -> bool:
        return linha.item.situacao != renomeacao.RENOMEADO

    def valor_editavel(self, linha: LinhaPdf, chave: str) -> str:
        return getattr(linha.item.dados, chave)

    def aceita(self, chave: str, texto: str) -> bool:
        return renomeacao.texto_permitido(chave, texto)

    def transformar(self, chave: str, texto: str) -> str:
        return texto.upper() if chave == "empresa" else texto

    def limpar(self, chave: str, texto: str) -> tuple[str, str]:
        return renomeacao.limpar_texto(chave, texto)
