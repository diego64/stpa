/* =================================================================================================
 *  SPTA | ui/js/comum.js — peças comuns das telas (JavaScript puro, sem build)
 *  Ponte    → api("metodo", ...) chama window.pywebview.api; fora do aplicativo (navegador)
 *             a tela avisa que os dados reais só existem no SPTA
 *  Telas    → SPTA_TELAS["Nome do menu"] = function(view){...}; o menu (app.js) chama a da
 *             tela escolhida. Cada tela guarda o próprio estado e volta como estava
 *  Peças    → cab (cabeçalho igual ao de Arquivos bancários), tabela, período, paginação,
 *             janela (modal), confirmar, alerta, campos, perguntar, menu suspenso, aviso
 *             flutuante e ícones extras no mesmo traço dos da referência
 *  Atalhos  → Ctrl+1..4 (Operação), F1 (Ajuda), Ctrl+M (menu), Ctrl+F (pesquisa) e, na tela
 *             aberta, Ctrl+O, Ctrl+Shift+O, Ctrl+Enter, F5 e Esc (tela.atalho)
 *  Tema     → claro/escuro salvo no mesmo lugar da janela antiga (preferência aparencia.tema)
 *  ============================================================================================ */
var SPTA_TELAS = {}, TELA = null;
var SEM_APP = "Esta tela usa os dados do SPTA: abra pelo aplicativo (main_web.py ou SPTA-Web.exe).";

// ---- ícones extras (mesmo traço: 24x24, stroke 1.7, sem preenchimento) -----------------------
(function () {
 var s = {plus: '<path d="M12 5v14M5 12h14"/>', edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>', undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  down: '<path d="M12 4v12M6 10l6 6 6-6"/><path d="M5 20h14"/>', pause: '<path d="M9 5v14M15 5v14"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  open: '<path d="M14 4h6v6"/><path d="M20 4 10 14"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  left: '<path d="M15 6l-6 6 6 6"/>', right: '<path d="M9 6l6 6-6 6"/>'};
 var h = '<svg width="0" height="0" style="position:absolute"><defs>';
 for (var k in s) h += '<symbol id="' + k + '" viewBox="0 0 24 24">' + s[k] + '</symbol>';
 document.body.insertAdjacentHTML("afterbegin", h + "</defs></svg>");
})();

// ---- ponte com o Python ------------------------------------------------------------------------
var PRONTO = new Promise(function (ok) {
 if (window.pywebview && window.pywebview.api && window.pywebview.api.versao) ok(true);
 else window.addEventListener("pywebviewready", function () { ok(true) });
});
function noApp() { return !!(window.pywebview && window.pywebview.api && window.pywebview.api.versao) }
function api(nome) {
 var args = Array.prototype.slice.call(arguments, 1);
 var espera = new Promise(function (_ok, falha) { setTimeout(function () { falha(new Error(SEM_APP)) }, 2500) });
 return Promise.race([PRONTO, espera]).then(function () {
  var f = window.pywebview.api[nome];
  if (!f) throw new Error("Função indisponível: " + nome);
  return f.apply(null, args);
 });
}
function falha(e) { alerta((e && e.message) || String(e), "Não foi possível concluir", "e") }

// ---- texto e HTML ------------------------------------------------------------------------------
function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c] }) }
function b(id, icone, texto, cls, extra) { return '<button class="btn' + (cls ? " " + cls : "") + '"' + (id ? ' id="' + id + '"' : "") + (extra || "") + ">" + (icone ? ic(icone) : "") + esc(texto) + "</button>" }
function botaoTema() {
 var r = document.documentElement, dk = r.dataset.theme == "dark" || (r.dataset.theme != "light" && matchMedia("(prefers-color-scheme:dark)").matches);
 return '<button class="btn" data-tema>' + ic("moon") + "<span>" + (dk ? "Tema claro" : "Tema escuro") + "</span></button>";
}
function cab(titulo, sub, acoes) {
 return '<div class="top"><div><h1>' + esc(titulo) + '</h1><p class="sub">' + esc(sub) + '</p></div><div class="acoes-top">' + (acoes || "") + botaoTema() + "</div></div>";
}
function opcoes(lista, atual) {
 return lista.map(function (o) { var v = Array.isArray(o) ? o[0] : o, t = Array.isArray(o) ? o[1] : o; return '<option value="' + esc(v) + '"' + (String(v) == String(atual) ? " selected" : "") + ">" + esc(t) + "</option>" }).join("");
}
function kv(pares) {
 return '<dl class="kv">' + pares.map(function (p) { return "<dt>" + esc(p[0]) + "</dt><dd>" + (p[1] === "" || p[1] == null ? "—" : esc(p[1])) + "</dd>" }).join("") + "</dl>";
}

