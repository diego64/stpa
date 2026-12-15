/* =================================================================================================
 *  SPTA | ui/js/arquivos.js — Arquivos bancários com dados reais (só dentro do aplicativo)
 *  Origem  → a tela de app.js (referência) continua igual no navegador, com dados simulados;
 *            no pywebview, S.real liga a análise e o processamento de verdade
 *  Fluxo   → selecionar (pasta, arquivos, arrastar, favoritos, últimos usados) → listar
 *            (análise sem alterar nada) → Processar (confirmação, progresso, cancelar) → resumo
 *  Lista   → um item por conta (arquivo com várias contas gera vários); selos: Sucesso, Aviso,
 *            Erro, Ignorado; "Pronto" fica sem selo, como na referência
 *  Layouts → os chips de layout filtram a lista (vários ao mesmo tempo), como na tela antiga
 *  ============================================================================================ */
var DROP = {zona: ""};
var paintRef = paint, bindRef = bind;

function nomeBanco() { return S.bancos ? S.bancos[S.bank] : null }
function situacaoPill(t) { S.status = t; if ($("k4")) { $("k4").textContent = t; $("k4").className = "pill" + (S.busy ? " busy" : "") } }

function aplicarVisao(v, manterMsg) {
 if (v.erro) { alerta(v.erro, "SPTA", "e"); return }
 S.files = v.linhas; S.caminhos = v.caminhos; S.resumo = v.resumo; S.motivo = v.motivo;
 S.nom = v.nomenclatura; S.step = v.etapa; S.sel = -1;
 if (v.estado) S.status = v.estado;
 if (v.mensagem && !manterMsg) msg(v.mensagem);
 if (v.aviso) aviso(v.aviso, "a", "Análise concluída");
 if ($("lista")) paint();
}
function analisar() {
 if (!S.caminhos.length) { aplicarVisao({linhas: [], caminhos: [], resumo: {}, etapa: 1, motivo: "", nomenclatura: S.nom, estado: "Aguardando"}); return }
 S.busy = true; S.step = 2; situacaoPill("Analisando"); msg("Lendo arquivos com o modelo " + nomeBanco().sigla + "...");
 if ($("lista")) paint();
 api("listar", S.caminhos, S.sub, nomeBanco().codigo).then(function (v) { S.busy = false; aplicarVisao(v) }, function (e) { S.busy = false; paint(); falha(e) });
}
function usarCaminhos(novos) {
 novos.forEach(function (c) { if (S.caminhos.indexOf(c) < 0) S.caminhos.push(c) });
 analisar();
}
// do Monitoramento: escolhe o banco e analisa (não processa)
window.abrirEmArquivos = function (banco, caminhos) {
 var i = S.bancos.findIndex(function (x) { return x.codigo == banco });
 if (i >= 0) { S.bank = i; api("arquivos_banco", banco).catch(function () {}) }
 S.caminhos = [];
 abrirTela("Arquivos bancários");
 usarCaminhos(caminhos);
};

