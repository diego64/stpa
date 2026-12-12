"""=================================================================================================
 *  SPTA | paginas/ajuda — informações básicas de uso do SPTA
 *  Atalhos → tabela gerada de interface/atalhos (a mesma lista que liga as teclas)
 *  ============================================================================================ """
from __future__ import annotations

import tkinter as tk

from spta import __version__
from spta.bancos import BANCOS
from spta.interface import atalhos, navegacao, tema
from spta.interface.componentes.area_rolavel import AreaRolavel
from spta.interface.componentes.cartao import Cartao
from spta.interface.paginas._base import MARGEM_PAGINA, cabecalho_pagina, paragrafo, titulo_secao
from spta.interface.tema import px

SECOES = [
    ("Sobre", "info", [
        f"SPTA | Sistema de Padronização e Transformação de Arquivos — versão {__version__}.",
        "Padroniza extratos bancários em MM.AAAA\\DD.MM\\<conta>.txt, identificando a conta "
        "pelo conteúdo. A pasta do dia segue a regra D-1: data de modificação do arquivo menos "
        "1 dia (o que chega em 04/12 vai para 03.12). O resultado é o mesmo para qualquer banco: "
        "só o modelo de leitura muda. O conteúdo dos arquivos nunca é alterado.",
        "A pasta e o nome podem seguir outra regra de nomenclatura, criada e ativada em "
        "Configurações; sem isso vale a regra padrão acima.",
        "Desenvolvido por Diego Ferreira L.G.Oliveira — GitHub: diego_64.",
    ]),
    ("Como usar", "processamento", [
        "1. Escolha o banco (o selecionado fica em destaque) e clique em \"Selecionar "
        "pasta...\" ou \"Selecionar arquivo(s)...\" (ou digite os caminhos no campo, "
        "separados por ;, e tecle Enter).",
        "   Também dá para arrastar pastas e arquivos .RET do Explorer para a área Arquivos ou "
        "para a lista. Use \"Favoritos\" ou \"Últimos usados\" para reabrir pastas frequentes.",
        "2. Confira a lista: nada é alterado nesta etapa. A coluna Validação mostra PRONTO, "
        "AVISO (processa, mas confira) ou BLOQUEADO (não será processado).",
        "3. Clique em \"Processar\" e confirme. O rodapé mostra o progresso e o tempo "
        "restante; \"Cancelar\" (ou Esc) para com segurança entre um arquivo e outro: o que "
        "já foi organizado fica no destino e o resto continua na origem.",
        "4. Ao terminar, o resumo mostra as contagens, os itens que pedem atenção e o log CSV; "
        "\"Exportar CSV…\" salva a lista completa. O link \"Ver resumo\" no rodapé reabre.",
        "5. No Histórico: consulte, exporte (XLSX ou CSV) e, se preciso, desfaça um "
        "processamento. O desfazer confere tudo antes e nunca sobrescreve arquivos.",
        "Menu lateral, seção Operação: " + ", ".join(
            f"{d.rotulo} ({d.teclas})" for d in navegacao.com_atalhos())
        + ". Ctrl+M abre ou recolhe o menu; recolhido, pare o mouse sobre um ícone para ver "
          "o nome.",
        "Monitoramento: cadastre pastas (ex.: VAN) para o SPTA avisar quando chegarem "
        "arquivos .RET novos, enquanto ele estiver aberto. O monitor nasce pausado; ao "
        "ativar, ele só detecta, analisa ou prepara. Para processar, use \"Abrir em "
        "Arquivos bancários\" e confirme: o SPTA nunca processa sozinho.",
        "Painel: escolha o Processo (Arquivos bancários ou Renomear PDF) e veja os números do "
        "histórico para hoje, 7 dias, 30 dias ou um período, agrupados por banco, layout ou "
        "status (bancário) ou por empresa, contrato ou status (PDF). Passe o mouse no gráfico "
        "para ver o detalhe de cada barra.",
    ]),
    ("Renomear PDF", "renomear", [
        "Menu Operação → Renomear PDF. Clique em \"Selecionar PDF(s)...\", escolha um PDF "
        "na lista e preencha: Nome da empresa (só letras e espaços; sempre fica em MAIÚSCULAS), "
        "Contrato, Medição e Nota fiscal (só números).",
        "Resultado: EMPRESA - CONTRATO - 1234 - MEDICAO - 1 - NF 12.pdf, na mesma pasta. O "
        "conteúdo não é alterado e nada é sobrescrito.",
        "\"Usar empresa e contrato nos demais\" preenche esses campos nos PDFs que estão vazios. "
        "A renomeação fica no Histórico (processo Renomear PDF) e pode ser desfeita.",
    ]),
    ("Regras", "layouts", [
        "• Só arquivos .RET são lidos; os demais são ignorados sem ser abertos nem movidos.",
        "• Conta e data vêm do conteúdo, conforme o modelo do banco escolhido (veja a página "
        "Layouts). A data do nome do arquivo é a de geração e não é usada.",
        "• Conta repetida no mesmo dia recebe sufixo (1), (2)... Nada é sobrescrito.",
        "• Conta sem movimento (nenhum lançamento) recebe .1, .2... (ex.: 551.1.txt).",
        "• CNAB240 com várias contas e nenhum lançamento vira um único cnab_DD_MM.txt.",
        "• Depois de processar, a tela é limpa; o resultado fica no log CSV.",
        "• Arquivo com várias contas gera uma cópia idêntica para cada conta.",
        "• Arquivos já organizados (em MM.AAAA\\DD.MM) são ignorados.",
        "• Arquivo de outro banco é ignorado. Arquivo com o nome típico do banco e conteúdo "
        "não reconhecido fica onde está e aparece como ERRO.",
        "• Itaú, Bradesco e Caixa: só o código do banco; formato do arquivo ainda não cadastrado.",
    ]),
    ("Leitura da lista", "status", [
        "• Verde: processado (OK ou OK (cópia)).  • Turquesa: pronto para processar.",
        "• Laranja: há avisos a conferir.  • Vermelho: erro.  • Cinza: ignorado.",
        "• Passe o mouse sobre textos cortados para ver o conteúdo completo; dê duplo clique "
        "em uma linha para ver todos os detalhes.",
        "• Use a pesquisa, \"Mostrar: Todos | Sucesso | Avisos | Erros\" e os Filtros (Layout "
        "e Status) para localizar arquivos.",
        "• Clique numa linha para vê-la no painel Detalhes ao lado; o botão direito (ou "
        "Shift+F10) abre ações como abrir o local, copiar caminhos e remover da lista.",
        "• Colunas: arraste a borda do título para mudar a largura e o título para mudar a "
        "ordem; clique para ordenar. Botão direito no cabeçalho → Restaurar colunas.",
    ]),
]

