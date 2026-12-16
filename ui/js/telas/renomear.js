/* =================================================================================================
 *  SPTA | ui/js/telas/renomear.js — tela Renomear PDF (padrão de medição)
 *  Fluxo     → 1. Carregar (Selecionar PDF(s), Selecionar pasta, arrastar e soltar, últimos
 *              usados, Importar dados de planilha) → 2. Preencher (na tabela ou no painel
 *              Dados, com sugestões do nome e do conteúdo e as empresas/contratos já usados)
 *              → 3. Renomear (confirmação, progresso, Cancelar, resumo) e desfazer (Ctrl+Z)
 *  Estado    → a lista fica no Python (telas_web/renomear.py); aqui só o filtro, a busca, o
 *              PDF atual, os marcados e o que ainda está sendo digitado
 *  Atalhos   → Ctrl+O, Ctrl+Shift+O, Ctrl+Enter, Esc, Alt+↑/↓ (PDF anterior/próximo),
 *              Ctrl+D (preencher para baixo), Delete (remover da lista), Ctrl+Z (desfazer),
 *              Ctrl+F (buscar), Enter (próximo campo; no último, próximo PDF incompleto)
 *  ============================================================================================ */
(function () {
 var SUB = "Preencha empresa, contrato, medição e NF de cada PDF e renomeie no padrão.";
 var AJUDA = "Os PDFs são renomeados na mesma pasta, sem alterar o conteúdo e sem sobrescrever nenhum arquivo. Antes de renomear, cada PDF é conferido de novo; tudo fica no Histórico e pode ser desfeito (Ctrl+Z ou pelo Histórico).\n\nPreencha na tabela ou no painel à direita. Empresa: só letras e espaços, sempre em MAIÚSCULAS. Contrato, medição e NF: só números.";
 var DICAS = {empresa: "Só letras e espaços; fica em MAIÚSCULAS. As já usadas aparecem ao digitar.", contrato: "Só números. Os contratos já usados com a empresa aparecem ao digitar.", medicao: "Só números.", nota_fiscal: "Só números."};
 var CURTOS = {empresa: "Empresa", contrato: "Contrato", medicao: "Medição", nota_fiscal: "NF"};
 var CAMPOS = ["empresa", "contrato", "medicao", "nota_fiscal"];
 var TIPOS_PLANILHA = ["Planilhas (*.csv;*.xlsx;*.txt)", "CSV (*.csv)", "Excel (*.xlsx)"];
 var RN = {sel: -1, marc: {}, q: "", aba: "dados", campo: "empresa", pend: {}, motivo: {}, prev: {}, ultimoMarcado: -1, rodando: false, prog: null};
 var E = null;

 function item(i) { return E && E.itens[i] || null }
 function visiveis() {
  var q = RN.q.toLowerCase();
  return E.itens.filter(function (x) { return (E.filtro == "todos" || x.categoria == E.filtro) && (!q || x.busca.indexOf(q) > -1) });
 }
 function marcados() { return Object.keys(RN.marc).filter(function (k) { return RN.marc[k] }).map(Number) }
 function valor(x, c) { var k = x.i + ":" + c; return k in RN.pend ? RN.pend[k] : x.dados[c] }

 SPTA_TELAS["Renomear PDF"] = function (view) {
  if (!noApp()) { semApp(view, "Renomear PDF", SUB); return }

  // ------------------------------------------------------------ desenho
  function desenhar() {
   if (cur != "Renomear PDF" || !E) return;
   var foco = document.activeElement, fi = foco && foco.dataset ? foco.dataset.i : null, fc = foco && foco.dataset ? foco.dataset.c : null, fid = foco && foco.id, pos = foco && foco.selectionStart;
   var ocupado = RN.rodando, txtRen = E.prontos ? "Renomear " + E.prontos + " arquivo" + (E.prontos != 1 ? "s" : "") : "Renomear";
   var h = cab("Renomear PDF", SUB, b("rn-aj", "help", "Como funciona", "") + b("rn-desf", "undo", "Desfazer última renomeação", "", ' title="' + esc(E.desfazer.dica) + '"' + (E.desfazer.id && !ocupado ? "" : " disabled"))) + '<div class="tela">';
   h += '<div class="linha" style="align-items:center">' + b("rn-pdfs", "pdf", "Selecionar PDF(s)...", "", ' title="Selecionar PDF(s) (Ctrl+O)"' + (ocupado ? " disabled" : "")) + b("rn-pasta", "folder", "Selecionar pasta", "", ' title="Selecionar pasta com PDFs (Ctrl+Shift+O)"' + (ocupado ? " disabled" : "")) +
    b("rn-imp", "up", "Importar dados...", "", ' title="Preenche os campos a partir de uma planilha CSV ou Excel (.xlsx) com as colunas Arquivo, Empresa, Contrato, Medição e NF."' + (ocupado ? " disabled" : "")) +
    b("rn-limpa", "trash", "Limpar lista", "", ocupado || !E.itens.length ? " disabled" : "") + '<label class="chk" style="margin-left:8px"><input type="checkbox" id="rn-sub"' + (E.subpastas ? " checked" : "") + ">Incluir subpastas</label>" +
    '<span style="margin-left:auto"></span>' + b("rn-ren", "play", txtRen, "pri", ' title="' + esc(E.dica_renomear) + '"' + (E.prontos && !ocupado ? "" : " disabled")) + "</div>";
   h += '<p class="nota" style="margin:0">Padrão do nome: <span class="kbd">' + esc(E.padrao) + "</span></p>";
   var KP = [["todos", "PDFs carregados"], ["prontos", "Prontos"], ["incompletos", "Campos a preencher"], ["bloqueados", "Bloqueados / erros"], ["renomeados", "Renomeados"]];
   h += '<div class="kpis">' + KP.map(function (k) { return '<div class="kpi click' + (E.filtro == k[0] ? " on" : "") + '" data-filtro="' + k[0] + '" title="' + esc(E.legendas[k[0]]) + '"><small>' + k[1] + "</small><strong>" + E.contagem[k[0]] + "</strong></div>" }).join("") + "</div>";
   if (!E.itens.length) h += zonaVazia();
   else h += '<div class="pdfcols">' + lista() + painel() + "</div>";
   h += '<div class="card"><div class="prog">' + ic("info") + '<span style="flex:1;color:var(--text)" id="rn-rod">' + esc(RN.rodando && RN.prog ? RN.prog.texto : E.rodape) + "</span>" +
    (RN.rodando ? '<div class="trilho" style="max-width:220px"><i style="width:' + Math.round(100 * (RN.prog ? RN.prog.fracao || 0 : 0)) + '%"></i></div>' + b("rn-canc", "x", "Cancelar", "sm", ' title="Termina o PDF atual e para (Esc). Os que faltarem continuam com o nome antigo."') : b("rn-ren2", "play", txtRen, "pri sm", ' title="' + esc(E.dica_renomear) + '"' + (E.prontos ? "" : " disabled"))) + "</div></div></div>";
   h += '<datalist id="rn-dl-empresa"></datalist><datalist id="rn-dl-contrato"></datalist>';
   view.innerHTML = h;
   // devolve o foco e o cursor para onde o usuário estava digitando
   var seletor = fi != null && fc ? '[data-i="' + fi + '"][data-c="' + fc + '"]' + (foco.classList.contains("f") ? ".f" : ":not(.f)") : "";
   var alvo = fid && fid.indexOf("rn-") == 0 ? $(fid) : seletor ? view.querySelector(seletor) : null;
   if (alvo && alvo.focus) { alvo.focus(); try { if (pos != null) alvo.setSelectionRange(pos, pos) } catch (_) {} }
  }
  function zonaVazia() {
   var rec = E.recentes || [];
   return '<div class="drop" id="rn-drop">' + ic("up") + "<b>Arraste PDFs ou pastas aqui ou clique para selecionar</b><span>Nada é alterado até você clicar em Renomear. O conteúdo dos PDFs nunca muda.</span>" +
    "<small>1. Carregar  →  2. Preencher  →  3. Renomear</small>" +
    (rec.length ? '<div class="acts" style="flex-direction:column;align-items:center;gap:6px"><span class="nota" style="margin:0">Últimos usados:</span>' + rec.slice(0, 5).map(function (p, i) { return '<button class="lnk" data-rec="' + i + '">' + esc(p) + "</button>" }).join("") + "</div>" : "") + "</div>";
  }
  function lista() {
   var vis = visiveis(), m = marcados();
   var h = '<div class="card" id="rn-lista"><div class="tools" style="margin-top:0"><label class="srch" style="flex:1;min-width:220px">' + ic("search") + '<input id="rn-q" data-pesquisa placeholder="Buscar arquivo, empresa, NF... (Ctrl+F)" title="Busca no nome do arquivo, empresa, contrato, medição, NF e no novo nome." value="' + esc(RN.q) + '"></label></div>' +
    '<div class="tools" style="margin-top:-6px"><span style="color:var(--muted);font-size:14px">Mostrar:</span>' + E.filtros.map(function (f) { return '<button class="tag' + (E.filtro == f[0] ? " on" : "") + '" data-filtro="' + f[0] + '">' + (E.filtro == f[0] ? "✓ " : "") + esc(f[1]) + " (" + E.contagem[f[0]] + ")</button>" }).join("") + "</div>" +
    '<div class="linha" style="margin-bottom:10px;align-items:center">' + b("rn-apl", "copy", "Aplicar...", "sm", ' title="Copiar empresa e/ou contrato do PDF atual para todos, para os marcados ou só para os vazios."' + (RN.rodando ? " disabled" : "")) +
    b("rn-baixo", "down", "Preencher para baixo", "sm", ' title="Copia o valor da célula de cima (coluna atual) para as linhas marcadas (Ctrl+D)"' + (RN.rodando ? " disabled" : "")) +
    b("rn-rem", "trash", "Remover da lista", "sm", ' title="Tira os PDFs marcados (ou o atual) só da lista: nada é apagado do disco (Delete)."' + (RN.rodando ? " disabled" : "")) +
    '<span class="sug" style="margin-left:auto">' + (m.length ? m.length + " marcado(s) · " : "") + vis.length + " de " + E.itens.length + " na lista</span></div>";
   h += '<div class="tw alta"><table class="tbl"><thead><tr><th><input type="checkbox" id="rn-todos" title="Marcar todos os exibidos"' + (vis.length && vis.every(function (x) { return RN.marc[x.i] }) ? " checked" : "") + "></th><th>Arquivo</th>" +
    CAMPOS.map(function (c) { return "<th>" + CURTOS[c] + " *</th>" }).join("") + "<th>Situação</th><th>Novo nome</th></tr></thead><tbody>";
   if (!vis.length) h += '<tr class="vazio"><td colspan="8">Nenhum PDF neste filtro.</td></tr>';
   vis.forEach(function (x) {
    h += '<tr data-row="' + x.i + '" class="' + (x.i == RN.sel ? "sel" : "") + '"><td><input type="checkbox" data-marca="' + x.i + '"' + (RN.marc[x.i] ? " checked" : "") + '></td><td title="' + esc(x.caminho) + '">' + esc(x.atual) + "</td>" +
     CAMPOS.map(function (c) {
      var cls = x.faltando.indexOf(c) >= 0 ? "falta" : x.invalidos[c] ? "inval" : "";
      return '<td class="campo"><input data-i="' + x.i + '" data-c="' + c + '" class="' + cls + '" value="' + esc(valor(x, c)) + '"' + (x.editavel && !RN.rodando ? "" : " disabled") + ' title="' + esc(x.invalidos[c] || DICAS[c]) + '"' + (c == "empresa" ? ' list="rn-dl-empresa"' : c == "contrato" ? ' list="rn-dl-contrato"' : "") + "></td>";
     }).join("") + '<td title="' + esc(x.motivo) + '">' + (x.s == "p" ? esc(x.situacao) : '<span class="bg ' + x.s + '">' + esc(x.situacao) + "</span>") + '</td><td title="' + esc(x.novo) + '">' + esc(x.novo || "—") + "</td></tr>";
   });
   return h + "</tbody></table></div></div>";
  }
  function painel() {
   var x = item(RN.sel), vis = visiveis(), pos = x ? vis.findIndex(function (v) { return v.i == x.i }) : -1;
   var h = '<div class="card" id="rn-painel"><div class="ch"><h2>Dados do PDF</h2><div class="abas">' + b("", "edit", "Dados", "sm" + (RN.aba == "dados" ? " on" : ""), ' data-aba="dados"') + b("", "eye", "Visualizar", "sm" + (RN.aba == "visualizar" ? " on" : ""), ' data-aba="visualizar"') + "</div></div>";
   if (!x) return h + '<p class="nota">Selecione um PDF na lista para preencher os campos.</p></div>';
   h += '<p style="margin:0 0 2px;font-weight:600;word-break:break-all">' + esc(x.atual) + '</p><p class="sug" style="margin:0 0 10px;word-break:break-all">' + esc(x.info) + "</p>" +
    '<div class="linha" style="margin-bottom:12px;align-items:center">' + b("rn-abrir", "open", "Abrir PDF", "sm", ' title="Abre no aplicativo padrão do Windows."') + b("rn-dir", "folder", "", "sm", ' title="Abrir a pasta do arquivo no Explorer"') +
    '<span style="margin-left:auto" class="sug">' + (pos >= 0 ? pos + 1 + " de " + vis.length : "") + "</span>" + b("rn-ant", "left", "", "sm", ' title="PDF anterior (Alt+↑)"' + (pos > 0 ? "" : " disabled")) + b("rn-prox", "right", "", "sm", ' title="Próximo PDF (Alt+↓)"' + (pos >= 0 && pos < vis.length - 1 ? "" : " disabled")) + "</div>";
   if (RN.aba == "visualizar") {
    var p = RN.prev[x.caminho];
    return h + '<div class="imgpdf">' + (p && p.imagem ? '<img alt="Primeira página do PDF" src="' + p.imagem + '">' : '<span class="nota">' + esc(p ? p.texto : "Carregando a visualização…") + "</span>") + "</div>" + (p && p.imagem ? '<p class="sug">' + esc(p.texto) + "</p>" : "") + "</div>";
   }
   h += '<div style="display:flex;flex-direction:column;gap:10px">' + CAMPOS.map(function (c) {
    var falta = x.faltando.indexOf(c) >= 0, inval = x.invalidos[c], sug = x.sugestoes[c];
    return '<label class="fld">' + esc(E.campos.find(function (k) { return k[0] == c })[1]) + " *" +
     '<input class="inp f" data-i="' + x.i + '" data-c="' + c + '" value="' + esc(valor(x, c)) + '"' + (x.editavel && !RN.rodando ? "" : " disabled") + ' title="' + esc(DICAS[c]) + '"' + (c == "empresa" ? ' list="rn-dl-empresa"' : c == "contrato" ? ' list="rn-dl-contrato"' : "") + ' style="' + (inval ? "border-color:#D14343" : falta ? "border-color:#E0A100" : "") + '"></label>' +
     (RN.motivo[x.i + ":" + c] ? '<span class="sug wrn">' + esc(RN.motivo[x.i + ":" + c]) + "</span>" : "") +
     (inval ? '<span class="sug err">' + esc(inval) + "</span>" : "") +
     (sug && x.editavel ? '<span class="sug">Sugestão do nome: <button class="lnk" data-usar="' + c + '" data-v="' + esc(sug) + '">' + esc(sug) + "</button></span>" : "");
   }).join("") + '<span class="sug">* campo obrigatório</span>';
   var ct = x.conteudo, achou = (ct.nota_fiscal.length || ct.contrato.length || ct.cnpj.length);
   if (achou) {
    h += '<div class="sug">Encontrado no conteúdo do PDF:<br>' + [["nota_fiscal", "NF"], ["contrato", "Contrato"]].map(function (p) {
     return ct[p[0]].filter(function (v) { return x.editavel && x.dados[p[0]] != v }).map(function (v) { return '<button class="lnk" style="margin-right:12px" title="Usar ' + esc(v) + '" data-usar="' + p[0] + '" data-v="' + esc(v) + '">' + p[1] + " " + esc(v) + "</button>" }).join("");
    }).join("") + ct.cnpj.map(function (v) { return '<br><button class="lnk" data-copiar="' + esc(v) + '" title="Copiar o CNPJ">CNPJ ' + esc(v) + "</button>" }).join("") + "</div>";
   }
   var pv = x.previa;
   h += '<div class="fld">Novo nome<div class="previa">' + pv.partes.map(function (p) { return '<span class="' + (p[0] ? (p[2] ? "p-" + p[0] : "p-vazio") : "") + '">' + esc(p[1]) + "</span>" }).join("") + '</div><span class="sug">' + esc(pv.info) + "</span>" +
    (pv.alerta[1] ? '<span class="sug ' + (pv.alerta[0] == "e" ? "err" : pv.alerta[0] == "a" ? "wrn" : pv.alerta[0] == "s" ? "ok" : "") + '">' + esc(pv.alerta[1]) + "</span>" : "") + "</div></div></div>";
   return h;
  }

  // ------------------------------------------------------------ dados
  function estado() {
   var n = estado.seq = (estado.seq || 0) + 1;
   return api("pdf_estado").then(function (e) {
    if (n != estado.seq) return; // chegou depois de uma resposta mais nova
    E = e;
    if (RN.sel >= E.itens.length) RN.sel = E.itens.length ? E.itens.length - 1 : -1;
    if (RN.sel < 0 && E.itens.length) RN.sel = 0;
    Object.keys(RN.marc).forEach(function (k) { if (+k >= E.itens.length) delete RN.marc[k] });
    desenhar();
    if (RN.aba == "visualizar" || !RN.prev[(item(RN.sel) || {}).caminho]) visualizar();
   }, falha);
  }
  function selecionar(i) {
   if (i == RN.sel || i == null || i < 0) return;
   RN.sel = i; desenhar(); visualizar();
   var tr = view.querySelector('tr[data-row="' + i + '"]'); if (tr) tr.scrollIntoView({block: "nearest"});
  }
  // a primeira página (e o texto, para as sugestões do conteúdo) — uma por vez
  function visualizar() {
   var x = item(RN.sel);
   if (!x || RN.prev[x.caminho]) return;
   RN.prev[x.caminho] = {texto: "Carregando a visualização…", carregando: true};
   api("pdf_visualizar", x.i).then(function (r) {
    RN.prev[x.caminho] = r;
    var antes = JSON.stringify(x.conteudo);
    var n = estado.seq = (estado.seq || 0) + 1;
    api("pdf_estado").then(function (e) { if (n != estado.seq) return; E = e; var novo = item(x.i); if (RN.aba == "visualizar" || (novo && JSON.stringify(novo.conteudo) != antes)) desenhar() });
   }, function () { delete RN.prev[x.caminho] });
  }
  function editar(i, c, v) {
   var k = i + ":" + c;
   RN.pend[k] = v;
   adiar("rn" + k, function () {
    api("pdf_editar", i, c, v).then(function (r) {
     if (RN.pend[k] === v) delete RN.pend[k];
     if (r.motivo) { RN.motivo[k] = r.motivo; setTimeout(function () { delete RN.motivo[k]; desenhar() }, 4000) }
     return estado();
    }, falha);
   }, 250);
  }
  function memoria(c, prefixo, empresa) {
   api("pdf_memoria", c, prefixo, empresa || "").then(function (l) { var dl = $("rn-dl-" + c); if (dl) dl.innerHTML = l.slice(0, 30).map(function (v) { return '<option value="' + esc(v) + '">' }).join("") });
  }
  function adicionar(caminhos) { if (caminhos && caminhos.length) api("pdf_adicionar", caminhos).then(receber, falha) }
  function receber(r) {
   if (r.ignorados) aviso(r.ignorados, "a", "Itens ignorados");
   if (r.aviso) aviso(r.aviso, "a");
   if (r.mensagem) msg(r.mensagem);
   if (r.atual != null) RN.sel = r.atual;
   estado();
  }
  window.sptaReceberPdfs = function (r) { if (cur == "Renomear PDF") receber(r); else if (r.mensagem) msg(r.mensagem) };
  function respostaLote(chamar) {
   chamar(false).then(function (r) {
    if (r.confirmar) confirmar(r.confirmar, {sim: "Aplicar"}).then(function (ok) { if (ok) chamar(true).then(function (y) { if (y.mensagem) aviso(y.mensagem); estado() }, falha) });
    else { if (r.mensagem) aviso(r.mensagem); estado() }
   }, falha);
  }
  function alvosLinha() { var m = marcados(); return m.length ? m : RN.sel >= 0 ? [RN.sel] : [] }

  // ------------------------------------------------------------ ações
  var acoes = {
   pdfs: function () { if (!RN.rodando) api("dialogo_abrir", ["Arquivos PDF (*.pdf)"], true).then(adicionar) },
   pasta: function () { if (!RN.rodando) api("dialogo_pasta", "Selecione a pasta com os PDFs").then(function (p) { if (p) adicionar([p]) }) },
   importar: function () {
    api("dialogo_abrir", TIPOS_PLANILHA, false).then(function (c) {
     if (!c || !c.length) return;
     var chamar = function (ok) { return api("pdf_importar_planilha", c[0], ok) };
     chamar(false).then(function tratar(r) {
      if (r.erro) alerta(r.erro, "SPTA", "e");
      else if (r.aviso) alerta(r.aviso, "SPTA", "a");
      else if (r.confirmar) confirmar(r.confirmar, {sim: "Continuar"}).then(function (ok) { if (ok) chamar(true).then(tratar, falha) });
      else { alerta(r.mensagem, "Importar dados"); estado() }
     }, falha);
    });
   },
   limpar: function () {
    if (!E.itens.length) return;
    (E.tem_dados ? confirmar("Limpar a lista?\n\nOs dados digitados nos PDFs ainda não renomeados serão perdidos. Nenhum arquivo é alterado.", {sim: "Limpar lista"}) : Promise.resolve(true))
     .then(function (ok) { if (ok) api("pdf_limpar").then(function () { RN.sel = -1; RN.marc = {}; RN.pend = {}; RN.prev = {}; msg("Lista limpa."); estado() }) });
   },
   renomear: function () {
    if (RN.rodando || !E.prontos) return;
    api("pdf_confirmacao").then(function (c) {
     if (c.erro) { alerta(c.erro, "SPTA", "a"); return }
     if (c.pular) { iniciar(false); return }
     var corpo = "<p>Confira os novos nomes. O conteúdo dos PDFs não é alterado, nada é sobrescrito e tudo fica no Histórico (pode ser desfeito).</p>" +
      c.avisos.map(function (a) { return '<p class="wrn">⚠ ' + esc(a) + "</p>" }).join("") +
      tabela(["Atual", "Novo"], c.linhas.map(function (l) { return {valores: l} })) +
      (c.pequeno ? '<label class="chk" style="margin-top:12px"><input type="checkbox" id="rn-nm">Não mostrar novamente para lotes de até 5 PDFs</label>' : "");
     var nm = false;
     janela({titulo: "Renomear " + c.linhas.length + " PDF(s)?", corpo: corpo, larga: true, fora: false,
      botoes: [{t: "Cancelar", v: false}, {t: "Renomear " + c.linhas.length + " PDF(s)", v: true, cls: "pri", i: "play"}],
      antes: function (v, f) { var k = f.querySelector("#rn-nm"); nm = !!(k && k.checked) }})
      .then(function (ok) { if (ok) iniciar(nm) });
    }, falha);
   },
   cancelar: function () { if (RN.rodando) { api("pdf_cancelar"); RN.prog = {texto: "Cancelando…", fracao: RN.prog ? RN.prog.fracao : 0}; desenhar() } },
   desfazer: function () {
    if (RN.rodando) return;
    api("pdf_desfazer_planejar").then(function (pl) {
     if (pl.aviso) { alerta(pl.aviso); return }
     if (pl.erro) { alerta(pl.erro, "SPTA", "e"); return }
     janela({titulo: "Desfazer renomeação", larga: true, fora: false,
      corpo: "<p>Execução " + esc(pl.id) + ": " + pl.linhas.length + " PDF(s) voltarão ao nome anterior. Nenhum arquivo será sobrescrito; se algo mudar até a confirmação, a operação é cancelada. O histórico original é mantido.</p>" +
       tabela(["Arquivo atual", "Caminho atual", "Arquivo original", "Caminho original"], pl.linhas.map(function (l) { return {valores: l} })),
      botoes: [{t: "Cancelar", v: false}, {t: "Desfazer", v: true, cls: "pri", i: "undo"}]}).then(function (ok) {
      if (ok) api("pdf_desfazer_executar", pl.id).then(function (r) { RN.prev = {}; r.erro ? alerta(r.erro, "SPTA", "e") : aviso(r.mensagem); estado() }, falha);
     });
    }, falha);
   },
   aplicar: function (botao) {
    var x = item(RN.sel), m = marcados(), itens = [];
    ["empresa", "contrato"].forEach(function (c) {
     var v = x ? x.dados[c] : "";
     itens.push({t: "Aplicar " + c + ' "' + (v || "—") + '" a todos', off: !v, f: function () { var o = {}; o[c] = v; respostaLote(function (ok) { return api("pdf_aplicar_lote", o, true, [], false, ok) }) }});
     itens.push({t: "Aplicar " + c + " aos marcados (" + m.length + ")", off: !v || !m.length, f: function () { var o = {}; o[c] = v; respostaLote(function (ok) { return api("pdf_aplicar_lote", o, false, m, false, ok) }) }});
    });
    var ambos = {}; if (x) ["empresa", "contrato"].forEach(function (c) { if (x.dados[c]) ambos[c] = x.dados[c] });
    itens.push("-", {t: "Aplicar empresa e contrato aos que estão vazios", off: !Object.keys(ambos).length, f: function () { respostaLote(function (ok) { return api("pdf_aplicar_lote", ambos, true, [], true, ok) }) }});
    itens.push({t: "Preencher para baixo (Ctrl+D)", f: acoes.baixo});
    itens.push("-", {t: "Usar as sugestões do nome nos PDFs marcados (só vazios)", f: function () { api("pdf_sugestoes_lote", m).then(function (r) { aviso(r.mensagem); estado() }, falha) }});
    itens.push({t: (E.auto ? "✓ " : "") + "Preencher com as sugestões do nome ao carregar", f: function () { api("pdf_preferencia", "auto", !E.auto).then(estado) }});
    menuSuspenso(botao, itens);
   },
   baixo: function () {
    var ordem = visiveis().map(function (v) { return v.i }), m = marcados();
    respostaLote(function (ok) { return api("pdf_preencher_para_baixo", RN.campo, ordem, m.length ? m : [RN.sel], ok) });
   },
   remover: function () {
    var alvos = alvosLinha();
    if (!alvos.length || RN.rodando) return;
    api("pdf_remover", alvos).then(function (r) { RN.marc = {}; RN.pend = {}; if (r.mensagem) msg(r.mensagem); estado() }, falha);
   },
   navegar: function (passo) {
    var vis = visiveis(), pos = vis.findIndex(function (v) { return v.i == RN.sel });
    var destino = Math.max(0, Math.min(vis.length - 1, (pos < 0 ? 0 : pos + passo)));
    if (vis[destino]) selecionar(vis[destino].i);
   }
  };
  function iniciar(naoMostrar) {
   api("pdf_renomear_iniciar", naoMostrar).then(function (r) {
    if (r.erro) { alerta(r.erro, "SPTA", "a"); return }
    RN.rodando = true; RN.prog = {texto: "Preparando…", fracao: 0}; desenhar(); acompanhar();
   }, falha);
  }
  function acompanhar() {
   api("pdf_progresso").then(function (p) {
    if (p.rodando) { RN.prog = p; var rod = $("rn-rod"); if (rod) { rod.textContent = p.texto; var tr = view.querySelector(".trilho i"); if (tr) tr.style.width = Math.round(100 * p.fracao) + "%" } msg(p.texto); setTimeout(acompanhar, 250); return }
    RN.rodando = false; RN.prog = null; RN.prev = {};
    if (p.erro) { alerta(p.erro, "SPTA", "e"); estado(); return }
    estado();
    if (p.resumo) resumo(p.resumo);
   }, function () { setTimeout(acompanhar, 800) });
  }
  function resumo(r) {
   aviso(r.frase, r.tipo == "erro" ? "e" : r.tipo == "aviso" ? "a" : "", r.titulo);
   var corpo = "<p>" + esc(r.frase) + "</p>" + (r.cancelado_texto ? '<p class="wrn">' + esc(r.cancelado_texto) + "</p>" : "") + kv(r.contagens.map(function (c) { return [c[0], String(c[1])] })) +
    (r.problemas.length ? '<h2 style="font-size:16px;margin:16px 0 8px">PDFs que pedem atenção</h2>' + tabela(["Situação", "Arquivo"], r.problemas.map(function (p) { return {valores: p} })) : "") +
    (r.falhas.length ? '<p class="err">' + esc(r.falhas.join("\n")) + "</p>" : "") +
    (r.pastas.length ? '<h2 style="font-size:16px;margin:16px 0 8px">Pastas</h2>' + r.pastas.map(function (p, i) { return '<div class="linha" style="align-items:center;margin-bottom:6px"><span class="mono" style="flex:1">' + esc(p) + "</span>" + b("", "folder", "Abrir pasta", "sm", ' data-pasta="' + i + '"') + "</div>" }).join("") : "") +
    (r.execucao_id ? '<p class="nota" style="margin-top:12px">Execução ' + esc(r.execucao_id) + " — fica no Histórico, onde pode ser desfeita.</p>" : "");
   janela({titulo: r.titulo, corpo: corpo, larga: true, aberta: function (f) { f.querySelector(".corpo").addEventListener("click", function (e) { var x = e.target.closest("[data-pasta]"); if (x) api("abrir_local", r.pastas[+x.dataset.pasta]) }) }});
  }

  // ------------------------------------------------------------ eventos
  view.onclick = function (e) {
   var t = e.target, x;
   if (x = t.closest("[data-filtro]")) { E.filtro = x.dataset.filtro; api("pdf_preferencia", "filtro", E.filtro); desenhar(); return }
   if (x = t.closest("[data-aba]")) { RN.aba = x.dataset.aba; desenhar(); visualizar(); return }
   if (x = t.closest("[data-usar]")) { var it = item(RN.sel); editar(it.i, x.dataset.usar, x.dataset.v); RN.pend[it.i + ":" + x.dataset.usar] = x.dataset.v; desenhar(); return }
   if (x = t.closest("[data-copiar]")) { copiar(x.dataset.copiar, "CNPJ copiado."); return }
   if (x = t.closest("[data-rec]")) { adicionar([E.recentes[+x.dataset.rec]]); return }
   if (x = t.closest("[data-marca]")) {
    var i = +x.dataset.marca;
    if (e.shiftKey && RN.ultimoMarcado >= 0) { var vis = visiveis().map(function (v) { return v.i }), a = vis.indexOf(RN.ultimoMarcado), z = vis.indexOf(i); for (var k = Math.min(a, z); k <= Math.max(a, z); k++) RN.marc[vis[k]] = x.checked }
    else RN.marc[i] = x.checked;
    RN.ultimoMarcado = i; desenhar(); return;
   }
   if (t.id == "rn-todos") { visiveis().forEach(function (v) { RN.marc[v.i] = t.checked }); desenhar(); return }
   if (t.closest("#rn-drop") && !t.closest("button")) { acoes.pdfs(); return }
   if ((x = t.closest("tr[data-row]")) && !t.closest("input")) { selecionar(+x.dataset.row); return }
   x = t.closest("button");
   if (!x || x.disabled) return;
   var it2 = item(RN.sel);
   var mapa = {"rn-pdfs": acoes.pdfs, "rn-pasta": acoes.pasta, "rn-imp": acoes.importar, "rn-limpa": acoes.limpar, "rn-ren": acoes.renomear, "rn-ren2": acoes.renomear, "rn-canc": acoes.cancelar, "rn-desf": acoes.desfazer,
    "rn-baixo": acoes.baixo, "rn-rem": acoes.remover, "rn-ant": function () { acoes.navegar(-1) }, "rn-prox": function () { acoes.navegar(1) },
    "rn-abrir": function () { api("abrir_arquivo", it2.caminho).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "e") }) }, "rn-dir": function () { api("abrir_local", it2.caminho) },
    "rn-aj": function () { alerta(AJUDA, "Renomear PDF") }};
   if (x.id == "rn-apl") acoes.aplicar(x);
   else if (mapa[x.id]) mapa[x.id]();
  };
  // ouvintes que não têm propriedade on...: ligados uma vez só (a #view é a mesma em todas as telas)
  if (!view.dataset.rnLigado) view.dataset.rnLigado = "1", ligarUmaVez();
  function ligarUmaVez() {
  view.addEventListener("focusin", function (e) {
   var t = e.target;
   if (cur != "Renomear PDF" || !t.dataset || !t.dataset.c) return;
   RN.campo = t.dataset.c;
   if (+t.dataset.i != RN.sel) { RN.sel = +t.dataset.i; desenhar(); visualizar() }
   if (t.dataset.c == "empresa" || t.dataset.c == "contrato") memoria(t.dataset.c, t.value, (item(+t.dataset.i) || {dados: {}}).dados.empresa);
  });
  view.oninput = function (e) {
   var t = e.target;
   if (t.id == "rn-q") { RN.q = t.value; adiar("rnq", desenhar, 200); return }
   if (!t.dataset.c) return;
   if (t.dataset.c == "empresa") { var p = t.selectionStart; t.value = t.value.toUpperCase(); try { t.setSelectionRange(p, p) } catch (_) {} }
   if (t.dataset.c == "empresa" || t.dataset.c == "contrato") memoria(t.dataset.c, t.value, (item(+t.dataset.i) || {dados: {}}).dados.empresa);
   editar(+t.dataset.i, t.dataset.c, t.value);
  };
  view.onchange = function (e) { if (e.target.id == "rn-sub") api("pdf_preferencia", "subpastas", e.target.checked).then(function () { E.subpastas = e.target.checked }) };
  view.onkeydown = function (e) {
   var t = e.target;
   if (e.key != "Enter" || !t.dataset || !t.dataset.c || e.ctrlKey) return;
   e.preventDefault();
   var c = t.dataset.c, i = +t.dataset.i;
   if (t.classList.contains("f")) {
    var n = CAMPOS.indexOf(c);
    if (n < CAMPOS.length - 1) { var prox = view.querySelector('.f[data-c="' + CAMPOS[n + 1] + '"]'); if (prox) prox.focus(); return }
    var vis = visiveis(), pos = vis.findIndex(function (v) { return v.i == i });
    for (var k = 1; k <= vis.length; k++) { var cand = vis[(pos + k) % vis.length]; if (cand.i != i && cand.faltando.length) { selecionar(cand.i); var f = view.querySelector(".f[data-c]"); if (f) f.focus(); return } }
    return;
   }
   var linhas = visiveis(), at = linhas.findIndex(function (v) { return v.i == i }), abaixo = linhas[at + (e.shiftKey ? -1 : 1)];
   if (abaixo) { var cel = view.querySelector('.tbl [data-i="' + abaixo.i + '"][data-c="' + c + '"]'); if (cel) cel.focus() }
  };
  // arrastar: realce na zona vazia (o Python lê os caminhos; veja ponte_web.ao_soltar)
  view.addEventListener("dragover", function () { var z = $("rn-drop"); if (z) z.classList.add("over") });
  view.addEventListener("dragleave", function (e) { var z = $("rn-drop"); if (z && !z.contains(e.relatedTarget)) z.classList.remove("over") });
  view.addEventListener("drop", function () { var z = $("rn-drop"); if (z) z.classList.remove("over") });
  }

  view.innerHTML = cab("Renomear PDF", SUB) + '<div class="tela"><p class="nota">Carregando…</p></div>';
  estado();
  return {
   atalho: function (a) {
    if (a == "arquivos") acoes.pasta();
    else if (a == "pasta") acoes.pdfs();
    else if (a == "processar") acoes.renomear();
    else if (a == "cancelar") acoes.cancelar();
    else if (a == "reanalisar") api("pdf_reavaliar").then(function (r) { msg(r.mensagem); estado() });
   },
   tecla: function (e) {
    var noCampo = /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.type != "checkbox";
    if (e.altKey && (e.key == "ArrowUp" || e.key == "ArrowDown")) { e.preventDefault(); acoes.navegar(e.key == "ArrowUp" ? -1 : 1); return }
    if ((e.ctrlKey || e.metaKey) && (e.key == "d" || e.key == "D")) { e.preventDefault(); acoes.baixo(); return }
    if ((e.ctrlKey || e.metaKey) && (e.key == "z" || e.key == "Z") && !noCampo) { e.preventDefault(); acoes.desfazer(); return }
    if (e.key == "Delete" && !noCampo) { e.preventDefault(); acoes.remover() }
   }
  };
 };
})();