paint = function () {
 if (!S.real) return paintRef();
 if (!$("lista")) return; // o processamento continua quando o usuário troca de tela
 var bco = nomeBanco(), f = S.files, r = S.resumo || {};
 $("banks").innerHTML = S.bancos.map(function (x, i) { return '<button class="bank' + (i == S.bank ? " on" : "") + '" data-b="' + i + '"' + (S.busy ? " disabled" : "") + ">" + (i == S.bank ? '<span class="ck">' + ic("ck") + "</span>" : ic("bank")) + esc(x.nome) + "</button>" }).join("");
 $("cmp").textContent = "COMPE " + bco.compe;
 $("lays").innerHTML = bco.layouts.length ? bco.layouts.map(function (l) { return '<button class="tag' + (S.laysFiltro[l] ? " on" : "") + '" data-l="' + esc(l) + '" title="' + (S.laysFiltro[l] ? "Filtro ativo: a lista mostra só " + esc(l) + ". Clique para remover o filtro." : "Clique para mostrar só os arquivos " + esc(l) + " na lista. Pode marcar mais de um layout.") + '">' + esc(l) + "</button>" }).join("") : '<span class="tag fix">formato do arquivo ainda não cadastrado</span>';
 var st = ["Selecionar", "Analisar/Validar", "Processar"];
 $("stp").innerHTML = st.map(function (t, i) { var c = i + 1 == S.step ? " on" : (i + 1 < S.step ? " done" : ""); return '<div class="st' + c + '"><i>' + (i + 1) + "</i><b>" + t + "</b></div>" }).join('<div class="ln"></div>');
 $("k1").textContent = r.arquivos || 0; $("k2").textContent = r.concluidos || 0; $("k3").textContent = r.erros || 0;
 $("k4").textContent = S.status; $("k4").className = "pill" + (S.busy ? " busy" : "");
 $("k4").title = S.ultimoResumo ? "Clique para ver o resumo do último processamento" : "";
 $("k4").style.cursor = S.ultimoResumo ? "pointer" : "";
 var go = $("go");
 if (S.processando) { go.disabled = false; go.innerHTML = ic("x") + "Cancelar"; go.title = "Cancela com segurança: o arquivo em andamento é concluído (um arquivo nunca fica pela metade) e os demais permanecem na pasta de origem. (Esc)" }
 else { go.innerHTML = ic("play") + "Processar"; go.disabled = !!S.motivo || S.busy; go.title = S.motivo || ("Organizar " + (r.prontos || 0) + " item(ns) pronto(s) (Ctrl+Enter)") }
 $("det").disabled = S.sel < 0; $("cp").disabled = S.sel < 0;
 ["bp", "bf", "fav", "re", "clr"].forEach(function (id) { $(id).disabled = S.busy });
 $("re").title = "Reanalisar (F5): lê de novo os arquivos selecionados com o banco, a opção de subpastas e a regra de nomenclatura atuais.\nNada é alterado no disco.";
 var nom = document.querySelector(".nom");
 if (nom && S.nom) { nom.textContent = S.nom.texto; nom.title = S.nom.dica; nom.style.color = S.nom.alerta ? "#B26A00" : "" }
 $("cnt").textContent = (r.itens || 0) + ((r.itens || 0) == 1 ? " item na lista" : " itens na lista") + (r.arquivos ? " (" + r.arquivos + " arquivo" + (r.arquivos == 1 ? ")" : "s)") : "");
 $("fl").innerHTML = ["Todos", "Sucesso", "Avisos", "Erros"].map(function (n) { return '<button class="tag' + (S.filter == n ? " on" : "") + '" data-f="' + n + '">' + (S.filter == n ? "✓ " : "") + n + "</button>" }).join("");
 var map = {Sucesso: "s", Avisos: "a", Erros: "e"}, q = S.q.toLowerCase(), algumLay = Object.keys(S.laysFiltro).some(function (k) { return S.laysFiltro[k] });
 var vis = f.map(function (x, i) { return [x, i] }).filter(function (p) {
  var x = p[0];
  return (S.filter == "Todos" || x.s == map[S.filter]) && (!q || x.pesquisa.indexOf(q) > -1) && (!algumLay || S.laysFiltro[x.layout]) && (!S.validacao || x.validacao == S.validacao);
 });
 var LBLR = {s: "Sucesso", a: "Aviso", e: "Erro", n: "Ignorado"};
 $("lista").innerHTML = vis.length ? vis.map(function (p) {
  var x = p[0];
  return '<div class="fr' + (p[1] == S.sel ? " sel" : "") + '" data-r="' + p[1] + '" title="' + esc(x.status + (x.campos[5] && x.campos[5][1] != "—" ? ": " + x.campos[5][1] : "")) + '">' + ic("file") + '<span class="n">' + esc(x.n) + (x.novo ? ' <span style="color:var(--muted)">→ ' + esc(x.novo) + "</span>" : "") + "</span><em>" + mb(x.m) + "</em>" + (LBLR[x.s] ? '<span class="bg ' + x.s + '">' + LBLR[x.s] + "</span>" : "<span></span>") + '<button data-x="' + p[1] + '" aria-label="Remover" title="Remover da lista (nada é apagado do disco)">×</button></div>';
 }).join("") : '<div class="none">' + (S.busy && !f.length ? "Lendo arquivos... A lista aparece assim que a análise terminar." : f.length ? "Nenhum arquivo neste filtro." : "Nenhum arquivo ainda. Arraste arquivos para a área acima.") + "</div>";
};

