'use strict';
const $=id=>document.getElementById(id);
const paths={globe:'M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20q9-10 0-20',link:'M10 14l4-4M8 11l-3 3a4 4 0 0 0 6 6l3-3M16 13l3-3a4 4 0 0 0-6-6l-3 3',paste:'M9 5H5v16h14V5h-4M9 3h6v4H9zM9 12h6M9 16h4',folder:'M2 6h8l2 2h10v12H2z',download:'M12 3v12m-5-5 5 5 5-5M3 15v6h18v-6',plus:'M12 4v16M4 12h16',external:'M14 3h7v7M21 3 10 14M10 5H4v15h15v-6',pulse:'M2 12h5l3-9 4 18 3-9h5',list:'M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1',tray:'M3 14l3-9h12l3 9v6H3zM3 14h5l2 3h4l2-3h5M12 1v11m-3-3 3 3 3-3',play:'M6 3v18l14-9Z',pause:'M8 5v14M16 5v14',up:'M6 15l6-6 6 6',down:'M6 9l6 6 6-6',remove:'M6 6l12 12M6 18 18 6',info:'M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0M12 11v6M12 7v.01'};
function icon(k){return '<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="'+paths[k]+'"/></svg>'}
document.querySelectorAll('[data-i]').forEach(e=>e.insertAdjacentHTML('afterbegin',icon(e.dataset.i)));
// Sites que o app sabe baixar, com o que muda em cada um.
const guide=[
 ['FileDitch','fileditchfiles.st','Automático','Começa sozinho, em qualquer idioma. Aceita várias conexões.'],
 ['Mocha','mocha.my','Automático','Aceita várias conexões. Se houver captcha, resolva e o download começa. Os links têm prazo: se a página disser que expirou, pegue um link novo.'],
 ['Rootz','rootz.so','Automático','Começa sozinho e aceita várias conexões. Se o site não estiver em inglês, talvez você precise clicar em Download.'],
 ['Filekeeper','filekeeper.net','Automático','Começa sozinho. Se houver captcha, resolva e o app aciona o botão.'],
 ['Datanodes','datanodes.to','Automático','O app aciona Continuar e Download grátis. Pode haver um captcha entre os dois. Em outros idiomas além de português e inglês, clique você nos botões.'],
 ['AkiraBox','akirabox.to','Pelo navegador do app','Colar o link aqui não funciona. Clique em Abrir principais sites de download, escolha um site e navegue até o arquivo. Ao clicar no link do AkiraBox, o app captura e começa sozinho. Costuma ser lento e pode pedir pausas.'],
 ['VikingFile','vikingfile.com','Com verificação','Faça a verificação do site quando a janela pedir. Se o servidor estiver sobrecarregado, deixe na fila: o app tenta de novo sozinho.'],
 ['1fichier','1fichier.com','Automático','Uma conexão por vez e cerca de 1 hora de espera entre downloads. O app aguarda e volta no horário. Evite pausar, porque o arquivo pode recomeçar do zero.'],
];
for(const [name,host,kind,text] of guide){
 const item=document.createElement('li'),head=document.createElement('div');item.dataset.host=host;
 for(const [tag,value,to] of [['b',name,head],['small',kind,head],['span',text,item]]){const x=document.createElement(tag);x.textContent=value;to.appendChild(x)}
 item.prepend(head);$('guide-list').appendChild(item);
}
$('info-open').onclick=()=>{$('guide').showModal();document.querySelector('.guide-body').scrollTop=0};
$('guide-close').onclick=()=>$('guide').close();
$('guide').onclick=e=>{if(e.target===$('guide'))$('guide').close()};
let api,data,timer,prev='',busy=false;
function notify(s){$('toast').hidden=false;$('toast').textContent=s;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,4500)}
function size(v){if(!v)return '0 B';let n=Math.min(4,Math.floor(Math.log(v)/Math.log(1024)));return (v/1024**n).toLocaleString('pt-BR',{maximumFractionDigits:1})+' '+['B','KiB','MiB','GiB','TiB'][n]}
function span(s){
 if(s<60)return 'menos de 1 min';
 const m=Math.round(s/60),h=Math.floor(m/60);
 return h>=24?Math.floor(h/24)+' d '+h%24+' h':h?h+' h'+(m%60?' '+m%60+' min':''):m+' min';
}
const lines=()=>$('links').value.trim().split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
function menu(open){$('menu').hidden=!open;$('sitesBtn').setAttribute('aria-expanded',String(open))}
$('sitesBtn').onclick=()=>menu($('menu').hidden);
document.addEventListener('click',e=>{if(!e.target.closest('.sites'))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false);if(e.key==='Enter'&&e.ctrlKey&&e.target===$('links'))send(false,false)});
function node(p,tag,text,cls=''){const v=document.createElement(tag);v.className=cls;v.textContent=text;p.appendChild(v);return v}
async function send(test,now){
 if(busy)return;
 const urls=lines();
 if(!urls.length||test&&urls.length!==1)return notify(test?'Use apenas um link para comparar.':'Cole um link para começar.');
 if(test&&!confirm('A operação usa várias conexões. Se o site pediu para reduzir os acessos, aguarde. Continuar?'))return;
 busy=true;
 try{let error=await api.enqueue(urls,$('folder').value,test,now);if(error)return notify(error);
 if(!test)$('links').value='';notify(test?'Teste adicionado.':'Links adicionados à fila.');await refresh()}finally{busy=false}
}
async function act(a,id=''){await api.act(a,id);await refresh()}
function list(rows){
 // A lista segue a ordem de download: 01 é o primeiro. Itens ocultos não entram na numeração.
 const shown=rows.map((r,i)=>[r,i]).filter(([r])=>!data.hide||r.state!=='done');
 let id=JSON.stringify(shown.map(([r,i])=>[i,shown.length]).concat(rows.map(r=>[r.id,r.name,r.state,r.note,r.n,r.blocked,r.check,r.ready])));
 if(id===prev)return;prev=id;$('rows').replaceChildren();
 const free=([x])=>x.state!=='active';     // Quem está baixando não troca de lugar.
 shown.map(([r],k)=>[r,k,shown.slice(0,k).some(free),shown.slice(k+1).some(free)]).forEach(([r,i,sooner,later])=>{
 let row=node($('rows'),'div','','task '+r.state);node(row,'span',String(i+1).padStart(2,'0'),'taskcode');
 let name=node(row,'div','','name');node(name,'b',(r.test?'Teste • ':'')+r.name).title=r.name;
 let desc=[r.host,r.test?'1 × 8':r.state==='done'&&r.peak?'Pico '+r.peak+'×':'Auto até '+r.n+'×',r.note||r.folder].join('   ·   ');node(name,'small',desc).title=desc;
 if(r.state==='active'){node(node(name,'div','','mini'),'div','');row.dataset.id=r.id;node(row,'div','','live')}
 node(row,'span',({wait:r.check==='user'?'Precisa de você':r.check?'Validando':r.ready?'Pronto':'Aguardando',active:'Em curso',done:'Concluído',paused:'Pausado',error:'Falhou'})[r.blocked?'site':r.state]||(r.busy?'Servidor ocupado':'Espera do site'),'state');
 let right=node(row,'div','','right');
 function b(action,label,glyph){let x=node(right,'button',glyph?'':label,glyph?'flat':'');if(glyph)x.innerHTML=icon(glyph);x.title=label;x.setAttribute('aria-label',label);x.onclick=()=>{
   if(action==='remove'&&r.state!=='done'&&r.count&&!confirm('Remover da fila?\n\n'+r.name+'\n\n'+size(r.count)+' de '+size(r.total)+' já baixados. O arquivo parcial continua na pasta, e você pode retomar adicionando o link de novo.'))return;
   act(action,r.id)}}
 if(r.state==='active'){b('skip','Pausar item','pause');
  // Reserva o lugar do botão de remover: um clique duplo em pausar não pode cair nele.
  const gap=node(right,'button','','flat');gap.innerHTML=icon('remove');gap.style.visibility='hidden';gap.disabled=true}
 else{
 if(r.state==='paused'||r.state==='error')b('retry',r.state==='error'?'Tentar de novo':'Retomar');
 if(r.state==='wait'){if(sooner)b('up','Subir','up');if(later)b('down','Descer','down')}
 if(r.state==='done'&&!r.test)b('folder','Abrir pasta','folder');
 b('remove','Remover da lista sem apagar arquivos','remove')
 }
 })
}
// Atualização: baixa sozinha. Só reinicia sozinha se ninguém mexeu no app e nada está baixando.
let touched=false,renewing=false,told='';
for(const kind of ['pointerdown','keydown'])document.addEventListener(kind,()=>touched=true,true);
async function renew(){
 if(renewing)return;renewing=true;
 const error=await api.renew();
 if(error){renewing=false;notify(error)}
}
function news(busy){
 const u=data.update,bar=$('update');
 $('version').textContent='V'+data.version;
 if(data.fresh&&!told){told=' ';notify('PlayDownUnlocker atualizado para a versão '+data.version+'.')}
 bar.hidden=!u;if(!u)return;
 const key=u.phase+u.pct+busy;
 if(key!==told){
  told=key;bar.replaceChildren();
  node(bar,'span',u.phase==='baixando'?'Baixando a versão '+u.version+'… '+u.pct+'%':u.phase==='falhou'?'A versão '+u.version+' está disponível, mas não deu para instalar sozinho.':busy?'Versão '+u.version+' instalada. Ela entra quando você fechar e abrir o app.':'Versão '+u.version+' instalada. Reinicie para usar.');
  if(u.phase==='falhou')node(bar,'button','Baixar pelo site').onclick=()=>api.news();
  if(u.phase==='pronta'&&!busy)node(bar,'button','Reiniciar agora','accent').onclick=renew;
 }
 if(u.phase==='pronta'&&!busy&&!touched)renew();
}
// Os números mudam a toda hora: atualiza só eles, sem refazer a linha.
function live(active){
 for(const r of active){
  const row=document.querySelector('.task[data-id="'+r.id+'"]');if(!row)continue;
  row.querySelector('.mini div').style.width=(r.total?Math.min(100,100*r.count/r.total):0)+'%';
  const box=row.querySelector('.live');box.textContent=((r.rate||0)/1e6).toLocaleString('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1})+' MB/s';
  node(box,'small',r.eta?(/^(menos|1 )/.test(span(r.eta))?'Falta ':'Faltam ')+span(r.eta):r.total?Math.floor(100*r.count/r.total)+'%':'Iniciando');
 }
}
// O painel mostra o arquivo, ou a soma quando há mais de um.
function total(active){
 if(active.length<2)return active[0];
 const sum=k=>active.reduce((n,r)=>n+(r[k]||0),0),known=active.every(r=>r.total>0),timed=active.filter(r=>r.total>0);
 return {name:active.length+' downloads em andamento',note:'Cada um tem o próprio progresso na fila abaixo.',n:sum('n'),rate:sum('rate'),active:sum('active'),count:sum('count'),
  total:known?sum('total'):0,partial:!known,eta:known&&timed.every(r=>r.eta)?Math.max(...timed.map(r=>r.eta)):0};
}
async function refresh(){
 data=await api.state();
 if(data.found?.length){
  const error=await api.capture(data.found,$('folder').value);
  // Se não deu para iniciar, o link fica no campo para tentar de novo.
  if(error){const have=lines();$('links').value=[...have,...data.found.filter(x=>!have.includes(x))].join('\n');notify(error)}
  else notify(data.found.length>1?data.found.length+' links capturados.':'Link capturado do site.');
 }
 const rows=data.rows,active=rows.filter(r=>r.state==='active'),a=total(active),pending=rows.filter(r=>r.state==='wait').length,done=rows.filter(r=>r.state==='done').length;
 const visible=data.hide?rows.length-done:rows.length;
 $('empty').style.display=visible?'none':'flex';
 $('emptyTitle').textContent=rows.length?'Tudo concluído':'Sua fila está vazia';$('emptyText').textContent=rows.length?'Os itens concluídos estão ocultos.':'Adicione links para começar.';
 $('hide').textContent=data.hide?'Mostrar concluídos'+(done?' ('+done+')':''):'Ocultar concluídos';$('hide').setAttribute('aria-pressed',String(!!data.hide));
 $('num').textContent=visible;
 $('clear').disabled=!done;$('run').disabled=!a&&!pending;
 const check=!data.paused&&rows.find(r=>r.check);
 const held=!a&&!check&&!data.paused&&rows.filter(r=>r.blocked).sort((x,y)=>x.until-y.until)[0],stop=!!(a||held||check)&&!data.paused;
 $('run').innerHTML=stop?icon('pause')+'Pausar fila':icon('play')+(data.paused&&rows.some(r=>r.count)?'Retomar fila':'Iniciar fila');
 $('run').onclick=()=>act(stop?'pause':'start');
 $('summary').textContent=pending+' aguardando   ·   '+done+' concluídos   ·   '+rows.filter(r=>r.state==='error'||r.state==='paused').length+' pendentes';
 $('badge').textContent=a?'EM CURSO':check?(check.check==='user'?'PRECISA DE VOCÊ':'VALIDANDO'):held||data.paused&&pending?'EM ESPERA':'PRONTO';
 $('auto').textContent=a&&!a.test?'Auto · '+a.n+'×':'Automático';
 $('speed').textContent=((a?.rate||0)/1e6).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});
 let pct=a?.total?Math.min(100,100*a.count/a.total):0;
 $('pct').textContent=a?.partial?'—':Math.floor(pct)+'%';$('progress').style.width=pct+'%';
 $('current').textContent=a?.name||'Nenhum download ativo';$('current').title=a?.name||'';
 $('amount').textContent=a?.partial?size(a.count)+' baixados':size(a?.count)+' de '+size(a?.total);$('active').textContent=(a?.active||0)+(a?.active===1?' conexão':' conexões');
 const moving=!!a&&!a.test&&a.total>0&&a.active>0;$('eta').hidden=!moving;
 if(moving){
  const end=new Date(Date.now()+(a.eta||0)*1000),today=end.toDateString()===new Date().toDateString();
  $('left').textContent=a.eta?(/^(menos|1 )/.test(span(a.eta))?'Falta ':'Faltam ')+span(a.eta):'Calculando o tempo…';
  $('when').textContent=a.eta?'Termina '+(today?'':end.toLocaleDateString('pt-BR',{day:'2-digit',month:'2-digit'})+' ')+'às '+end.toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'}):'';
 }
 $('detail').textContent=data.error||(check?.check==='user'?check.name+': '+check.note:a?.note||check?.note)||(held?(held.busy?'O servidor do arquivo está sobrecarregado. O app tenta de novo sozinho às ':'O site pediu uma pausa. A fila continua sozinha às ')+held.blocked+'.':pending?'Clique em Iniciar fila para continuar.':rows.length?'Confira o resultado de cada item abaixo.':'Adicione links para começar.');
 for(const b of document.querySelectorAll('#parallel button'))b.setAttribute('aria-pressed',String(b.textContent===String(data.parallel)));
 list(rows);live(active);news(!!(a||check))
}
window.addEventListener('pywebviewready',async()=>{
 api=window.pywebview.api;await refresh();$('folder').value=data.folder;
 for(let site of data.sites){let x=node($('menu'),'button',site);x.insertAdjacentHTML('beforeend',icon('external'));x.onclick=()=>{menu(false);api.visit(site)}}
 for(const b of document.querySelectorAll('#parallel button'))b.onclick=()=>act('parallel',b.textContent);
 $('paste').onclick=async()=>{let s=await api.paste();if(s)$('links').value=s;else notify('Copie um link antes de colar.')};
 $('choose').onclick=async()=>{let p=await api.pick();if(p)$('folder').value=p};
 $('show').onclick=()=>api.reveal();
 $('browse').onclick=()=>{let u=lines()[0];if(u&&u.startsWith('https://'))api.browse(u);else notify('Cole uma página HTTPS compatível.')};
 $('add').onclick=()=>send(false,false);$('go').onclick=()=>send(false,true);$('compare').onclick=()=>send(true,true);$('clear').onclick=()=>act('clean');$('hide').onclick=()=>act('hide');
 async function tick(){try{await refresh()}finally{setTimeout(tick,550)}}setTimeout(tick,550)
});
