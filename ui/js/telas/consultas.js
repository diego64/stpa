/* =================================================================================================
 *  SPTA | ui/js/telas/consultas.js — Histórico, Lançamentos, Contas, Painel e Logs (CONSULTAS)
 *  Histórico   → execuções com filtros (texto, período, processo, banco, layout, status),
 *                paginação, arquivos envolvidos, detalhes, desfazer, exportar e arquivar meses
 *  Lançamentos → busca por texto ou valor no período, alerta de saldos que não emendam,
 *                exportação (Saldos XLSX, OFX por conta, Lançamentos CSV) e importar pasta
 *  Contas      → cadastro (banco, agência, conta, apelido, empresa, CNPJ), contas vistas nos
 *                extratos sem cadastro, padrão do computador e "Aplicar a todas"
 *  Painel      → indicadores, gráfico por dia/semana/mês e tabela agrupada, por processo
 *  Logs        → eventos do sistema (pesquisa, nível, período, detalhes) e logs CSV das pastas
 *  ============================================================================================ */
(function () {
 function periodoInicial() { return {periodo: "Todo o período", de: "", ate: ""} }

 // ---------------------------------------------------------------- Histórico
 var HI = Object.assign({texto: "", processo: "", banco: "", layout: "", status: "", pagina: 0, sel: null}, periodoInicial());
 SPTA_TELAS["Histórico"] = function (view) {
  var SUB = "Todos os processamentos realizados, com os arquivos envolvidos. Fica salvo mesmo após fechar o SPTA.";
  if (!noApp()) { semApp(view, "Histórico", SUB); return }
  var op = null, r = null, arquivos = [], aviso_ = "";
  function filtro() { return {texto: HI.texto, periodo: HI.periodo, de: HI.de, ate: HI.ate, processo: HI.processo, banco: HI.banco, layout: HI.layout, status: HI.status} }
  function execSel() { return r && r.execucoes.find(function (e) { return e.id == HI.sel }) || null }
  function desenhar() {
   var e = execSel(), h = cab("Histórico", SUB, b("hi-arq", "folder", "Arquivar meses...", "", ' title="Guarda as pastas MM.AAAA antigas num zip conferido (SHA-256). Pode ser desfeito aqui no Histórico."') +
    b("hi-exp", "down", "Exportar...", "", ' title="Exporta as execuções que atendem aos filtros (todas as páginas) e seus arquivos, em XLSX ou CSV."') + b("hi-atu", "ref", "Atualizar")) + '<div class="tela">';
   h += '<div class="linha"><label class="srch" style="width:340px">' + ic("search") + '<input id="hi-q" data-pesquisa placeholder="Pesquisar arquivo, conta, empresa, contrato, NF, ID..." value="' + esc(HI.texto) + '"></label>' + periodoHtml("hi-", HI) + "</div>";
   h += '<div class="linha"><label class="fld">Processo<select class="inp" data-f="processo">' + opcoes([["", "Todos"]].concat(op ? op.processos : []), HI.processo) + "</select></label>" +
    '<label class="fld">Banco<select class="inp" data-f="banco">' + opcoes([["", "Todos os bancos"]].concat(op ? op.bancos : []), HI.banco) + "</select></label>" +
    '<label class="fld">Layout<select class="inp" data-f="layout">' + opcoes([["", "Todos os layouts"]].concat(op ? op.layouts : []), HI.layout) + "</select></label>" +
    '<label class="fld">Status do arquivo<select class="inp" data-f="status">' + opcoes([["", "Todos"]].concat(op ? op.status : []), HI.status) + "</select></label>" +
    b("hi-limpa", "x", "Limpar filtros", "sm") + '<span class="err" style="font-size:13px">' + esc(aviso_) + "</span></div>";
   h += '<div class="card"><h2>Execuções</h2>' + tabela(["Data/hora", "Processo", "Tipo", "Usuário", "Banco", ["Itens", "num"], ["Processados", "num"], ["Copiados", "num"], ["Ignorados", "num"], ["Erros", "num"], ["Duplicados", "num"], ["Bloqueados", "num"], "Situação", "ID"],
    r ? r.execucoes.map(function (x) { return {valores: x.valores, tag: x.tag, chave: x.id} }) : [], {id: "hi-te", sel: HI.sel, vazio: r ? "Nenhuma execução encontrada." : "Carregando…"}) + (r ? paginacao(r, "execução(ões)") : "") + "</div>";
   h += '<div class="card"><div class="ch"><h2>Arquivos envolvidos</h2><div class="linha">' + b("hi-desf", "undo", "Desfazer processamento", "dng sm", e && e.pode_desfazer ? "" : " disabled") + b("hi-det", "info", "Detalhes da execução", "sm", e ? "" : " disabled") + "</div></div>" +
    '<p class="nota">' + esc(e ? e.resumo : "Selecione uma execução para ver os arquivos envolvidos.") + "</p>" +
    tabela(["Arquivo original", "Nome final", "Caminho final", "Layout", "Conta", "Status", "Avisos / erro", "Caminho original", "SHA-256"], arquivos, {id: "hi-ta", vazio: e ? "Nenhum arquivo registrado." : " "}) + "</div></div>";
   view.innerHTML = h;
   ligarPeriodo("hi-", HI, function () { carregar(0) });
  }
  function carregar(pagina) {
   if (pagina != null) HI.pagina = pagina;
   return api("historico_buscar", filtro(), HI.pagina).then(function (x) {
    if (x.aviso_filtro) { aviso_ = x.aviso_filtro; desenhar(); return }
    if (x.erro) { alerta(x.erro, "SPTA", "e"); return }
    aviso_ = ""; r = x;
    if (!execSel()) HI.sel = null;
    return mostrarArquivos();
   }, falha);
  }
  function mostrarArquivos() {
   if (!HI.sel) { arquivos = []; if (cur == "Histórico") desenhar(); return }
   return api("historico_arquivos", HI.sel).then(function (l) { arquivos = l; if (cur == "Histórico") desenhar() }, falha);
  }
  function atualizar() {
   return api("historico_opcoes").then(function (o) { if (o.erro) { aviso_ = o.erro; desenhar(); return } op = o; return carregar() }, falha);
  }
  view.onclick = function (ev) {
   var tr = ev.target.closest("tr[data-i]"), x;
   if (tr && tr.closest("#hi-te")) { HI.sel = r.execucoes[+tr.dataset.i].id; mostrarArquivos(); return }
   if (x = ev.target.closest("[data-pag]")) { carregar(HI.pagina + +x.dataset.pag); return }
   x = ev.target.closest("button");
   if (!x || x.disabled) return;
   var e = execSel();
   if (x.id == "hi-atu") atualizar();
   else if (x.id == "hi-limpa") { Object.assign(HI, {texto: "", processo: "", banco: "", layout: "", status: ""}, periodoInicial()); carregar(0) }
   else if (x.id == "hi-det") campos("Detalhes da execução", e.campos);
   else if (x.id == "hi-exp") {
    var agora = new Date(), p2 = function (n) { return (n < 10 ? "0" : "") + n };
    var nome = "SPTA_historico_" + agora.getFullYear() + p2(agora.getMonth() + 1) + p2(agora.getDate()) + "_" + p2(agora.getHours()) + p2(agora.getMinutes()) + p2(agora.getSeconds()) + ".xlsx";
    api("dialogo_salvar", nome, ["Pasta de trabalho do Excel (*.xlsx)", "CSV separado por ponto e vírgula (*.csv)"]).then(function (d) {
     if (!d) return;
     msg("Exportando…");
     api("historico_exportar", filtro(), d).then(function (y) { y.erro ? alerta(y.erro, "SPTA", "e") : alerta(y.mensagem) }, falha);
    });
   }
   else if (x.id == "hi-arq") api("dialogo_pasta", "Pasta com os meses (MM.AAAA)").then(function (p) {
    if (!p) return;
    api("arquivar_planejar", p).then(function (pl) {
     if (!pl.meses.length) { alerta(pl.mensagem); return }
     confirmar(pl.pergunta, {sim: "Arquivar"}).then(function (ok) {
      if (!ok) return;
      msg("Arquivando…");
      api("arquivar_executar", p).then(function (y) { y.erro ? alerta(y.erro, "SPTA", "e") : alerta(y.mensagem, "SPTA", y.aviso ? "a" : ""); atualizar() }, falha);
     });
    }, falha);
   });
   else if (x.id == "hi-desf") api("desfazer_planejar", e.id).then(function (pl) {
    if (pl.erro) { alerta(pl.erro, "SPTA", "e"); return }
    if (!pl.permitido) { alerta("Não foi possível desfazer porque:\n\n" + pl.bloqueios.map(function (m) { return "• " + m }).join("\n") + "\n\nNenhum arquivo foi alterado.", "SPTA", "e"); return }
    janela({titulo: "Desfazer processamento", larga: true,
     corpo: "<p>Execução " + esc(e.id) + ": " + pl.linhas.length + " arquivo(s) voltarão ao caminho original. Nenhum arquivo será sobrescrito; se algo mudar até a confirmação, a operação é cancelada. O histórico original é mantido.</p>" +
      tabela(["Arquivo atual", "Caminho atual", "Arquivo original", "Caminho original"], pl.linhas.map(function (l) { return {valores: l} })),
     botoes: [{t: "Cancelar", v: false}, {t: "Desfazer", v: true, cls: "pri", i: "undo"}], fora: false}).then(function (ok) {
     if (!ok) return;
     msg("Desfazendo…");
     api("desfazer_executar", e.id).then(function (y) { y.erro ? alerta(y.erro, "SPTA", "e") : alerta(y.mensagem); atualizar() }, falha);
    });
   }, falha);
  };
  view.ondblclick = function (ev) {
   var tr = ev.target.closest("tr[data-i]");
   if (!tr) return;
   if (tr.closest("#hi-te")) campos("Detalhes da execução", r.execucoes[+tr.dataset.i].campos);
   else if (tr.closest("#hi-ta") && arquivos[+tr.dataset.i]) campos("Detalhes do arquivo", arquivos[+tr.dataset.i].campos);
  };
  view.oninput = function (ev) { if (ev.target.id == "hi-q") { HI.texto = ev.target.value; adiar("hi", function () { carregar(0) }, 400) } };
  view.onchange = function (ev) { var f = ev.target.dataset.f; if (f) { HI[f] = ev.target.value; carregar(0) } };
  desenhar();
  carregarPeriodos().then(atualizar, atualizar);
  return {atalho: function (a) { if (a == "reanalisar") atualizar() }};
 };

 // ---------------------------------------------------------------- Lançamentos
 var LA = {termo: "", de: "", ate: "", r: null};
 SPTA_TELAS["Lançamentos"] = function (view) {
  var SUB = "Procure lançamentos dos extratos processados pelo texto ou pelo valor e exporte saldos e lançamentos (XLSX, OFX para o ERP, CSV).";
  if (!noApp()) { semApp(view, "Lançamentos", SUB); return }
  function desenhar() {
   var r = LA.r, h = cab("Lançamentos", SUB, b("la-imp", "folder", "Importar pasta organizada…")) + '<div class="tela"><div class="card">' +
    '<div class="linha"><label class="fld">Texto ou valor<input class="inp" size="34" data-pesquisa data-c="termo" value="' + esc(LA.termo) + '"></label>' +
    '<label class="fld">De (DD/MM/AAAA)<input class="inp" size="12" data-c="de" value="' + esc(LA.de) + '"></label>' +
    '<label class="fld">Até (DD/MM/AAAA)<input class="inp" size="12" data-c="ate" value="' + esc(LA.ate) + '"></label>' + b("la-bus", "search", "Buscar", "pri") + "</div>" +
    '<div class="linha" style="margin-top:14px;align-items:center"><span class="nota" style="margin:0">Exportar o período:</span>' +
    b("", "down", "Saldos (XLSX)", "sm", ' data-exp="xlsx"') + b("", "down", "OFX por conta", "sm", ' data-exp="ofx"') + b("", "down", "Lançamentos (CSV)", "sm", ' data-exp="csv"') + "</div></div>" +
    '<div class="card"><p class="nota' + (r && r.alerta || r && r.erro ? " err" : "") + '">' + esc(r ? (r.erro || r.texto) : "Buscando…") + "</p>" +
    tabela(["Data", "Banco", "Conta", ["Valor", "num"], "Descrição", "Documento", "Arquivo"], r && r.linhas ? r.linhas.map(function (l) { return {valores: l.valores, tag: l.debito ? "e" : ""} }) : [], {alta: true, vazio: "Nenhum lançamento."}) + "</div></div>";
   view.innerHTML = h;
  }
  function buscar() {
   api("lancamentos_buscar", LA.termo, LA.de, LA.ate).then(function (r) {
    if (r.erro == "Data inválida: use DD/MM/AAAA (ou deixe vazio).") { alerta(r.erro, "SPTA", "e"); return }
    LA.r = r; if (cur == "Lançamentos") desenhar();
   }, falha);
  }
  view.onclick = function (e) {
   var x = e.target.closest("button");
   if (!x || x.disabled) return;
   if (x.id == "la-bus") buscar();
   else if (x.dataset.exp) {
    var t = x.dataset.exp;
    var escolha = t == "ofx" ? api("dialogo_pasta", "Pasta para os arquivos OFX") :
     api("dialogo_salvar", t == "xlsx" ? "SPTA_saldos.xlsx" : "SPTA_lancamentos.csv", [t == "xlsx" ? "Planilha (*.xlsx)" : "CSV (*.csv)"]);
    escolha.then(function (d) { if (d) api("lancamentos_exportar", t, LA.de, LA.ate, d).then(function (r) { r.erro ? alerta(r.erro, "SPTA", "e") : alerta(r.mensagem) }, falha) });
   }
   else if (x.id == "la-imp") api("dialogo_pasta", "Pasta já organizada (ex.: ...\\001\\EXTRATO)").then(function (p) {
    if (!p) return;
    confirmar("Ler os extratos de " + p + " (com subpastas) e gravar os valores?\n\nNenhum arquivo é alterado. Pode ser repetido sem duplicar.", {sim: "Importar"}).then(function (ok) {
     if (!ok) return;
     msg("Importando…");
     api("lancamentos_importar", p).then(function (r) { r.erro ? alerta(r.erro, "SPTA", "e") : alerta(r.mensagem); buscar() }, falha);
    });
   });
  };
  view.oninput = function (e) { var c = e.target.dataset.c; if (c) LA[c] = e.target.value };
  view.onkeydown = function (e) { if (e.key == "Enter" && e.target.dataset.c) buscar() };
  desenhar(); buscar();
  return {atalho: function (a) { if (a == "reanalisar") buscar() }};
 };

 // ---------------------------------------------------------------- Contas
 var CO = {form: {banco: "", agencia: "", conta: "", apelido: "", empresa: "", cnpj: ""}, msg: "", ok: true, sel: -1};
 SPTA_TELAS["Contas"] = function (view) {
  var SUB = "Apelido, empresa e CNPJ de cada conta. Use {EMPRESA}, {APELIDO} e {CNPJ} nas regras de nomenclatura (Configurações) para separar os extratos por empresa.";
  if (!noApp()) { semApp(view, "Contas", SUB); return }
  var d = null, linhas = [];
  var CAMPOS = [["agencia", "Agência", 10], ["conta", "Conta (com DV)", 14], ["apelido", "Apelido", 22], ["empresa", "Empresa", 30], ["cnpj", "CNPJ", 20]];
  function desenhar() {
   var f = CO.form, h = cab("Contas", SUB) + '<div class="tela"><div class="card"><div class="linha">' +
    '<label class="fld">Banco<select class="inp" data-c="banco">' + opcoes(d ? d.bancos : [], f.banco) + "</select></label>" +
    CAMPOS.map(function (c) { return '<label class="fld">' + c[1] + '<input class="inp" size="' + c[2] + '" data-c="' + c[0] + '" value="' + esc(f[c[0]]) + '"></label>' }).join("") + "</div>" +
    '<div class="linha" style="margin-top:14px;align-items:center">' + b("co-sal", "ck", "Salvar", "pri sm") + b("co-novo", "plus", "Novo", "sm") + b("co-exc", "trash", "Excluir", "dng sm") +
    b("co-pad", "ck", "Definir como padrão", "sm") + b("co-apl", "ck", "Aplicar a todas", "sm") + '<span class="' + (CO.ok ? "ok" : "err") + '" style="font-size:14px">' + esc(CO.msg) + "</span></div></div>" +
    '<div class="card"><p class="nota">' + esc(d ? d.situacao : "Carregando…") + "</p>" +
    tabela(["Banco", "Agência", "Conta", "Apelido", "Empresa", "CNPJ"], linhas.map(function (l) { return {valores: l.valores, tag: l.sem ? "n" : ""} }), {alta: true, sel: CO.sel, vazio: "Nenhuma conta cadastrada."}) + "</div></div>";
   view.innerHTML = h;
  }
  function carregar() {
   return api("contas_listar").then(function (r) {
    d = r;
    linhas = r.cadastradas.map(function (c) { return {c: c, valores: [c.banco, c.agencia, c.conta, c.apelido, c.empresa, c.cnpj]} })
     .concat(r.sem_cadastro.map(function (c) { return {c: c, sem: true, valores: [c.banco, c.agencia, c.conta, "", "(sem cadastro)", ""]} }));
    if (!CO.form.banco) CO.form.banco = r.banco_padrao;
    CO.sel = -1;
    if (cur == "Contas") desenhar();
   }, falha);
  }
  function informar(r) { CO.ok = !r.erro; CO.msg = r.erro || r.mensagem; desenhar() }
  function novo() {
   return api("contas_padrao").then(function (p) { CO.form = {banco: CO.form.banco || (d && d.banco_padrao), agencia: "", conta: "", apelido: p.apelido, empresa: p.empresa, cnpj: p.cnpj}; CO.msg = ""; CO.sel = -1; desenhar() });
  }
  view.onclick = function (e) {
   var tr = e.target.closest("tr[data-i]");
   if (tr) {
    var l = linhas[+tr.dataset.i];
    CO.sel = +tr.dataset.i; CO.msg = "";
    if (l.sem) api("contas_padrao").then(function (p) { CO.form = {banco: l.c.banco, agencia: l.c.agencia, conta: l.c.conta, apelido: p.apelido, empresa: p.empresa, cnpj: p.cnpj}; desenhar() });
    else { CO.form = Object.assign({}, l.c); desenhar() }
    return;
   }
   var x = e.target.closest("button");
   if (!x || x.disabled) return;
   var f = CO.form;
   if (x.id == "co-sal") api("contas_salvar", f).then(function (r) { informar(r); if (!r.erro) carregar() }, falha);
   else if (x.id == "co-novo") novo();
   else if (x.id == "co-exc") {
    if (!f.conta) return;
    confirmar("Excluir o cadastro da conta " + f.conta + " (" + f.banco + ")?\n\nOs extratos não são alterados.", {sim: "Excluir", perigo: true}).then(function (ok) {
     if (ok) api("contas_excluir", f.banco, f.conta).then(function (r) { if (r.erro) { informar(r); return } novo().then(function () { informar(r); carregar() }) }, falha);
    });
   }
   else if (x.id == "co-pad") api("contas_definir_padrao", f.apelido, f.empresa, f.cnpj).then(informar, falha);
   else if (x.id == "co-apl") api("contas_padrao").then(function (p) {
    if (p.vazio) { informar({erro: "Preencha apelido, empresa e CNPJ e clique em \"Definir como padrão\"."}); return }
    confirmar("Gravar em todas as contas (cadastradas e sem cadastro):\n\nApelido: " + p.apelido + "\nEmpresa: " + p.empresa + "\nCNPJ: " + p.cnpj + "\n\nOs extratos não são alterados.", {sim: "Aplicar a todas"}).then(function (ok) {
     if (ok) api("contas_aplicar_padrao").then(function (r) { informar(r); carregar() }, falha);
    });
   });
  };
  view.oninput = function (e) { var c = e.target.dataset.c; if (c) CO.form[c] = e.target.value };
  view.onchange = view.oninput;
  view.onkeydown = function (e) { if (e.key == "Enter" && e.target.dataset.c) $("co-sal").click() };
  desenhar(); carregar();
  return {atalho: function (a) { if (a == "reanalisar") carregar() }};
 };

 // ---------------------------------------------------------------- Painel
 var PA = Object.assign({processo: "BANCARIO", agrupar: ""}, {periodo: "Últimos 30 dias", de: "", ate: ""});
 SPTA_TELAS["Painel"] = function (view) {
  var SUB = "Números do histórico real por processo: dados bancários ou renomeação de PDF.";
  if (!noApp()) { semApp(view, "Painel", SUB); return }
  var op = null, d = null, aviso_ = "";
  function desenhar() {
   var h = cab("Painel", SUB, b("pa-atu", "ref", "Atualizar")) + '<div class="tela"><div class="linha">' +
    '<label class="fld">Processo<select class="inp" data-f="processo">' + opcoes(op ? op.processos : [], PA.processo) + "</select></label>" + periodoHtml("pa-", PA) +
    '<label class="fld">Agrupar por<select class="inp" data-f="agrupar">' + opcoes(d ? d.agrupamentos : [], PA.agrupar) + "</select></label>" +
    '<span class="err" style="font-size:13px">' + esc(aviso_) + "</span></div>";
   if (d) {
    h += '<div class="kpis">' + d.indicadores.map(function (k) { return '<div class="kpi" title="' + esc(k.legenda) + '"><small>' + esc(k.titulo) + "</small><strong>" + esc(k.valor) + "</strong><em>" + esc(k.extra || k.legenda) + "</em></div>" }).join("") + "</div>";
    var g = d.grafico, max = Math.max.apply(null, [1].concat(g.barras.map(function (x) { return x.valor })));
    var passo = Math.ceil(g.barras.length / 16);
    h += '<div class="card"><h2>' + esc(g.titulo) + "</h2>" + (g.vazio ? '<p class="nota">' + esc(g.vazio) + "</p>" : "") +
     '<div class="graf" id="pa-g"><div class="esc"><span>' + max + "</span><span>" + Math.round(max / 2) + "</span><span>0</span></div>" +
     g.barras.map(function (x, i) { return '<div class="col" data-g="' + i + '"><div class="b" style="height:' + (100 * x.valor / max) + '%"></div>' + (i % passo == 0 ? "<span>" + esc(x.rotulo) + "</span>" : "") + "</div>" }).join("") + "</div></div>";
    h += '<div class="card"><h2>' + esc(d.tabela.titulo) + "</h2>" + tabela(["Grupo", ["Itens", "num"], ["Processados", "num"], ["Sucessos", "num"], ["Com aviso", "num"], ["Erros", "num"], ["Ignorados", "num"], ["Duplicados", "num"], ["Desfeitos", "num"], ["% processado", "num"]],
     d.tabela.linhas.map(function (l, i) { return {valores: l.valores, tag: l.tag == "n" ? "" : l.tag, cls: i == d.tabela.linhas.length - 1 && l.tag == "n" ? "total" : ""} }), {vazio: "Nada no período."}) + "</div>";
   } else h += '<p class="nota">Carregando…</p>';
   view.innerHTML = h + "</div>";
   ligarPeriodo("pa-", PA, carregar);
  }
  function carregar() {
   api("painel_dados", PA.processo, PA.periodo, PA.de, PA.ate, PA.agrupar).then(function (r) {
    if (r.aviso) { aviso_ = r.aviso; desenhar(); return }
    aviso_ = ""; d = r; PA.agrupar = r.agrupar; PA.processo = r.processo;
    if (cur == "Painel") desenhar();
   }, falha);
  }
  view.onchange = function (e) {
   var f = e.target.dataset.f;
   if (!f) return;
   if (f == "processo") { PA.processo = e.target.value; var lista = op.agrupamentos[PA.processo] || []; if (lista.indexOf(PA.agrupar) < 0) PA.agrupar = PA.agrupar == "Status" ? "Status" : lista[0] }
   else PA.agrupar = e.target.value;
   carregar();
  };
  view.onclick = function (e) { var x = e.target.closest("button"); if (x && x.id == "pa-atu") carregar() };
  view.onmousemove = function (e) { var c = e.target.closest("[data-g]"); dica(c && d ? d.grafico.barras[+c.dataset.g].dica : "", e.clientX, e.clientY) };
  view.onmouseleave = function () { dica("") };
  desenhar();
  Promise.all([carregarPeriodos(), api("painel_opcoes")]).then(function (x) {
   op = x[1];
   if (!PA.de && PERIODOS.datas[PA.periodo]) { PA.de = PERIODOS.datas[PA.periodo][0]; PA.ate = PERIODOS.datas[PA.periodo][1] }
   carregar();
  }, falha);
  return {atalho: function (a) { if (a == "reanalisar") carregar() }};
 };

 // ---------------------------------------------------------------- Logs
 var LO = Object.assign({aba: "eventos", texto: "", nivel: "", pagina: 0, log: null}, periodoInicial());
 SPTA_TELAS["Logs"] = function (view) {
  var SUB = "Eventos do sistema (análises, processamentos, erros e avisos) e os registros CSV gravados em cada pasta.";
  if (!noApp()) { semApp(view, "Logs", SUB); return }
  var ev = null, logs = [], aviso_ = "";
  function desenhar() {
   var h = cab("Logs", SUB, b("lo-atu", "ref", "Atualizar") + b("lo-abr", "open", "Abrir log CSV...")) + '<div class="tela"><div class="abas">' +
    b("", "list", "Eventos do sistema", "sm" + (LO.aba == "eventos" ? " on" : ""), ' data-aba="eventos"') + b("", "doc", "Arquivos CSV", "sm" + (LO.aba == "csv" ? " on" : ""), ' data-aba="csv"') + "</div>";
   if (LO.aba == "eventos") {
    h += '<div class="linha"><label class="srch" style="width:320px">' + ic("search") + '<input id="lo-q" data-pesquisa placeholder="Pesquisar evento, arquivo ou mensagem..." value="' + esc(LO.texto) + '"></label>' +
     '<label class="fld">Nível<select class="inp" id="lo-niv">' + opcoes([["", "Todos"]].concat(ev ? ev.niveis : []), LO.nivel) + "</select></label>" + periodoHtml("lo-", LO) + '<span class="err" style="font-size:13px">' + esc(aviso_) + "</span></div>" +
     '<div class="card">' + tabela(["Data/hora", "Nível", "Evento", "Arquivo", "Ação", "Resultado", "Mensagem", "Processamento"], ev ? ev.linhas : [], {alta: true, id: "lo-te", vazio: ev ? "Nenhum evento encontrado." : "Carregando…"}) + (ev ? paginacao(ev, "evento(s)") : "") +
     '<p class="sug">Duplo clique abre os detalhes do evento.</p></div>';
   } else {
    var l = LO.log;
    h += '<div class="pdfcols" style="grid-template-columns:340px minmax(0,1fr)"><div class="card"><h2>Logs encontrados</h2>' +
     tabela(["Arquivo", "Gravado em"], logs.map(function (x) { return {valores: [x.nome, x.data], chave: x.caminho} }), {id: "lo-tl", sel: l ? l.caminho : null, vazio: "Nenhum log nas pastas desta sessão."}) + "</div>" +
     '<div class="card"><div class="ch"><div><h2>' + esc(l ? l.nome : "Nenhum log selecionado") + '</h2><p class="nota" style="margin:4px 0 0">' + esc(l ? l.info : "") + '</p></div><div class="linha">' +
     b("lo-xls", "open", "Abrir no Excel", "sm", l ? "" : " disabled") + b("lo-pas", "folder", "Abrir pasta", "sm", l ? "" : " disabled") + "</div></div>" +
     (l ? tabela(l.cabecalho, l.registros.map(function (r) { return {valores: r} }), {alta: true}) :
      '<div class="none"><b>Nenhum log para mostrar</b><br>Os logs são gravados na pasta processada a cada execução. Analise ou processe uma pasta (ou use "Abrir log...") para consultá-los aqui.</div>') + "</div></div>";
   }
   view.innerHTML = h + "</div>";
   if (LO.aba == "eventos") ligarPeriodo("lo-", LO, function () { buscarEventos(0) });
  }
  function buscarEventos(pagina) {
   if (pagina != null) LO.pagina = pagina;
   api("eventos_buscar", {texto: LO.texto, nivel: LO.nivel, periodo: LO.periodo, de: LO.de, ate: LO.ate}, LO.pagina).then(function (r) {
    if (r.aviso_filtro) { aviso_ = r.aviso_filtro; desenhar(); return }
    if (r.erro) { alerta(r.erro, "SPTA", "e"); return }
    aviso_ = ""; ev = r; if (cur == "Logs") desenhar();
   }, falha);
  }
  function listarLogs() { return api("logs_listar").then(function (l) { logs = l; if (cur == "Logs") desenhar() }, falha) }
  function abrirLog(caminho) {
   api("logs_ler", caminho).then(function (r) { if (r.erro) { alerta(r.erro, "SPTA", "e"); return } LO.log = r; LO.aba = "csv"; listarLogs() }, falha);
  }
  function atualizar() { buscarEventos(); listarLogs() }
  view.onclick = function (e) {
   var tr = e.target.closest("tr[data-i]"), x;
   if (tr && tr.closest("#lo-tl")) { abrirLog(logs[+tr.dataset.i].caminho); return }
   if (x = e.target.closest("[data-pag]")) { buscarEventos(LO.pagina + +x.dataset.pag); return }
   if (x = e.target.closest("[data-aba]")) { LO.aba = x.dataset.aba; desenhar(); if (LO.aba == "csv") listarLogs(); return }
   x = e.target.closest("button");
   if (!x || x.disabled) return;
   if (x.id == "lo-atu") atualizar();
   else if (x.id == "lo-abr") api("dialogo_abrir", ["Logs CSV (*.csv)", "Todos os arquivos (*.*)"], false).then(function (c) { if (c && c.length) abrirLog(c[0]) });
   else if (x.id == "lo-xls") api("abrir_arquivo", LO.log.caminho).then(function (r) { if (r && r.erro) alerta(r.erro, "SPTA", "e") });
   else if (x.id == "lo-pas") api("abrir_local", LO.log.caminho);
  };
  view.ondblclick = function (e) { var tr = e.target.closest("#lo-te tr[data-i]"); if (tr) campos("Detalhes do evento", ev.linhas[+tr.dataset.i].campos) };
  view.oninput = function (e) { if (e.target.id == "lo-q") { LO.texto = e.target.value; adiar("lo", function () { buscarEventos(0) }, 400) } };
  view.onchange = function (e) { if (e.target.id == "lo-niv") { LO.nivel = e.target.value; buscarEventos(0) } };
  desenhar();
  carregarPeriodos().then(atualizar, atualizar);
  return {atalho: function (a) { if (a == "reanalisar") atualizar(); else if (a == "pasta" || a == "arquivos") $("lo-abr").click() }};
 };
})();