bind = function () {
 bindRef();
 if (!S.real) return;
 var ref = $("view").onclick;
 $("view").onclick = function (e) {
  var t = e.target, x;
  if (x = t.closest("[data-x]")) { var item = S.files[+x.dataset.x]; api("arquivos_remover", item.c).then(function (v) { aplicarVisao(v) }, falha); return }
  if (x = t.closest("[data-b]")) { trocarBanco(+x.dataset.b); return }
  if (x = t.closest("[data-l]")) { S.laysFiltro[x.dataset.l] = !S.laysFiltro[x.dataset.l]; paint(); return }
  if (t.closest("#k4")) { if (S.ultimoResumo) mostrarResumo(S.ultimoResumo); return }
  if (t.closest("#pick")) { escolherArquivos(); return }
  x = t.closest("button");
  var a = x && x.id;
  if (a == "bp") escolherPasta();
  else if (a == "bf") escolherArquivos();
  else if (a == "fav") abrirFavoritos(x);
  else if (a == "flt") abrirFiltros();
  else if (a == "det") campos("Detalhes", S.files[S.sel].campos);
  else if (a == "cp") copiar("Arquivo original\tNovo caminho\tLayout\tStatus\tAvisos\tConta\tValidação\n" + S.files[S.sel].tsv, "Linha copiada (cole no Excel).");
  else if (a == "clr") api("arquivos_limpar").then(function (v) { S.filter = "Todos"; S.laysFiltro = {}; S.validacao = ""; aplicarVisao(v); msg("Lista limpa."); situacaoPill("Aguardando") }, falha);
  else if (a == "re") reanalisar();
  else if (a == "go") S.processando ? pedirCancelamento() : processarReal();
  else ref.call(this, e);
 };
 $("sub").checked = S.sub;
 $("view").ondblclick = function (e) { var r = e.target.closest("[data-r]"); if (r) campos("Detalhes", S.files[+r.dataset.r].campos) };
};

function trocarBanco(i) {
 if (S.busy || i == S.bank) return;
 S.bank = i; S.laysFiltro = {};
 api("arquivos_banco", nomeBanco().codigo).then(function (r) { S.nom = r.nomenclatura; if (S.caminhos.length) analisar(); else { paint(); msg("Selecione o banco, os arquivos e processe a padronização.") } }, falha);
}
function reanalisar() { if (S.caminhos.length && !S.busy) analisar() }
function escolherPasta() { if (S.busy) return; api("selecionar_pasta", S.sub, S.caminhos).then(receberSelecao, falha) }
function escolherArquivos() { if (S.busy) return; api("selecionar_arquivos", S.caminhos).then(receberSelecao, falha) }
function receberSelecao(r) {
 if (!r) return;
 if (r.recusados.length) aviso(r.mensagem, "a", "Itens ignorados");
 var novos = r.aceitos.map(function (a) { return a.c });
 if (!novos.length) { if (!r.recusados.length) aviso(r.mensagem, "a"); return }
 usarCaminhos(novos);
}
function abrirFavoritos(botao) {
 api("favoritos_listar").then(function (r) {
  if (r.erro) { alerta(r.erro, "SPTA", "e"); return }
  var pastas = S.caminhos.filter(function (c) { return !/\.[a-z0-9]{2,5}$/i.test(c) });
  var itens = [{sec: "FAVORITOS"}];
  r.favoritos.forEach(function (f) { itens.push({t: f.rotulo + (f.existe ? "" : "   (pasta não encontrada)"), f: function () { usarFavorito(f) }}) });
  if (!r.favoritos.length) itens.push({t: "Nenhum favorito ainda", off: true, f: function () {}});
  itens.push("-", {t: "Adicionar pasta atual aos favoritos", off: pastas.length != 1, f: function () { api("favoritos_adicionar", pastas[0]).then(function (x) { x.erro ? alerta(x.erro, "SPTA", "e") : aviso(x.mensagem) }, falha) }});
  if (r.favoritos.length) {
   itens.push({t: "Renomear favorito...", f: function () { escolherFavorito(r.favoritos, "Renomear favorito", renomearFavorito) }});
   itens.push({t: "Remover favorito...", f: function () { escolherFavorito(r.favoritos, "Remover favorito", removerFavorito) }});
  }
  if (r.recentes.length) { itens.push("-", {sec: "ÚLTIMOS USADOS"}); r.recentes.forEach(function (p) { itens.push({t: p, f: function () { S.caminhos = []; usarCaminhos([p]) }}) }) }
  menuSuspenso(botao, itens);
 }, falha);
}
function escolherFavorito(lista, titulo, acao) {
 janela({titulo: titulo, corpo: '<select class="inp" id="favsel" style="width:100%">' + opcoes(lista.map(function (f) { return [f.id, f.rotulo] })) + "</select>",
  botoes: [{t: "Cancelar", v: null}, {t: "Continuar", v: "ok", cls: "pri"}], antes: function (v, f) { escolherFavorito.id = +f.querySelector("#favsel").value }})
  .then(function (v) { if (v) acao(lista.find(function (f) { return f.id == escolherFavorito.id })) });
}
function usarFavorito(f) { api("favoritos_usar", f.id).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "a"); else { S.caminhos = []; usarCaminhos([r.caminho]) } }, falha) }
function renomearFavorito(f) {
 perguntar("Novo nome para o favorito:\n" + f.caminho, f.rotulo).then(function (nome) { if (nome != null) api("favoritos_renomear", f.id, nome).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "e") }, falha) });
}
function removerFavorito(f) {
 confirmar("Remover dos favoritos?\n\n" + f.caminho + "\n\nA pasta e os arquivos não são alterados.").then(function (ok) { if (ok) api("favoritos_remover", f.id).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "e") }, falha) });
}
function abrirFiltros() {
 var bco = nomeBanco();
 var corpo = '<p class="nota">Layout (nenhum marcado = todos)</p><div class="abas">' + bco.layouts.map(function (l) { return '<label class="chk"><input type="checkbox" data-fl="' + esc(l) + '"' + (S.laysFiltro[l] ? " checked" : "") + ">" + esc(l) + "</label>" }).join("") + "</div>" +
  '<p class="nota" style="margin-top:16px">Validação</p><select class="inp" id="fval">' + opcoes([["", "Todas"], ["PRONTO", "PRONTO"], ["AVISO", "AVISO"], ["BLOQUEADO", "BLOQUEADO"]], S.validacao || "") + "</select>";
 janela({titulo: "Filtros", corpo: corpo, botoes: [{t: "Limpar filtros", v: "limpar"}, {t: "Aplicar", v: "ok", cls: "pri"}],
  antes: function (v, f) {
   if (v == "limpar") { S.laysFiltro = {}; S.validacao = ""; S.filter = "Todos" }
   else if (v == "ok") { S.laysFiltro = {}; f.querySelectorAll("[data-fl]").forEach(function (c) { if (c.checked) S.laysFiltro[c.dataset.fl] = true }); S.validacao = f.querySelector("#fval").value }
  }}).then(function () { paint() });
}