// ---- tabela ------------------------------------------------------------------------------------
// colunas: ["Título", ...] ou [["Título","num"], ...]; linhas: [{valores:[...], tag:"e|a|s|n", cls}]
function tabela(colunas, linhas, opc) {
 opc = opc || {};
 var h = '<div class="tw' + (opc.alta ? " alta" : "") + '"' + (opc.id ? ' id="' + opc.id + '"' : "") + '><table class="tbl"><thead><tr>' +
  colunas.map(function (c) { return "<th>" + esc(Array.isArray(c) ? c[0] : c) + "</th>" }).join("") + "</tr></thead><tbody>";
 if (!linhas.length) h += '<tr class="vazio"><td colspan="' + colunas.length + '">' + esc(opc.vazio || "Nada para mostrar.") + "</td></tr>";
 linhas.forEach(function (l, i) {
  var cls = (l.tag ? "r-" + l.tag : "") + (opc.sel != null && opc.sel === (l.chave != null ? l.chave : i) ? " sel" : "") + (l.cls ? " " + l.cls : "");
  h += '<tr data-i="' + i + '" class="' + cls + '">' + l.valores.map(function (v, j) {
   var num = Array.isArray(colunas[j]) && colunas[j][1] == "num";
   return "<td" + (num ? ' class="num"' : "") + ' title="' + esc(v) + '">' + esc(v) + "</td>";
  }).join("") + "</tr>";
 });
 return h + "</tbody></table></div>";
}

// ---- período e paginação -----------------------------------------------------------------------
var PERIODOS = null;
function carregarPeriodos() {
 if (PERIODOS) return Promise.resolve(PERIODOS);
 return api("periodos").then(function (p) { PERIODOS = p; return p });
}
function periodoHtml(pre, est) {
 var p = PERIODOS || {periodos: ["Todo o período"], personalizado: "Personalizado", datas: {}};
 var pers = est.periodo == p.personalizado;
 return '<label class="fld">Período<select class="inp" id="' + pre + 'per">' + opcoes(p.periodos, est.periodo) + "</select></label>" +
  '<label class="fld">De<input class="inp" id="' + pre + 'de" size="10" placeholder="dd/mm/aaaa" value="' + esc(est.de) + '"' + (pers ? "" : " disabled") + "></label>" +
  '<label class="fld">Até<input class="inp" id="' + pre + 'ate" size="10" placeholder="dd/mm/aaaa" value="' + esc(est.ate) + '"' + (pers ? "" : " disabled") + "></label>";
}
// liga o período: ao trocar, preenche De/Até (como a tela antiga) e chama mudou()
function ligarPeriodo(pre, est, mudou) {
 var sel = $(pre + "per"), de = $(pre + "de"), ate = $(pre + "ate");
 sel.onchange = function () {
  est.periodo = sel.value;
  var d = PERIODOS && PERIODOS.datas[sel.value];
  if (d) { est.de = d[0]; est.ate = d[1] }
  de.value = est.de; ate.value = est.ate;
  de.disabled = ate.disabled = !(PERIODOS && sel.value == PERIODOS.personalizado);
  mudou();
 };
 [de, ate].forEach(function (c) {
  c.onchange = function () { est.de = de.value; est.ate = ate.value; mudou() };
  c.onkeydown = function (e) { if (e.key == "Enter") c.onchange() };
 });
}
function paginacao(r, rotulo) {
 return '<div class="pag"><span>' + r.total + " " + rotulo + "  ·  página " + (r.pagina + 1) + " de " + r.paginas + "</span><div>" +
  b("", "left", "Anterior", "sm", ' data-pag="-1"' + (r.pagina > 0 ? "" : " disabled")) +
  b("", "right", "Próxima", "sm", ' data-pag="1"' + (r.pagina + 1 < r.paginas ? "" : " disabled")) + "</div></div>";
}
function adiar(chave, f, ms) { clearTimeout(adiar[chave]); adiar[chave] = setTimeout(f, ms || 300) }

