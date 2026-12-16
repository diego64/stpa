/* =================================================================================================
 *  SPTA | ui/js/telas/sistema.js — telas Layouts, Configurações e Ajuda (grupo SISTEMA)
 *  Layouts       → por banco: os formatos reconhecidos, na ordem em que são testados
 *  Configurações → regras de nomenclatura (Nova regra, Alterar, Excluir, Usar esta regra, com
 *                  validação e exemplo ao digitar) e os parâmetros em uso (só consulta)
 *  Ajuda         → seções de uso, atalhos de teclado e linha de comando
 *  Regras        → spta.nomenclatura e os textos das telas antigas, pela ponte (telas_web/)
 *  ============================================================================================ */
(function () {
 // ---------------------------------------------------------------- Layouts
 SPTA_TELAS["Layouts"] = function (view) {
  var SUB = "Modelo de arquivo de cada banco: formatos reconhecidos, na ordem em que são testados. O resultado é o mesmo para todos os bancos.";
  if (!noApp()) { semApp(view, "Layouts", SUB); return }
  view.innerHTML = cab("Layouts", SUB) + '<div class="tela"><p class="nota">Carregando…</p></div>';
  api("layouts_dados").then(function (bancos) {
   var h = cab("Layouts", SUB) + '<div class="tela">';
   bancos.forEach(function (bc) {
    h += '<h2 style="margin:8px 0 0">' + esc(bc.nome) + " (código " + esc(bc.compe) + ")</h2>";
    if (!bc.tem_formato) { h += '<div class="card"><p class="nota" style="margin:0">' + esc(bc.sem_formato) + "</p></div>"; return }
    bc.layouts.forEach(function (l) {
     h += '<div class="card"><div class="lay-top"><span class="tag fix">' + esc(l.nome) + "</span><h2 style=\"margin:0\">" + esc(l.titulo) + '</h2><span class="ord">' + l.ordem + "º na identificação</span></div>" +
      (l.detalhes ? '<p class="mono nota" style="margin:12px 0 0">' + esc(l.detalhes) + "</p>" : "") + '<p class="lay-mod">Módulo: ' + esc(l.modulo) + "</p></div>";
    });
   });
   if (cur == "Layouts") view.innerHTML = h + "</div>";
  }, falha);
 };

 // ---------------------------------------------------------------- Configurações
 var CF = {sel: undefined};
 SPTA_TELAS["Configurações"] = function (view) {
  var SUB = "Regras de nomenclatura e parâmetros em uso pelo SPTA. Os parâmetros abaixo das regras são definidos no código (consulta).";
  if (!noApp()) { semApp(view, "Configurações", SUB); return }
  var d = null;
  function chave(r) { return r.id == null ? "padrao" : String(r.id) }
  function regraSel() { return d && d.regras.find(function (r) { return chave(r) == CF.sel }) || null }
  function desenhar() {
   var r = regraSel(), pers = r && !r.padrao;
   var h = cab("Configurações", SUB) + '<div class="tela"><div class="card"><h2>Regras de nomenclatura</h2><p class="nota">Definem a pasta e o nome dos arquivos gerados. A regra padrão é a original do SPTA e não pode ser alterada. Uma nova regra só vale depois de ativada, a partir da próxima análise; arquivos já processados nunca são renomeados.</p>' +
    '<div class="linha" style="margin-bottom:12px">' + b("cf-nova", "plus", "Nova regra", "sm") + b("cf-alt", "edit", "Alterar", "sm", pers ? "" : " disabled") + b("cf-exc", "trash", "Excluir", "dng sm", pers && !r.ativa ? "" : " disabled") +
    b("cf-usar", "ck", "Usar esta regra", "pri sm", r && !r.ativa ? "" : " disabled") + "</div>" +
    tabela(["Regra", "Pasta", "Arquivo", "Consolidado", "Exemplo", "Situação"], d.regras.map(function (x) { return {valores: [x.nome, x.pasta, x.arquivo, x.consolidado, x.exemplo, x.ativa ? "● em uso" : ""], tag: x.ativa ? "s" : "", chave: chave(x)} }), {sel: CF.sel}) +
    (d.aviso ? '<p class="nota err" style="margin:10px 0 0">' + esc(d.aviso) + "</p>" : "") + "</div>";
   d.grupos.forEach(function (g) { h += '<div class="card"><h2>' + esc(g.titulo) + "</h2>" + kv(g.itens) + "</div>" });
   view.innerHTML = h + "</div>";
  }
  function carregar(selecionar) {
   return api("configuracoes_dados").then(function (r) {
    d = r;
    if (selecionar !== undefined) CF.sel = selecionar;
    if (!regraSel()) { var ativa = r.regras.find(function (x) { return x.ativa }) || r.regras[0]; CF.sel = chave(ativa) }
    if (cur == "Configurações") desenhar();
   }, falha);
  }
  function editar(regra) {
   var nova = regra.id == null;
   var corpo = '<div style="display:flex;flex-direction:column;gap:12px">' + d.campos.map(function (c) {
    return '<label class="fld">' + esc(c[1]) + '<input class="inp" data-r="' + c[0] + '" value="' + esc(regra[c[0]]) + '"><span class="sug">' + esc(c[2]) + "</span></label>";
   }).join("") + '<p class="sug" style="margin:0">Variáveis:  ' + esc(d.variaveis.map(function (v) { return "{" + v[0] + "} " + v[1] }).join("   ")) + "</p>" +
    '<p class="sug" style="margin:0">Sempre mantidos: extensão .txt, sufixos (1)/(2) para nomes repetidos, .1/.2 para conta sem movimento e nunca sobrescrever.</p><p id="cf-res" class="mono" style="margin:0"></p></div>';
   function atual(f) { var o = {id: regra.id}; f.querySelectorAll("[data-r]").forEach(function (i) { o[i.dataset.r] = i.value }); return o }
   function conferir(f) {
    api("regra_conferir", atual(f)).then(function (r) {
     var res = f.querySelector("#cf-res");
     if (r.erros.length) { res.className = "err"; res.textContent = r.erros.map(function (e) { return "• " + e }).join("\n") }
     else { res.className = "mono"; res.textContent = "Exemplo (conta 204551-5, agência 1234, extrato de 01/12/2026):\n    " + r.exemplo + "\nConsolidado:  " + r.consolidado }
     res.style.whiteSpace = "pre-wrap";
     f.querySelector('[data-b="1"]').disabled = r.erros.length > 0;
    });
   }
   janela({titulo: nova ? "Nova regra" : "Alterar regra", corpo: corpo, larga: true, botoes: [{t: "Cancelar", v: null}, {t: "Salvar", v: "ok", cls: "pri", i: "ck"}],
    aberta: function (f) { f.addEventListener("input", function () { adiar("cf", function () { conferir(f) }, 150) }); conferir(f) },
    antes: function (v, f) {
     if (v != "ok") return true;
     api("regra_salvar", atual(f)).then(function (r) {
      if (r.erros.length) { var res = f.querySelector("#cf-res"); res.className = "err"; res.textContent = r.erros.map(function (e) { return "• " + e }).join("\n"); return }
      f.remove(); JANELAS.pop();
      carregar(chave(r.regra)).then(function () { if (r.em_uso) alerta("A regra alterada está em uso: vale a partir da próxima análise. Reanalise a lista atual antes de processar.") });
     }, falha);
     return false;
    }});
  }
  view.onclick = function (e) {
   var tr = e.target.closest("tr[data-i]");
   if (tr) { CF.sel = chave(d.regras[+tr.dataset.i]); desenhar(); return }
   var x = e.target.closest("button");
   if (!x || x.disabled) return;
   var r = regraSel();
   if (x.id == "cf-nova") { var base = r || d.regras[0]; editar({id: null, nome: "", pasta: base.pasta, arquivo: base.arquivo, consolidado: base.consolidado}) }
   else if (x.id == "cf-alt") editar(r);
   else if (x.id == "cf-exc") confirmar("Excluir a regra '" + r.nome + "'?\n\nO histórico continua mostrando o nome da regra usada em cada execução.", {sim: "Excluir", perigo: true}).then(function (ok) {
    if (ok) api("regra_excluir", r.id).then(function (y) { if (y.erro) alerta(y.erro, "SPTA", "e"); CF.sel = undefined; carregar() }, falha);
   });
   else if (x.id == "cf-usar") confirmar("Usar a regra '" + r.nome + "'?\n\nOs próximos arquivos serão gerados assim:\n" + r.exemplo + "\n\nVale a partir da próxima análise. Arquivos já processados não são renomeados.", {sim: "Usar esta regra"}).then(function (ok) {
    if (ok) api("regra_ativar", r.id).then(function (y) { if (y.erro) alerta(y.erro, "SPTA", "e"); carregar() }, falha);
   });
  };
  view.ondblclick = function (e) { var tr = e.target.closest("tr[data-i]"); if (tr) { var r = d.regras[+tr.dataset.i]; if (!r.padrao) editar(r) } };
  view.innerHTML = cab("Configurações", SUB) + '<div class="tela"><p class="nota">Carregando…</p></div>';
  carregar();
  return {atalho: function (a) { if (a == "reanalisar") carregar() }};
 };

 // ---------------------------------------------------------------- Ajuda
 SPTA_TELAS["Ajuda"] = function (view) {
  var SUB = "Informações básicas sobre o uso do SPTA.";
  if (!noApp()) { semApp(view, "Ajuda", SUB); return }
  api("ajuda_dados").then(function (a) {
   var h = cab("Ajuda", SUB) + '<div class="tela">';
   a.secoes.forEach(function (s) { h += '<div class="card"><h2>' + esc(s.titulo) + "</h2>" + s.paragrafos.map(function (p) { return '<p class="par">' + esc(p) + "</p>" }).join("") + "</div>" });
   h += '<div class="card"><h2>Atalhos de teclado</h2>' + a.atalhos.map(function (g) {
    return '<p class="nota" style="margin:12px 0 6px;font-weight:700">' + esc(g.grupo) + '</p><dl class="kv">' + g.itens.map(function (i) { return '<dt><span class="kbd">' + esc(i[0]) + "</span></dt><dd>" + esc(i[1]) + "</dd>" }).join("") + "</dl>";
   }).join("") + "</div>";
   h += '<div class="card"><h2>Linha de comando</h2><p class="mono">' + esc(a.linha_de_comando) + "</p></div>";
   if (cur == "Ajuda") view.innerHTML = h + "</div>";
  }, falha);
 };
})();