LINHA_DE_COMANDO = (
    f'SPTA.exe --cli "C:\\Extratos" [--banco {"|".join(b.codigo for b in BANCOS)}] '
    "[--executar] [--subpastas]\n"
    'SPTA.exe --cli "C:\\Extratos\\arquivo.RET" --executar\n'
    "(sem --executar apenas simula)"
)


class PaginaAjuda(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=tema.FUNDO)
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        conteudo = area.conteudo
        cabecalho_pagina(conteudo, "Ajuda", "Informações básicas sobre o uso do SPTA.").pack(
            fill="x", padx=px(MARGEM_PAGINA), pady=(px(24), px(16)))
        for titulo, icone, paragrafos in SECOES:
            corpo = self._secao(conteudo, titulo, icone)
            for texto in paragrafos:
                paragrafo(corpo, texto, largura=980).pack(fill="x", pady=px(2))
        self._tabela_atalhos(self._secao(conteudo, "Atalhos de teclado", "configuracoes"))
        corpo = self._secao(conteudo, "Linha de comando", "logs")
        paragrafo(corpo, LINHA_DE_COMANDO, fonte="mono", largura=980).pack(fill="x")

    @staticmethod
    def _tabela_atalhos(pai: tk.Frame) -> None:
        """Teclas em destaque (fundo cinza, negrito) e a descrição ao lado, por grupo."""
        grade = tk.Frame(pai, bg=tema.BRANCO)
        grade.pack(fill="x")
        grade.columnconfigure(1, weight=1)
        linha = 0
        for grupo, itens in atalhos.por_grupo():
            tk.Label(grade, text=grupo, bg=tema.BRANCO, fg=tema.TEXTO_SECUNDARIO,
                     font=tema.fonte("pequeno_negrito"), anchor="w").grid(
                row=linha, column=0, columnspan=2, sticky="w",
                pady=(px(tema.ESPACO_MD) if linha else 0, px(tema.ESPACO_XS)))
            linha += 1
            for atalho in itens:
                tk.Label(grade, text=atalho.teclas, bg=tema.CINZA_CLARO, fg=tema.TEXTO,
                         font=tema.fonte("pequeno_negrito"), padx=px(8), pady=px(2)).grid(
                    row=linha, column=0, sticky="w", pady=px(2), padx=(0, px(16)))
                tk.Label(grade, text=atalho.descricao, bg=tema.BRANCO, fg=tema.TEXTO,
                         font=tema.fonte("texto"), anchor="w").grid(
                    row=linha, column=1, sticky="w", pady=px(2))
                linha += 1

    @staticmethod
    def _secao(pai: tk.Misc, titulo: str, icone: str) -> tk.Frame:
        cartao = Cartao(pai)
        cartao.pack(fill="x", padx=px(MARGEM_PAGINA), pady=(0, px(14)))
        titulo_secao(cartao.conteudo, titulo, icone).pack(anchor="w", pady=(0, px(8)))
        return cartao.conteudo