// ---- processar ---------------------------------------------------------------------------------
function processarReal() {
 if (S.busy) return;
 api("arquivos_confirmacao").then(function (c) {
  if (c.erro) { if (c.nomenclatura) { S.nom = c.nomenclatura; paint() } alerta(c.erro, "SPTA", "a"); return }
  confirmar(c.pergunta, {titulo: "Processar", sim: "Processar", nao: "Cancelar"}).then(function (ok) {
   if (!ok) return;
   api("arquivos_processar_iniciar").then(function (r) {
    if (r.erro) { alerta(r.erro, "SPTA", "e"); return }
    $("last").textContent = r.ultimo;
    S.busy = S.processando = true; S.step = 3; situacaoPill("Processando"); msg("Organizando arquivos..."); paint();
    acompanhar();
   }, falha);
  });
 }, falha);
}
function acompanhar() {
 api("arquivos_progresso").then(function (p) {
  if (p.rodando) { msg(p.texto); setTimeout(acompanhar, 250); return }
  S.busy = S.processando = false;
  if (p.erro) { situacaoPill("Erro"); msg("Erro: " + p.erro.split("\n").pop()); paint(); alerta(p.erro, "SPTA", "e"); return }
  aplicarVisao(p, true);
  S.status = p.estado; msg(p.mensagem); S.ultimoResumo = p.resumo_final; paint();
  var rf = p.resumo_final;
  aviso(rf.frase, rf.tipo == "erro" ? "e" : rf.tipo == "aviso" ? "a" : "", rf.titulo);
  mostrarResumo(rf);
 }, function (e) { setTimeout(acompanhar, 800) });
}
function pedirCancelamento() {
 confirmar("Cancelar o processamento?\n\nO arquivo em andamento é concluído (um arquivo nunca fica pela metade) e os demais permanecem na pasta de origem.", {titulo: "Cancelar", sim: "Cancelar processamento", nao: "Continuar", perigo: true})
  .then(function (ok) { if (ok) { api("arquivos_cancelar"); msg("Cancelando: terminando o arquivo atual (nenhum arquivo é interrompido no meio)…") } });
}
function mostrarResumo(rf) {
 var corpo = "<p>" + esc(rf.frase) + "</p>" + kv(rf.contagens.map(function (c) { return [c[0], String(c[1])] })) +
  (rf.problemas.length ? '<h2 style="font-size:16px;margin:16px 0 8px">Itens que pedem atenção</h2>' + tabela(["Situação", "Arquivo"], rf.problemas.map(function (p) { return {valores: p} })) : "") +
  (rf.falhas.length ? '<p class="err" style="margin-top:12px">' + esc(rf.falhas.join("\n")) + "</p>" : "") +
  (rf.logs.length ? '<h2 style="font-size:16px;margin:16px 0 8px">Log CSV</h2>' + rf.logs.map(function (l, i) { return '<div class="linha" style="align-items:center;margin-bottom:6px"><span class="mono" style="flex:1">' + esc(l) + "</span>" + b("", "open", "Abrir", "sm", ' data-log="' + i + '"') + b("", "folder", "Abrir pasta", "sm", ' data-pasta="' + i + '"') + "</div>" }).join("") : "") +
  (rf.execucao_id ? '<p class="nota" style="margin-top:12px">Execução ' + esc(rf.execucao_id) + " — fica no Histórico, onde pode ser desfeita.</p>" : "");
 janela({titulo: rf.titulo, corpo: corpo, larga: true, botoes: [{t: "Exportar CSV…", v: "csv", i: "down"}, {t: "Fechar", v: null, cls: "pri"}],
  aberta: function (f) {
   f.querySelector(".corpo").addEventListener("click", function (e) {
    var x = e.target.closest("[data-log],[data-pasta]");
    if (!x) return;
    if (x.dataset.log != null) api("abrir_arquivo", rf.logs[+x.dataset.log]).then(function (r) { if (r.erro) alerta(r.erro) });
    else api("abrir_local", rf.logs[+x.dataset.pasta]);
   });
  },
  antes: function (v) {
   if (v != "csv") return true;
   api("dialogo_salvar", rf.nome_csv, ["CSV separado por ponto e vírgula (*.csv)"]).then(function (d) { if (d) api("arquivos_exportar_resumo", d).then(function (r) { r.erro ? alerta(r.erro, "SPTA", "e") : aviso(r.mensagem) }, falha) });
   return false;
  }});
}