// ---- janelas -----------------------------------------------------------------------------------
var JANELAS = [];
function janela(o) {
 return new Promise(function (ok) {
  var fundo = document.createElement("div");
  fundo.className = "mdl";
  fundo.innerHTML = '<div class="dlg' + (o.larga ? " larga" : "") + '" role="dialog" aria-modal="true"><h2>' + esc(o.titulo || "SPTA") + '</h2><div class="corpo">' + (o.corpo || "") + '</div><div class="pe">' + (o.esquerda || "") +
   (o.botoes || [{t: "OK", v: true, cls: "pri"}]).map(function (x, i) { return '<button class="btn' + (x.cls ? " " + x.cls : "") + '" data-b="' + i + '">' + (x.i ? ic(x.i) : "") + esc(x.t) + "</button>" }).join("") + "</div></div>";
  document.body.appendChild(fundo);
  var bts = o.botoes || [{t: "OK", v: true}];
  function fechar(v) { if (o.antes && o.antes(v, fundo) === false) return; fundo.remove(); JANELAS.pop(); ok(v) }
  JANELAS.push(fechar);
  fundo.addEventListener("click", function (e) { var x = e.target.closest("[data-b]"); if (x && x.closest(".pe")) fechar(bts[+x.dataset.b].v) });
  fundo.addEventListener("mousedown", function (e) { if (e.target === fundo) fechar(o.fora === undefined ? null : o.fora) });
  if (o.aberta) o.aberta(fundo, fechar);
  var foco = fundo.querySelector("input,select,textarea") || fundo.querySelector(".pe .pri") || fundo.querySelector(".pe button:last-child");
  if (foco) foco.focus();
 });
}
function paragrafos(t) { return String(t).split("\n\n").map(function (p) { return "<p>" + esc(p) + "</p>" }).join("") }
function alerta(texto, titulo, tipo) { return janela({titulo: titulo || (tipo == "e" ? "Erro" : "SPTA"), corpo: paragrafos(texto), botoes: [{t: "OK", v: true, cls: "pri"}]}) }
function confirmar(texto, o) {
 o = o || {};
 return janela({titulo: o.titulo || "Confirmar", corpo: paragrafos(texto) + (o.extra || ""), botoes: [{t: o.nao || "Não", v: false}, {t: o.sim || "Sim", v: true, cls: o.perigo ? "dng" : "pri"}], fora: false})
  .then(function (v) { return !!v });
}
function campos(titulo, pares) { return janela({titulo: titulo, corpo: kv(pares), larga: true}) }
function perguntar(texto, valor, titulo) {
 return janela({titulo: titulo || "SPTA", corpo: "<p>" + esc(texto) + '</p><input class="inp" id="dlg-resp" style="width:100%" value="' + esc(valor || "") + '">',
  botoes: [{t: "Cancelar", v: null}, {t: "OK", v: "ok", cls: "pri"}],
  aberta: function (f, fechar) { f.querySelector("#dlg-resp").onkeydown = function (e) { if (e.key == "Enter") fechar("ok") } },
  antes: function (v, f) { perguntar.ultimo = f.querySelector("#dlg-resp").value }})
  .then(function (v) { return v ? perguntar.ultimo : null });
}
function aviso(texto, tipo, titulo) {
 var t = document.createElement("div");
 t.className = "toast" + (tipo ? " " + tipo : "");
 t.innerHTML = (titulo ? "<b>" + esc(titulo) + "</b>" : "") + esc(texto);
 document.body.appendChild(t);
 setTimeout(function () { t.remove() }, tipo == "e" ? 7000 : 4200);
 msg(String(texto).split("\n")[0]);
}
window.sptaAviso = function (t) { aviso(t, "a") };
// menu suspenso: itens [{t, f, off}] | "-" | {sec:"Título"}
function menuSuspenso(ancora, itens) {
 fecharMenu();
 var m = document.createElement("div"), r = ancora.getBoundingClientRect();
 m.className = "menu";
 m.innerHTML = itens.map(function (x, i) {
  if (x == "-") return "<hr>";
  if (x.sec) return "<small>" + esc(x.sec) + "</small>";
  return '<button data-m="' + i + '"' + (x.off ? " disabled" : "") + ' title="' + esc(x.t) + '">' + esc(x.t) + "</button>";
 }).join("");
 document.body.appendChild(m);
 var x = Math.min(r.left, innerWidth - m.offsetWidth - 12), y = r.bottom + 6;
 if (y + m.offsetHeight > innerHeight - 12) y = Math.max(12, r.top - m.offsetHeight - 6);
 m.style.left = x + "px"; m.style.top = y + "px";
 m.onclick = function (e) { var q = e.target.closest("[data-m]"); if (q) { fecharMenu(); itens[+q.dataset.m].f() } };
 fecharMenu.atual = m;
 setTimeout(function () { document.addEventListener("mousedown", fecharMenuFora) }, 0);
}
function fecharMenu() { if (fecharMenu.atual) { fecharMenu.atual.remove(); fecharMenu.atual = null; document.removeEventListener("mousedown", fecharMenuFora) } }
function fecharMenuFora(e) { if (fecharMenu.atual && !fecharMenu.atual.contains(e.target)) fecharMenu() }
function copiar(texto, aviso_) {
 var ok = function () { aviso(aviso_ || "Copiado para a área de transferência.", "") };
 if (navigator.clipboard) navigator.clipboard.writeText(texto).then(ok, function () { copiarAntigo(texto); ok() });
 else { copiarAntigo(texto); ok() }
}
function copiarAntigo(t) { var a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand("copy") } catch (_) {} a.remove() }
// dica flutuante (gráfico do Painel)
function dica(texto, x, y) {
 var d = dica.el || (dica.el = document.createElement("div"));
 if (!texto) { d.remove(); return }
 d.className = "dica"; d.textContent = texto; document.body.appendChild(d);
 d.style.left = Math.min(x + 14, innerWidth - d.offsetWidth - 8) + "px"; d.style.top = Math.max(8, y - d.offsetHeight - 10) + "px";
}

