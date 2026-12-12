"""=================================================================================================
 *  SPTA | interface/atalhos — atalhos de teclado num só lugar
 *  ATALHOS        → chave da ação, teclas mostradas ao usuário, sequências do Tk e descrição
 *  Usado por      → gui (liga as teclas), Ajuda (tabela "Atalhos de teclado") e dicas dos
 *                   botões (com_atalho: "Processar (Ctrl+Enter)")
 *  Obs: regras puras (sem Tk). Os atalhos agem na página Arquivos bancários, que é aberta se
 *  outra estiver na tela; Esc só age durante um processamento (pede para cancelar).
 *  Navegação → Ctrl+1...Ctrl+4 vêm de interface/navegacao (um só lugar para o menu)
 *  ============================================================================================ """
from __future__ import annotations

from dataclasses import dataclass

from spta.interface import navegacao


@dataclass(frozen=True)
class Atalho:
    acao: str                    # chave usada pela janela para ligar a ação
    teclas: str                  # como aparece para o usuário
    sequencias: tuple[str, ...]  # eventos do Tk ("" = só documentado, tratado no componente)
    descricao: str
    grupo: str = "Arquivos bancários"


ATALHOS: tuple[Atalho, ...] = (
    Atalho("pasta", "Ctrl+O", ("<Control-o>", "<Control-O>"),
           "Selecionar pasta"),
    Atalho("arquivos", "Ctrl+Shift+O", ("<Control-Shift-O>", "<Control-Shift-o>"),
           "Selecionar arquivo(s)"),
    Atalho("processar", "Ctrl+Enter", ("<Control-Return>", "<Control-KP_Enter>"),
           "Processar os itens prontos (pede confirmação)"),
    Atalho("reanalisar", "F5", ("<F5>",), "Reanalisar a seleção atual"),
    Atalho("pesquisar", "Ctrl+F", ("<Control-f>", "<Control-F>"),
           "Ir para a pesquisa da lista"),
    Atalho("cancelar", "Esc", ("<Escape>",),
           "Cancelar o processamento em andamento (pede confirmação)"),
    Atalho("ajuda", "F1", ("<F1>",), "Abrir a Ajuda", grupo="Geral"),
    Atalho("menu", "Ctrl+M", ("<Control-m>", "<Control-M>"),
           "Abrir ou recolher o menu lateral", grupo="Geral"),
    *(Atalho(destino.acao_atalho, destino.teclas, navegacao.sequencias_tk(destino.teclas),
             f"Ir para {destino.rotulo}", grupo="Geral") for destino in navegacao.com_atalhos()),
    # tratados nos próprios componentes (só documentados aqui)
    Atalho("lista_navegar", "↑ ↓  PgUp PgDn  Home End", (),
           "Na lista: mudar a linha atual", grupo="Lista de arquivos"),
    Atalho("lista_marcar", "Espaço", (), "Na lista: marcar/desmarcar a linha atual",
           grupo="Lista de arquivos"),
    Atalho("lista_todas", "Ctrl+A", (), "Na lista: marcar todas as linhas visíveis",
           grupo="Lista de arquivos"),
    Atalho("lista_detalhes", "Enter", (), "Na lista: abrir os detalhes da linha atual",
           grupo="Lista de arquivos"),
    Atalho("lista_menu", "Shift+F10", (), "Na lista: menu de ações da linha atual",
           grupo="Lista de arquivos"),
    Atalho("campo_analisar", "Enter", (), "No campo de caminhos: analisar",
           grupo="Lista de arquivos"),
    Atalho("pesquisa_limpar", "Esc", (), "Na pesquisa: limpar o texto",
           grupo="Lista de arquivos"),
    # Renomear PDF: Ctrl+O, Ctrl+Shift+O, Ctrl+Enter, F5, Ctrl+F e Esc são os mesmos acima,
    # tratados pela página (PaginaRenomearPdf.ao_atalho)
    Atalho("pdf_selecionar", "Ctrl+O", (), "Selecionar PDF(s)", grupo="Renomear PDF"),
    Atalho("pdf_pasta", "Ctrl+Shift+O", (), "Selecionar pasta com PDFs", grupo="Renomear PDF"),
    Atalho("pdf_renomear", "Ctrl+Enter", (), "Renomear os PDFs prontos (pede confirmação)",
           grupo="Renomear PDF"),
    Atalho("pdf_anterior", "Alt+↑", ("<Alt-Up>",), "PDF anterior da lista",
           grupo="Renomear PDF"),
    Atalho("pdf_proximo", "Alt+↓", ("<Alt-Down>",), "Próximo PDF da lista",
           grupo="Renomear PDF"),
    Atalho("pdf_preencher", "Ctrl+D", ("<Control-d>", "<Control-D>"),
           "Preencher para baixo: copia o valor de cima para as linhas marcadas",
           grupo="Renomear PDF"),
    Atalho("pdf_remover", "Delete", (), "Na lista: remover os PDFs marcados (ou o atual)",
           grupo="Renomear PDF"),
    Atalho("pdf_desfazer", "Ctrl+Z", ("<Control-z>", "<Control-Z>"),
           "Desfazer a última renomeação (fora de um campo de texto)", grupo="Renomear PDF"),
    Atalho("pdf_buscar", "Ctrl+F", (), "Buscar na lista de PDFs", grupo="Renomear PDF"),
    Atalho("pdf_celula", "F2 ou digitar", (),
           "Na lista: editar a célula atual (←/→ trocam a coluna)", grupo="Renomear PDF"),
    Atalho("pdf_celula_navegar", "Tab  Shift+Tab  Enter", (),
           "Na célula: próxima/anterior célula; Enter confirma e desce", grupo="Renomear PDF"),
    Atalho("pdf_cancelar", "Esc", (),
           "Cancela a edição da célula, fecha diálogos ou interrompe a renomeação",
           grupo="Renomear PDF"),
)
POR_ACAO = {atalho.acao: atalho for atalho in ATALHOS}
GRUPOS = tuple(dict.fromkeys(atalho.grupo for atalho in ATALHOS))


def teclas(acao: str) -> str:
    return POR_ACAO[acao].teclas


def com_atalho(texto: str, acao: str) -> str:
    """Texto de dica com o atalho no fim: 'Processar (Ctrl+Enter)'."""
    return f"{texto} ({teclas(acao)})"


def por_grupo() -> list[tuple[str, list[Atalho]]]:
    return [(grupo, [a for a in ATALHOS if a.grupo == grupo]) for grupo in GRUPOS]