// atalhos desta tela (comum.js despacha)
window.TELA_ARQUIVOS = {atalho: function (a) {
 if (!S.real) return;
 if (a == "pasta") escolherPasta();
 else if (a == "arquivos") escolherArquivos();
 else if (a == "processar") { if (!S.processando) processarReal() }
 else if (a == "reanalisar") reanalisar();
 else if (a == "cancelar" && S.processando) pedirCancelamento();
 else if (a == "cancelar" && document.activeElement == $("q") && S.q) { $("q").value = S.q = ""; paint() }
}, tecla: function (e) {
 // lista: ↑/↓ mudam a linha atual e Enter abre os detalhes (como na tela antiga)
 if (!S.real || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
 var linhas = Array.prototype.map.call(document.querySelectorAll("#lista [data-r]"), function (r) { return +r.dataset.r });
 if (!linhas.length) return;
 var pos = linhas.indexOf(S.sel);
 if (e.key == "ArrowDown" || e.key == "ArrowUp") { e.preventDefault(); S.sel = linhas[Math.max(0, Math.min(linhas.length - 1, pos + (e.key == "ArrowDown" ? 1 : -1)))]; paint(); var el = document.querySelector("#lista .sel"); if (el) el.scrollIntoView({block: "nearest"}) }
 else if (e.key == "Enter" && S.sel >= 0) { e.preventDefault(); campos("Detalhes", S.files[S.sel].campos) }
}};

// ---- arrastar e soltar real: extratos aqui, PDFs na tela Renomear PDF ----------------------------
window.sptaEstadoDrop = function () {
 var pdf = DROP.zona == "pdf" || cur == "Renomear PDF"; // na tela Renomear PDF, solto em qualquer lugar
 var r = {naZona: !!S.dropNaZona || pdf, zona: pdf ? "pdf" : "arquivos", sub: !!S.sub, caminhos: S.real ? S.caminhos : S.files.map(function (f) { return f.c }).filter(Boolean)};
 S.dropNaZona = false; DROP.zona = "";
 return r;
};
var receberSoltosRef = window.sptaReceberSoltos;
window.sptaReceberSoltos = function (r) {
 if (!S.real) return receberSoltosRef(r);
 receberSelecao(r);
};

// ---- liga o modo real quando o aplicativo está pronto ------------------------------------------
PRONTO.then(function () {
 return api("arquivos_estado").then(function (e) {
  S.real = true; S.bancos = e.bancos; S.files = []; S.caminhos = []; S.laysFiltro = {}; S.validacao = "";
  S.bank = Math.max(0, e.bancos.findIndex(function (x) { return x.codigo == e.banco }));
  S.nom = e.nomenclatura; S.step = 1; S.status = "Aguardando"; S.resumo = {}; S.motivo = "Selecione ao menos um arquivo ou pasta";
  if (e.ultimo) $("last").textContent = e.ultimo;
  if (cur == "Arquivos bancários") { drawFiles(); TELA = window.TELA_ARQUIVOS }
  msg("Selecione o banco, os arquivos e processe a padronização.");
 });
}).catch(function () {});