// ---- telas -------------------------------------------------------------------------------------
function abrirTela(nome) {
 cur = nome; drawNav();
 TELA = null; fecharMenu(); dica("");
 var v = $("view");
 v.onclick = null; v.oninput = null; v.onchange = null; v.onkeydown = null; v.ondblclick = null; v.onfocusout = null; v.onmousemove = null; v.onmouseleave = null;
 if (nome == "Arquivos bancários") { drawFiles(); TELA = window.TELA_ARQUIVOS || null; return }
 var f = SPTA_TELAS[nome];
 if (!f) { $("view").innerHTML = '<div class="ph"><h1>' + esc(nome) + "</h1></div>"; return }
 TELA = f(v) || null;
}
function semApp(view, titulo, sub) { view.innerHTML = cab(titulo, sub) + '<div class="tela"><div class="card"><p class="nota">' + esc(SEM_APP) + "</p></div></div>" }

// ---- cliques globais: tema ---------------------------------------------------------------------
document.addEventListener("click", function (e) {
 var t = e.target.closest("[data-tema]");
 if (!t) return;
 var r = document.documentElement, dk = r.dataset.theme == "dark" || (r.dataset.theme != "light" && matchMedia("(prefers-color-scheme:dark)").matches);
 r.dataset.theme = dk ? "light" : "dark";
 document.querySelectorAll("[data-tema] span").forEach(function (s) { s.textContent = dk ? "Tema escuro" : "Tema claro" });
});
// salva o tema (também o do botão da referência, em Arquivos bancários)
new MutationObserver(function () {
 var t = document.documentElement.dataset.theme;
 if (noApp() && t) api("tema_definir", t == "dark" ? "escuro" : "claro").catch(function () {});
}).observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]});

// ---- atalhos de teclado ------------------------------------------------------------------------
var OPERACAO = ["Arquivos bancários", "Renomear PDF", "Agendamento", "Monitoramento"];
document.addEventListener("keydown", function (e) {
 var k = e.key, ctrl = e.ctrlKey || e.metaKey;
 if (k == "Escape" && JANELAS.length) { e.preventDefault(); JANELAS[JANELAS.length - 1](null); return }
 if (k == "Escape" && fecharMenu.atual) { fecharMenu(); return }
 if (JANELAS.length) return;
 var acao = null;
 if (ctrl && /^[1-4]$/.test(k)) { e.preventDefault(); abrirTela(OPERACAO[+k - 1]); return }
 if (k == "F1") { e.preventDefault(); abrirTela("Ajuda"); return }
 if (ctrl && (k == "m" || k == "M")) { e.preventDefault(); document.querySelector(".app").classList.toggle("mini"); return }
 if (ctrl && (k == "f" || k == "F")) { var p = document.querySelector("#view [data-pesquisa], #q"); if (p) { e.preventDefault(); p.focus(); p.select() } return }
 if (k == "F5" || (ctrl && (k == "r" || k == "R"))) { e.preventDefault(); acao = "reanalisar" }
 else if (ctrl && (k == "o" || k == "O")) { e.preventDefault(); acao = e.shiftKey ? "arquivos" : "pasta" }
 else if (ctrl && k == "Enter") { e.preventDefault(); acao = "processar" }
 else if (k == "Escape") acao = "cancelar";
 else if (TELA && TELA.tecla) { TELA.tecla(e); return }
 if (acao && TELA && TELA.atalho) TELA.atalho(acao);
});

// ---- tema salvo e versão -----------------------------------------------------------------------
PRONTO.then(function () {
 api("tema_obter").then(function (t) { document.documentElement.dataset.theme = t == "escuro" ? "dark" : "light"; document.querySelectorAll("[data-tema] span,#tht").forEach(function (s) { s.textContent = t == "escuro" ? "Tema claro" : "Tema escuro" }) }).catch(function () {});
 carregarPeriodos().catch(function () {});
});
