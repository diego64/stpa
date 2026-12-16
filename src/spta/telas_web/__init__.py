"""=================================================================================================
 *  SPTA | telas_web — métodos da Api da interface web, um módulo por tela do menu lateral
 *  Uso      → spta.ponte_web.Api herda de cada classe daqui; o JavaScript chama
 *             window.pywebview.api.<tela>_<acao>(...) e recebe só tipos JSON
 *  Regras   → nenhuma regra de negócio aqui: cada método só chama as funções que a tela
 *             Tkinter já usa (servico, historico, cadastro, nomenclatura, renomeacao...) e
 *             devolve os mesmos textos que ela mostra
 *  Telas    → arquivos (Arquivos bancários), renomear (Renomear PDF), agendamento,
 *             monitoramento, historico, lancamentos, contas, painel, logs, sistema (Layouts,
 *             Configurações e Ajuda); comum = diálogos, datas, período e abrir no Windows
 *  ============================================================================================ """
