/* =================================================================================================
 *  SPTA | ui/js/app.js — comportamento da interface web (JavaScript puro, sem build)
 *  Origem  → <script> de docs/referencia/padronizacao.html: menu lateral (12 itens), tela
 *            Arquivos bancários e dados simulados. Mudanças em relação a ela: validação de
 *            formato e de 100 MB em add(), o drop com caminhos reais no pywebview e o menu, que
 *            abre as telas de js/telas/ (abrirTela, em js/comum.js)
 *  Soltar  → realce da dropzone igual à referência (classe "over"); no pywebview o drop só marca
 *            S.dropNaZona e o Python devolve a lista por window.sptaReceberSoltos
 *  Ponte   → no pywebview, window.pywebview.api (src/spta/ponte_web.py) fica disponível depois
 *            do evento "pywebviewready"; js/arquivos.js liga os dados reais desta tela
 *  ============================================================================================ */
var $=function(i){return document.getElementById(i)};
function ic(n){return '<svg class="i"><use href="#'+n+'"/></svg>'}
var NAV=[["OPERAÇÃO",[["Arquivos bancários","bank"],["Renomear PDF","pdf"],["Agendamento","cal"],["Monitoramento","eye"]]],
["CONSULTAS",[["Histórico","hist"],["Lançamentos","calc"],["Contas","users"],["Painel","chart"],["Logs","list"]]],
["SISTEMA",[["Layouts","grid"],["Configurações","gear"],["Ajuda","help"]]]];
var cur="Arquivos bancários";
function drawNav(){
 var h='<div class="brand"><div class="lg"></div><span>Padronização<br>de Arquivos</span></div>';
 NAV.forEach(function(s){h+='<div class="sec">'+s[0]+'</div>';s[1].forEach(function(n){h+='<button class="nav'+(n[0]==cur?' on':'')+'" data-n="'+n[0]+'" title="'+n[0]+'">'+ic(n[1])+'<span>'+n[0]+'</span></button>'})});
 h+='<div class="user"><div class="av"></div><div>Operador<small>Financeiro</small></div></div>';$("side").innerHTML=h;
}
$("side").onclick=function(e){var b=e.target.closest(".nav");if(!b)return;abrirTela(b.dataset.n)};
var BANKS=[["Banco do Brasil","001",["CNAB240","CNAB200","TEXTO"]],["Itaú Unibanco","341",["CNAB240","CNAB400","TEXTO"]],["Bradesco","237",["CNAB240","CNAB400"]],["Caixa Econômica Federal","104",["CNAB240","CNAB150"]]];
var S={bank:0,lay:0,sel:-1,filter:"Todos",q:"",sub:false,step:1,status:"Pronto para processar",busy:false,
files:[{n:"BB_PAGAMENTOS_20250129.rem",m:12.4,s:"p"},{n:"BB_LIQUIDACAO_20250129.ret",m:4.7,s:"p"},{n:"BB_TED_20250129.cnab",m:18.1,s:"p"}]};
var LBL={s:"Sucesso",a:"Aviso",e:"Erro"};
function btn(id,i,t,c){return '<button class="btn'+(c?' '+c:'')+'" id="'+id+'">'+ic(i)+t+'</button>'}
function drawFiles(){
 $("view").innerHTML=
 '<div class="top"><div><h1>Arquivos bancários</h1><p class="sub">Selecione o banco, os arquivos e processe a padronização.</p></div><div style="display:flex;gap:8px;align-self:flex-start">'+btn("re","ref","Reanalisar")+'<button class="btn" id="th">'+ic("moon")+'<span id="tht">Tema escuro</span></button></div></div>'+
 '<div class="stepper" id="stp"></div><div class="cols"><section>'+
 '<h2>Selecione o banco</h2><div class="banks" id="banks"></div>'+
 '<div class="lays"><span class="tag fix" id="cmp"></span>Layouts:<span id="lays" style="display:contents"></span></div>'+
 '<h2>Selecione os arquivos</h2>'+
 '<div class="drop" id="drop">'+ic("up")+'<b>Arraste e solte os arquivos aqui</b><span>ou <a id="pick">selecione no seu computador</a></span>'+
 '<small>Formatos aceitos: .rem, .ret, .cnab, .txt &nbsp;|&nbsp; Tamanho máximo por arquivo: 100 MB</small>'+
 '<div class="acts">'+btn("bp","folder","Selecionar pasta...")+btn("bf","file","Selecionar arquivo(s)...")+btn("fav","star","Favoritos")+'<label><input type="checkbox" id="sub">Incluir subpastas</label></div></div>'+
 '<div class="nom">Nomenclatura: Padrão SPTA &nbsp;→&nbsp; 12.2026\\01.12\\882.txt &nbsp;(exemplo)</div>'+
 '<div class="lh"><b id="cnt"></b><button class="clear" id="clr">'+ic("trash")+'Limpar lista</button></div>'+
 '<div class="tools"><label class="srch">'+ic("search")+'<input id="q" placeholder="Pesquisar arquivo... (Ctrl+F)"></label>'+btn("flt","filter","Filtros")+btn("det","info","Detalhes")+btn("cp","copy","Copiar seleção")+'</div>'+
 '<div class="tools" style="margin-top:-2px"><span style="color:var(--muted);font-size:14px">Mostrar:</span><span id="fl" style="display:contents"></span></div>'+
 '<div id="lista"></div></section>'+
 '<section class="right"><div class="kpi">'+ic("doc")+'<div><small>Total de arquivos</small><strong id="k1"></strong></div></div>'+
 '<div class="kpi"><div class="dot">'+ic("ck")+'</div><div><small>Processados com sucesso</small><strong id="k2"></strong></div></div>'+
 '<div class="kpi">'+ic("warn")+'<div><small>Erros</small><strong id="k3"></strong></div></div>'+
 '<div class="kpi">'+ic("pulse")+'<div><small>Status</small><span class="pill" id="k4"></span></div></div>'+
 '<button class="go" id="go">'+ic("play")+'Processar</button></section></div>'+
 '<input type="file" id="inf" multiple hidden accept=".ret,.rem,.cnab,.txt"><input type="file" id="ind" webkitdirectory hidden>';
 bind();paint();
}
function paint(){
 var b=BANKS[S.bank],f=S.files;
 $("banks").innerHTML=BANKS.map(function(x,i){return '<button class="bank'+(i==S.bank?' on':'')+'" data-b="'+i+'">'+(i==S.bank?'<span class="ck">'+ic("ck")+'</span>':ic("bank"))+x[0]+'</button>'}).join("");
 $("cmp").textContent="COMPE "+b[1];
 $("lays").innerHTML=b[2].map(function(l,i){return '<button class="tag'+(i==S.lay?' on':'')+'" data-l="'+i+'">'+l+'</button>'}).join("");
 var st=["Selecionar","Analisar/Validar","Processar"];
 $("stp").innerHTML=st.map(function(t,i){var c=i+1==S.step?" on":(i+1<S.step?" done":"");return '<div class="st'+c+'"><i>'+(i+1)+'</i><b>'+t+'</b></div>'}).join('<div class="ln"></div>');
 var ok=f.filter(function(x){return x.s=="s"||x.s=="a"}).length,er=f.filter(function(x){return x.s=="e"}).length;
 $("k1").textContent=f.length;$("k2").textContent=ok;$("k3").textContent=er;
 $("k4").textContent=S.status;$("k4").className="pill"+(S.busy?" busy":"");
 $("go").disabled=!f.length||S.busy;$("det").disabled=S.sel<0;$("cp").disabled=S.sel<0;
 $("cnt").textContent=f.length+(f.length==1?" arquivo selecionado":" arquivos selecionados");
 $("fl").innerHTML=["Todos","Sucesso","Avisos","Erros"].map(function(n){return '<button class="tag'+(S.filter==n?' on':'')+'" data-f="'+n+'">'+(S.filter==n?'✓ ':'')+n+'</button>'}).join("");
 var map={Sucesso:"s",Avisos:"a",Erros:"e"},q=S.q.toLowerCase();
 var vis=f.map(function(x,i){return[x,i]}).filter(function(p){return(S.filter=="Todos"||p[0].s==map[S.filter])&&p[0].n.toLowerCase().indexOf(q)>-1});
 $("lista").innerHTML=vis.length?vis.map(function(p){var x=p[0];return '<div class="fr'+(p[1]==S.sel?' sel':'')+'" data-r="'+p[1]+'">'+ic("file")+'<span class="n">'+x.n+'</span><em>'+x.m.toFixed(1).replace(".",",")+' MB</em>'+(LBL[x.s]?'<span class="bg '+x.s+'">'+LBL[x.s]+'</span>':'<span></span>')+'<button data-x="'+p[1]+'" aria-label="Remover">×</button></div>'}).join(""):'<div class="none">'+(f.length?"Nenhum arquivo neste filtro.":"Nenhum arquivo ainda. Arraste arquivos para a área acima.")+'</div>';
}
function msg(t){$("msg").textContent=t}
// Mesmas regras de src/spta/soltos_web.py (formatos e limite de 100 MB por arquivo)
var EXT=[".rem",".ret",".cnab",".txt"],LIMITE_MB=100;
function mb(m){return m.toFixed(1).replace(".",",")+" MB"}
function motivo(nome,bytes){
 if(!EXT.some(function(x){return nome.toLowerCase().slice(-x.length)==x}))return "formato não aceito; use .rem, .ret, .cnab ou .txt";
 if(bytes>LIMITE_MB*1048576)return mb(bytes/1048576)+"; o limite é "+LIMITE_MB+" MB por arquivo";
 return "";
}
function recusas(r){var t=r.slice(0,3).map(function(x){return x.n+" ("+x.motivo+")"});if(r.length>3)t.push("e mais "+(r.length-3));return " Recusado(s): "+t.join(", ")+"."}
function add(list){var r=[];Array.prototype.forEach.call(list,function(f){if(!S.sub&&f.webkitRelativePath&&f.webkitRelativePath.split("/").length>2)return;var m=motivo(f.name,f.size);if(m){r.push({n:f.name,motivo:m});return}S.files.push({n:f.name,m:f.size/1048576,s:"p"})});S.status="Pronto para processar";S.step=1;msg(S.files.length+" arquivo(s) na lista. Nada é alterado até clicar em Processar."+(r.length?recusas(r):""));paint()}
function bind(){
 $("view").onclick=function(e){
  var t=e.target,x;
  if(x=t.closest("[data-x]")){S.files.splice(+x.dataset.x,1);S.sel=-1;paint();return}
  if(x=t.closest("[data-b]")){S.bank=+x.dataset.b;S.lay=0;paint();return}
  if(x=t.closest("[data-l]")){S.lay=+x.dataset.l;paint();return}
  if(x=t.closest("[data-f]")){S.filter=x.dataset.f;paint();return}
  if(x=t.closest("[data-r]")){S.sel=+x.dataset.r;paint();return}
  if(t.closest("#pick")){$("inf").click();return}
  x=t.closest("button");if(!x)return;var a=x.id;
  if(a=="bp")$("ind").click();
  else if(a=="bf")$("inf").click();
  else if(a=="fav")msg("Favoritos: nenhuma pasta salva ainda.");
  else if(a=="flt")msg("Filtros avançados abrem aqui.");
  else if(a=="det")msg("Detalhes de "+S.files[S.sel].n+".");
  else if(a=="cp"){try{navigator.clipboard.writeText(S.files[S.sel].n)}catch(_){}msg("Seleção copiada.")}
  else if(a=="clr"){S.files=[];S.sel=-1;S.status="Aguardando";msg("Lista limpa.");paint()}
  else if(a=="re"){S.files.forEach(function(f){f.s="p"});S.status="Pronto para processar";S.step=1;msg("Arquivos reanalisados.");paint()}
  else if(a=="th"){var r=document.documentElement,dk=r.dataset.theme=="dark"||(r.dataset.theme!="light"&&matchMedia("(prefers-color-scheme:dark)").matches);r.dataset.theme=dk?"light":"dark";$("tht").textContent=dk?"Tema escuro":"Tema claro"}
  else if(a=="go")run();
 };
 $("sub").onchange=function(e){S.sub=e.target.checked};
 $("q").oninput=function(e){S.q=e.target.value;paint()};
 $("inf").onchange=function(e){add(e.target.files);e.target.value=""};
 $("ind").onchange=function(e){add(e.target.files);e.target.value=""};
 var p=$("drop");
 ["dragenter","dragover"].forEach(function(n){p.addEventListener(n,function(e){e.preventDefault();p.classList.add("over")})});
 ["dragleave","drop"].forEach(function(n){p.addEventListener(n,function(e){e.preventDefault();p.classList.remove("over")})});
 // no pywebview, quem lê os caminhos reais é o Python (spta.ponte_web.ao_soltar)
 p.addEventListener("drop",function(e){if(window.pywebview){S.dropNaZona=true;return}add(e.dataTransfer.files)});
}
function run(){
 S.busy=true;S.step=2;S.status="Validando…";msg("Validando layout "+BANKS[S.bank][2][S.lay]+"…");paint();
 setTimeout(function(){S.step=3;S.status="Processando…";msg("Padronizando arquivos…");paint()},900);
 setTimeout(function(){
  S.files.forEach(function(f,i){f.s=(i%5==4)?"e":(i%3==2)?"a":"s"});
  S.busy=false;S.status="Concluído";msg("Processamento concluído.");
  var d=new Date();$("last").textContent=d.toLocaleDateString("pt-BR")+" "+d.toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"});paint();
 },2300);
}
drawNav();drawFiles();

// ---- Arrastar e soltar com caminhos reais (pywebview) -----------------------------------------
// Soltar fora da dropzone não abre o arquivo na janela.
["dragover","drop"].forEach(function(n){window.addEventListener(n,function(e){e.preventDefault()})});
// O Python pergunta, a cada drop: foi na dropzone? subpastas? o que já está na lista?
window.sptaEstadoDrop=function(){
 var r={naZona:!!S.dropNaZona,sub:!!S.sub,caminhos:S.files.map(function(f){return f.c}).filter(Boolean)};
 S.dropNaZona=false;return r;
};
// ...e devolve o que entrou ({n, c, m}) e o resumo com os recusados.
window.sptaReceberSoltos=function(r){
 r.aceitos.forEach(function(a){S.files.push({n:a.n,c:a.c,m:a.m,s:"p"})});
 if(r.aceitos.length){S.status="Pronto para processar";S.step=1}
 if($("lista"))paint();
 msg(r.mensagem);
};

window.addEventListener("pywebviewready", function () {
 window.pywebview.api.versao().then(function (info) {
  document.documentElement.dataset.versao = info.versao;
 });
});
