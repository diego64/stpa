/* =================================================================================================
 *  SPTA | ui/js/telas/operacao.js — telas Agendamento e Monitoramento (grupo OPERAÇÃO)
 *  Agendamento   → as duas tarefas do Agendador do Windows (situação, última e próxima
 *                  execução, o que executa), Executar agora, Pausar/Retomar, Registrar ou
 *                  alterar (pasta EDI ou de extratos, horários) e Remover tarefas
 *  Monitoramento → pastas monitoradas (Novo, Alterar, Excluir, Ativar/Pausar, Verificar agora)
 *                  e arquivos detectados (Pendentes/Todos, Abrir em Arquivos bancários,
 *                  Dispensar); a lista se atualiza sozinha quando o serviço verifica as pastas
 *  Regras        → spta.agendamento e spta.monitoramento, pela ponte (telas_web/)
 *  ============================================================================================ */
(function () {
 // ---------------------------------------------------------------- Agendamento
 var AG = {pasta: "", inicio: "07:30", intervalo: "30", fim: "", resumo: "18:00", carregou: false, ocupado: false, msg: "", erro: false};
 SPTA_TELAS["Agendamento"] = function (view) {
  var SUB = "Tarefas do SPTA no Agendador de Tarefas do Windows: organização automática dos extratos e resumo diário por e-mail/Teams.";
  if (!noApp()) { semApp(view, "Agendamento", SUB); return }
  var dados = null;
  function desenhar() {
   var h = cab("Agendamento", SUB, b("ag-atu", "ref", "Atualizar")) + '<div class="tela">';
   h += '<p class="nota ' + (AG.erro ? "err" : "") + '" style="margin:0">' + esc(AG.msg) + "</p>";
   (dados ? dados.tarefas : []).forEach(function (t) {
    h += '<div class="card"><h2>' + esc(t.titulo) + '</h2><p class="nota">' + esc(t.explicacao) + "</p>" +
     '<dl class="kv"><dt>Situação</dt><dd><span class="bg ' + t.cor + '">' + esc(t.estado) + "</span></dd>" +
     "<dt>Última execução</dt><dd" + (t.falhou ? ' class="err"' : "") + ">" + esc(t.ultima) + "</dd><dt>Próxima execução</dt><dd>" + esc(t.proxima) +
     '</dd><dt>Executa</dt><dd class="mono">' + esc(t.acoes) + "</dd></dl>" +
     '<div class="linha" style="margin-top:14px">' + b("", "play", "Executar agora", "sm", ' data-ag="executar" data-t="' + esc(t.nome) + '"' + (t.existe && !AG.ocupado ? "" : " disabled")) +
     b("", t.pausada ? "play" : "pause", t.pausada ? "Retomar" : "Pausar", "sm", ' data-ag="' + (t.pausada ? "retomar" : "pausar") + '" data-t="' + esc(t.nome) + '"' + (t.existe && !AG.ocupado ? "" : " disabled")) + "</div></div>";
   });
   if (!dados) h += '<div class="card"><p class="nota">consultando…</p></div>';
   h += '<div class="card"><h2>Registrar ou alterar</h2><p class="nota">Informe a pasta EDI (com 001\\EXTRATO, 341\\EXTRATO... dentro) ou uma pasta de extratos. Registrar de novo substitui a tarefa atual.</p>' +
    '<div class="linha"><label class="fld cresce">Pasta<input class="inp" id="ag-pasta" value="' + esc(AG.pasta) + '"></label>' + b("ag-sel", "folder", "Selecionar…") + "</div>" +
    '<p class="sug" id="ag-tipo"></p><div class="linha" style="margin-top:10px">' +
    [["inicio", "Início (HH:MM)"], ["intervalo", "Intervalo (min)"], ["fim", "Fim (opcional)"], ["resumo", "Resumo às (opcional)"]].map(function (c) { return '<label class="fld">' + c[1] + '<input class="inp" size="10" data-campo="' + c[0] + '" value="' + esc(AG[c[0]]) + '"></label>' }).join("") +
    '</div><div class="linha" style="margin-top:16px">' + b("ag-reg", "ck", "Registrar", "pri", AG.ocupado ? " disabled" : "") + b("ag-rem", "trash", "Remover tarefas", "dng", AG.ocupado ? " disabled" : "") + "</div></div></div>";
   view.innerHTML = h;
   descrever();
  }
  function descrever() { api("agendamento_descrever_pasta", AG.pasta).then(function (t) { var e = $("ag-tipo"); if (e) e.textContent = t }) }
  function consultar() {
   AG.msg = "Aguarde…"; AG.erro = false; desenhar();
   api("agendamento_consultar").then(function (r) {
    if (r.erro) { AG.msg = r.erro; AG.erro = true; dados = {tarefas: []} }
    else { dados = r; AG.msg = ""; if (!AG.carregou && r.pasta) AG.pasta = r.pasta; AG.carregou = true }
    if (cur == "Agendamento") desenhar();
   }, falha);
  }
  function acao(nome, args) {
   AG.ocupado = true; AG.msg = "Aguarde…"; AG.erro = false; desenhar();
   api.apply(null, [nome].concat(args)).then(function (r) {
    AG.ocupado = false; AG.msg = r.mensagem; AG.erro = !r.ok;
    if (!r.ok && nome == "agendamento_registrar" && r.mensagem.indexOf("Falhou") != 0) { desenhar(); alerta(r.mensagem, "SPTA", "e"); return }
    consultar();
   }, function (e) { AG.ocupado = false; falha(e); consultar() });
  }
  view.onclick = function (e) {
   var x = e.target.closest("button");
   if (!x || x.disabled) return;
   if (x.dataset.ag) acao("agendamento_acao", [x.dataset.t, x.dataset.ag]);
   else if (x.id == "ag-atu") consultar();
   else if (x.id == "ag-sel") api("dialogo_pasta", "Pasta EDI ou pasta dos extratos").then(function (p) { if (p) { AG.pasta = p; $("ag-pasta").value = p; descrever() } });
   else if (x.id == "ag-reg") acao("agendamento_registrar", [{pasta: AG.pasta, inicio: AG.inicio, intervalo: AG.intervalo, fim: AG.fim, resumo: AG.resumo}]);
   else if (x.id == "ag-rem") confirmar("Remover as tarefas do SPTA do Agendador?\n\nOs extratos deixam de ser organizados automaticamente.", {sim: "Remover tarefas", perigo: true}).then(function (ok) { if (ok) acao("agendamento_remover", []) });
  };
  view.oninput = function (e) {
   var t = e.target;
   if (t.id == "ag-pasta") { AG.pasta = t.value; adiar("ag", descrever, 250) }
   else if (t.dataset.campo) AG[t.dataset.campo] = t.value;
  };
  desenhar(); consultar();
  return {atalho: function (a) { if (a == "reanalisar") consultar() }};
 };

 // ---------------------------------------------------------------- Monitoramento
 var MO = {sel: null, mostrar: "Pendentes", arqSel: {}, versao: -1};
 SPTA_TELAS["Monitoramento"] = function (view) {
  var SUB = "Detecta extratos .RET novos nas pastas configuradas enquanto o SPTA está aberto. Nada é processado sozinho.";
  if (!noApp()) { semApp(view, "Monitoramento", SUB); return }
  var d = null, ultimoClique = -1;
  function monitorSel() { return d && d.monitores.find(function (m) { return m.id === MO.sel }) || null }
  function desenhar() {
   var m = monitorSel(), tem = !!m, idsSel = Object.keys(MO.arqSel).filter(function (k) { return MO.arqSel[k] });
   var h = cab("Monitoramento", SUB, b("mo-ver", "ref", "Verificar agora", "", tem ? ' title="Verifica agora a pasta do monitor selecionado"' : " disabled")) + '<div class="tela">';
   if (d.aviso) h += '<p class="nota" style="margin:0">' + esc(d.aviso) + "</p>";
   h += '<div class="card"><div class="ch"><h2>Pastas monitoradas</h2><div class="linha">' +
    b("mo-novo", "plus", "Novo monitor", "pri sm") + b("mo-alt", "edit", "Alterar", "sm", tem ? "" : " disabled") + b("mo-exc", "trash", "Excluir", "dng sm", tem ? "" : " disabled") +
    b("mo-atv", tem && m.ativo ? "pause" : "play", tem && m.ativo ? "Pausar" : "Ativar", "sm", tem ? "" : " disabled") + "</div></div>" +
    tabela(["Monitor", "Pasta", "Banco", "Layouts", "Intervalo", "Ação", "Situação", "Última verificação", ["Pendentes", "num"]],
     d.monitores.map(function (x) { return {valores: x.valores, tag: x.tag, chave: x.id} }), {id: "mo-tm", sel: MO.sel, vazio: "Nenhuma pasta monitorada. Clique em Novo monitor."});
   if (tem && m.erro) h += '<p class="nota err" style="margin:10px 0 0">' + esc(m.erro) + "</p>";
   h += '</div><div class="card"><div class="ch"><h2>Arquivos detectados</h2><div class="linha" style="align-items:center"><span class="nota" style="margin:0">Mostrar</span><select class="inp" id="mo-most">' + opcoes(d.mostrar, MO.mostrar) + "</select>" +
    b("mo-disp", "x", "Dispensar", "sm", (idsSel.length || d.arquivos.length) ? ' title="Tira da lista de pendentes. O arquivo não é alterado; se mudar, volta a aparecer."' : " disabled") +
    b("mo-levar", "play", "Abrir em Arquivos bancários", "pri sm", d.arquivos.length ? ' title="Abre os arquivos selecionados (ou todos os pendentes do monitor selecionado) na tela Arquivos bancários. Lá você confere e clica em Processar."' : " disabled") + "</div></div>" +
    tabela(["Detectado em", "Monitor", "Arquivo", "Tamanho", "Layout", "Validação", "Situação", "Observações"],
     d.arquivos.map(function (a) { return {valores: a.valores, tag: a.tag, cls: MO.arqSel[a.id] ? "sel" : ""} }), {id: "mo-ta", vazio: "Nenhum arquivo " + (MO.mostrar == "Pendentes" ? "pendente." : "detectado.")}) +
    '<p class="sug">Clique para selecionar; Ctrl+clique ou Shift+clique para vários.</p></div></div>';
   view.innerHTML = h;
  }
  function carregar() {
   return api("monitor_dados", MO.mostrar).then(function (r) {
    if (r.erro) { view.innerHTML = cab("Monitoramento", SUB) + '<div class="tela"><p class="nota err">' + esc(r.erro) + "</p></div>"; return }
    d = r; MO.versao = r.versao;
    var ids = {}; r.arquivos.forEach(function (a) { ids[a.id] = true });
    Object.keys(MO.arqSel).forEach(function (k) { if (!ids[k]) delete MO.arqSel[k] });
    if (cur == "Monitoramento") desenhar();
   }, falha);
  }
  function alvos() {
   var sel = d.arquivos.filter(function (a) { return MO.arqSel[a.id] });
   if (sel.length) return sel;
   return d.arquivos.filter(function (a) { return a.pendente && (MO.sel == null || a.monitor_id == MO.sel) });
  }
  function editar(id) {
   api("monitor_form", id).then(function (f) {
    var m = f.monitor;
    function layoutsHtml(banco, marcados) {
     var bco = f.bancos.find(function (x) { return x.codigo == banco });
     return (bco.layouts.length ? bco.layouts.map(function (l) { return '<label class="chk"><input type="checkbox" data-lay="' + esc(l) + '"' + (marcados.indexOf(l) >= 0 ? " checked" : "") + ">" + esc(l) + "</label>" }).join("") : "") +
      '<span class="sug">' + (bco.layouts.length ? "nenhum marcado = todos" : "formato do banco ainda não cadastrado") + "</span>";
    }
    var corpo = '<div style="display:flex;flex-direction:column;gap:12px">' +
     '<label class="fld">Nome<input class="inp" id="me-nome" value="' + esc(m.nome) + '"></label>' +
     '<div class="linha"><label class="fld cresce">Pasta monitorada<input class="inp" id="me-pasta" value="' + esc(m.pasta) + '"></label>' + b("me-proc", "folder", "Procurar...") + "</div>" +
     '<label class="chk"><input type="checkbox" id="me-sub"' + (m.incluir_subpastas ? " checked" : "") + ">Incluir subpastas</label>" +
     '<label class="fld">Banco<select class="inp" id="me-banco">' + opcoes(f.bancos.map(function (x) { return [x.codigo, x.nome] }), m.banco) + "</select></label>" +
     '<div class="fld">Layouts aceitos<div class="abas" id="me-lays">' + layoutsHtml(m.banco, m.layouts) + "</div></div>" +
     '<label class="fld">Intervalo<select class="inp" id="me-int">' + opcoes(f.intervalos, m.intervalo) + "</select></label>" +
     '<label class="fld">Ação<select class="inp" id="me-acao">' + opcoes(f.acoes, m.acao) + '</select></label><p class="sug" id="me-desc"></p>' +
     '<div class="fld">Automático<span class="sug">' + esc(f.automatico) + '</span></div><p class="err" id="me-err" style="white-space:pre-line;margin:0"></p></div>';
    function atual(fd) {
     return {id: m.id, ativo: m.ativo, nome: fd.querySelector("#me-nome").value, pasta: fd.querySelector("#me-pasta").value, banco: fd.querySelector("#me-banco").value,
      layouts: Array.prototype.map.call(fd.querySelectorAll("[data-lay]:checked"), function (c) { return c.dataset.lay }),
      incluir_subpastas: fd.querySelector("#me-sub").checked, intervalo: +fd.querySelector("#me-int").value, acao: fd.querySelector("#me-acao").value};
    }
    function conferir(fd) {
     var a = atual(fd);
     fd.querySelector("#me-desc").textContent = f.descricoes[a.acao] || "";
     return api("monitor_conferir", a).then(function (erros) { fd.querySelector("#me-err").textContent = erros.map(function (e) { return "• " + e }).join("\n"); fd.querySelector('[data-b="1"]').disabled = erros.length > 0; return erros });
    }
    janela({titulo: m.id == null ? "Novo monitor" : "Alterar monitor", corpo: corpo,
     esquerda: m.id == null ? '<span class="sug esq">O monitor é salvo PAUSADO; ative-o na lista.</span>' : "",
     botoes: [{t: "Cancelar", v: null}, {t: "Salvar", v: "ok", cls: "pri", i: "ck"}],
     aberta: function (fd, fechar) {
      fd.addEventListener("input", function () { adiar("me", function () { conferir(fd) }, 200) });
      fd.addEventListener("change", function (e) {
       if (e.target.id == "me-banco") fd.querySelector("#me-lays").innerHTML = layoutsHtml(e.target.value, []);
       conferir(fd);
      });
      fd.querySelector("#me-proc").onclick = function () { api("dialogo_pasta", "Pasta a monitorar").then(function (p) { if (p) { fd.querySelector("#me-pasta").value = p; conferir(fd) } }) };
      conferir(fd);
     },
     antes: function (v, fd) {
      if (v != "ok") return true;
      api("monitor_salvar", atual(fd)).then(function (r) {
       if (r.erros.length) { fd.querySelector("#me-err").textContent = r.erros.map(function (e) { return "• " + e }).join("\n"); return }
       fd.remove(); JANELAS.pop(); MO.sel = r.id; carregar();
      }, falha);
      return false;
     }});
   }, falha);
  }
  view.onclick = function (e) {
   var tr = e.target.closest("tr[data-i]"), x;
   if (tr && tr.closest("#mo-tm")) { MO.sel = d.monitores[+tr.dataset.i].id; desenhar(); return }
   if (tr && tr.closest("#mo-ta")) {
    var i = +tr.dataset.i, a = d.arquivos[i];
    if (e.shiftKey && ultimoClique >= 0) { for (var j = Math.min(i, ultimoClique); j <= Math.max(i, ultimoClique); j++) MO.arqSel[d.arquivos[j].id] = true }
    else if (e.ctrlKey) MO.arqSel[a.id] = !MO.arqSel[a.id];
    else { var so = MO.arqSel[a.id] && Object.keys(MO.arqSel).filter(function (k) { return MO.arqSel[k] }).length == 1; MO.arqSel = {}; if (!so) MO.arqSel[a.id] = true }
    ultimoClique = i; desenhar(); return;
   }
   x = e.target.closest("button");
   if (!x || x.disabled) return;
   var m = monitorSel();
   if (x.id == "mo-novo") editar(null);
   else if (x.id == "mo-alt") editar(m.id);
   else if (x.id == "mo-exc") confirmar("Excluir o monitor '" + m.nome + "'?\n\nA lista do que ele detectou também é apagada. A pasta e os arquivos não são alterados.", {sim: "Excluir", perigo: true}).then(function (ok) { if (ok) api("monitor_excluir", m.id).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "e"); MO.sel = null; carregar() }, falha) });
   else if (x.id == "mo-atv") {
    var ativar = !m.ativo;
    (ativar ? confirmar("Ativar o monitor '" + m.nome + "'?\n\nPasta: " + m.pasta + "\nVerificação: a cada " + m.rotulo_intervalo + ", enquanto o SPTA estiver aberto.\nAção: " + m.rotulo_acao + ".\n\nNenhum arquivo será movido, copiado ou apagado pelo monitoramento.", {sim: "Ativar"}) : Promise.resolve(true))
     .then(function (ok) { if (ok) api("monitor_definir_ativo", m.id, ativar).then(function (r) { if (r.erro) alerta(r.erro, "SPTA", "e"); carregar() }, falha) });
   }
   else if (x.id == "mo-ver") { api("monitor_verificar", m.id); aviso("Verificando " + m.nome + "…") }
   else if (x.id == "mo-disp") {
    var al = alvos();
    if (!al.length) return;
    confirmar("Dispensar " + al.length + " arquivo(s) da lista de pendentes?\n\nOs arquivos não são alterados.", {sim: "Dispensar"}).then(function (ok) { if (ok) api("monitor_dispensar", al.map(function (a) { return a.id })).then(function () { MO.arqSel = {}; carregar() }, falha) });
   }
   else if (x.id == "mo-levar") {
    var pend = alvos().filter(function (a) { return a.pendente });
    if (!pend.length) { alerta("Nenhum arquivo pendente selecionado."); return }
    api("monitor_levar", pend.map(function (a) { return a.id })).then(function (r) {
     if (r.erro) { alerta(r.erro, "SPTA", "e"); carregar(); return }
     if (r.aviso) aviso(r.aviso, "a");
     MO.arqSel = {}; window.abrirEmArquivos(r.banco, r.caminhos);
    }, falha);
   }
  };
  view.ondblclick = function (e) { var tr = e.target.closest("#mo-tm tr[data-i]"); if (tr) editar(d.monitores[+tr.dataset.i].id) };
  view.onchange = function (e) { if (e.target.id == "mo-most") { MO.mostrar = e.target.value; MO.arqSel = {}; carregar() } };
  view.innerHTML = cab("Monitoramento", SUB) + '<div class="tela"><p class="nota">Carregando…</p></div>';
  carregar();
  // só relê o banco quando o serviço fez uma verificação nova
  var relogio = setInterval(function () {
   if (cur != "Monitoramento") { clearInterval(relogio); return }
   if (JANELAS.length) return;
   api("monitor_versao").then(function (v) { if (v != MO.versao) carregar() }).catch(function () {});
  }, 2000);
  return {atalho: function (a) { if (a == "reanalisar") carregar() }};
 };
})();
