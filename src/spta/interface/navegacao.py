"""=================================================================================================
 *  SPTA | interface/navegacao — estrutura do menu lateral num só lugar
 *  DESTINOS  → cada tela do menu: chave (id da página, usada pela janela e pelos atalhos),
 *              rótulo, ícone, seção, dica e atalho opcional (Ctrl+1...). Um destino pode ganhar
 *              ``subitens`` no futuro: vira submenu sem mudar o resto (menu_lateral.montar_itens)
 *  Chaves    → as mesmas de antes ("processamento" = Arquivos bancários, "renomear_pdf" ...):
 *              atalhos, Monitoramento → Arquivos bancários e a troca de tema continuam iguais
 *  Antigos   → CHAVES_ANTIGAS: chaves que não existem mais (ex.: o grupo "Processamento")
 *              apontam para um destino atual; preferências velhas não geram erro
 *  Obs: regras puras (sem Tk), testadas em tests/test_navegacao.
 *  ============================================================================================ """
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Destino:
    chave: str                 # id da página
    rotulo: str                # texto no menu
    icone: str                 # nome em icones.GLIFOS
    secao: str                 # título da seção (OPERAÇÃO, CONSULTAS, SISTEMA)
    dica: str = ""             # descrição curta (dica com o menu recolhido)
    teclas: str = ""           # atalho mostrado ao usuário ("Ctrl+1"); vazio = sem atalho
    subitens: tuple[Destino, ...] = ()  # reservado: com itens, vira submenu

    @property
    def acao_atalho(self) -> str:
        return f"ir_{self.chave}"


OPERACAO, CONSULTAS, SISTEMA = "Operação", "Consultas", "Sistema"
SECOES = (OPERACAO, CONSULTAS, SISTEMA)

DESTINOS: tuple[Destino, ...] = (
    Destino("processamento", "Arquivos bancários", "banco", OPERACAO,
            "Padroniza os arquivos .RET (CNAB240, CNAB200 e TEXTO)", "Ctrl+1"),
    Destino("renomear_pdf", "Renomear PDF", "pdf", OPERACAO,
            "Renomeia PDFs no padrão empresa, contrato, medição e NF", "Ctrl+2"),
    Destino("agendamento", "Agendamento", "agendamento", OPERACAO,
            "Processamento agendado no Agendador de Tarefas do Windows", "Ctrl+3"),
    Destino("monitoramento", "Monitoramento", "monitor", OPERACAO,
            "Avisa quando chegam arquivos novos nas pastas vigiadas", "Ctrl+4"),
    Destino("historico", "Histórico", "historico", CONSULTAS),
    Destino("lancamentos", "Lançamentos", "lancamentos", CONSULTAS),
    Destino("contas", "Contas", "contas", CONSULTAS),
    Destino("painel", "Painel", "painel", CONSULTAS),
    Destino("logs", "Logs", "logs", CONSULTAS),
    Destino("layouts", "Layouts", "layouts", SISTEMA),
    Destino("configuracoes", "Configurações", "configuracoes", SISTEMA),
    Destino("ajuda", "Ajuda", "ajuda", SISTEMA),
)

PAGINA_INICIAL = "processamento"
# chaves de versões anteriores → destino atual
CHAVES_ANTIGAS = {"grupo_processamento": "processamento", "dados_bancarios": "processamento"}


def todos(destinos: tuple[Destino, ...] = DESTINOS) -> list[Destino]:
    """Destinos e subitens, na ordem do menu (só os que abrem página: os com subitens não)."""
    lista: list[Destino] = []
    for destino in destinos:
        if destino.subitens:
            lista.extend(todos(destino.subitens))
        else:
            lista.append(destino)
    return lista


def chaves() -> list[str]:
    return [destino.chave for destino in todos()]


def por_chave(chave: str) -> Destino | None:
    return next((d for d in todos() if d.chave == chave), None)


def resolver(chave: object) -> str:
    """Chave válida para abrir: atual, antiga migrada ou, se nada servir, a inicial."""
    if isinstance(chave, str):
        if por_chave(chave) is not None:
            return chave
        if chave in CHAVES_ANTIGAS:
            return CHAVES_ANTIGAS[chave]
    return PAGINA_INICIAL


def por_secao() -> list[tuple[str, list[Destino]]]:
    return [(secao, [d for d in DESTINOS if d.secao == secao]) for secao in SECOES]


def com_atalhos() -> list[Destino]:
    return [destino for destino in todos() if destino.teclas]


def sequencias_tk(teclas: str) -> tuple[str, ...]:
    """"Ctrl+1" → ("<Control-Key-1>",). Só Ctrl+dígito (o que o menu usa)."""
    modificador, _mais, tecla = teclas.partition("+")
    if modificador != "Ctrl" or not (len(tecla) == 1 and tecla.isdigit()):
        raise ValueError(f"atalho de navegação não suportado: {teclas}")
    return (f"<Control-Key-{tecla}>",)


def dica(destino: Destino) -> str:
    """Texto da dica do item: nome (e atalho), mais a descrição curta se houver."""
    titulo = f"{destino.rotulo} ({destino.teclas})" if destino.teclas else destino.rotulo
    return f"{titulo}\n{destino.dica}" if destino.dica else titulo
