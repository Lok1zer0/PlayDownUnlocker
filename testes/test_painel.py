"""Tela com varios downloads: painel soma, cada item mostra o seu, e o seletor muda a quantidade."""
import json,sys,tempfile,time
from pathlib import Path
import webview,play
problems=[];MB=1048576
def check(ok,what):
 print('ok   ' if ok else 'FALHA',what,flush=True)
 if not ok:problems.append(what)
def job(i,state,**k):
 d=dict(id=str(i),host=f'site{i}.com',folder='D:\\Downloads',n=16,test=False,name=f'Arquivo {i}.zip',state=state,note='',count=0,total=0);d.update(k);return d
def ativo(i,count,total,rate,eta,conn=16):return job(i,'active',note='Auto • 16× • Baixando por partes',count=count*MB,total=total*MB,rate=rate*1e6,active=conn,eta=eta)
rows=[];parallel=2;sent=[]
def snapshot():return dict(rows=rows,parallel=parallel,paused=False,hide=False,folder='D:\\Downloads',sites=[],error='')
def run():
 global rows,parallel
 js=lambda code:play.window.evaluate_js(code)
 text=lambda q:js(f"document.querySelector({json.dumps(q)})?.textContent??''").replace('\xa0',' ')
 def show(*r):
  global rows
  rows=list(r);time.sleep(1.3)
 try:
  time.sleep(1.5)
  show(ativo(1,250,1000,20,300),ativo(2,750,1000,10,600,4),job(3,'wait'),job(4,'done'))
  check(text('#speed')=='30,00','painel soma as velocidades')
  check(text('#pct')=='50%' and '2' in text('#current'),'painel soma o progresso e diz quantos sao')
  check(text('#active')=='20 conexões','painel soma as conexoes')
  check('10 min' in text('#left'),'previsao do painel e a do ultimo a terminar')
  live=json.loads(js("JSON.stringify([...document.querySelectorAll('.task.active')].map(t=>[t.querySelector('.mini div')?.style.width,t.querySelector('.live')?.textContent]))"))
  check([x[0] for x in live]==['25%','75%'],'cada item tem a sua barra')
  check(len(live)==2 and all(live[i][1] and a in live[i][1] and b in live[i][1] for i,a,b in((0,'20,0','5 min'),(1,'10,0','10 min'))),'cada item tem velocidade e previsao')
  check(js("document.querySelectorAll('.task .mini').length")==2,'so quem baixa tem barra')
  js("window.marca=document.querySelector('.task.active')");rows[0].update(count=500*MB,rate=25e6);time.sleep(1.3)
  check(js("window.marca?.isConnected&&window.marca.querySelector('.mini div')?.style.width=='50%'"),'a barra anda sem refazer a linha')
  js("document.querySelectorAll('.task.active')[1].querySelector('.right button').click()");time.sleep(.4)
  check(sent[-1:]==[('skip','2')],'pausar um item nao mexe nos outros')
  check(js("document.querySelector('#parallel [aria-pressed=true]')?.textContent")=='2','seletor mostra a quantidade')
  js("[...document.querySelectorAll('#parallel button')].find(b=>b.textContent=='3')?.click()");time.sleep(1.3)
  check(sent[-1:]==[('parallel','3')] and js("document.querySelector('#parallel [aria-pressed=true]')?.textContent")=='3','seletor muda a quantidade')
  check(js("document.body.scrollWidth<=innerWidth&&[...document.querySelectorAll('.queuehead,.task')].every(e=>e.scrollWidth<=e.clientWidth+1)"),'cabe na largura da janela')
  if '--foto' in sys.argv:
   import blink,win32gui
   blink.picture(win32gui.FindWindow(None,'PDU painel')).save(sys.argv[sys.argv.index('--foto')+1])
  # As setas passam por cima de quem esta baixando.
  show(job(1,'wait'),ativo(2,1,10,1,9),job(3,'wait'))
  check(js("[...document.querySelectorAll('.task')].map(t=>[...t.querySelectorAll('button')].map(b=>b.title).filter(x=>/Subir|Descer/.test(x)).join()).join('|')")=='Descer||Subir','setas ignoram quem esta baixando')
  show(ativo(1,250,1000,20,300));check(text('#current')=='Arquivo 1.zip' and text('#pct')=='25%' and '5 min' in text('#left'),'com um so, o painel mostra o arquivo')
  show(ativo(1,250,1000,20,None),ativo(2,1,10,1,9));check('Calculando' in text('#left'),'sem previsao de um, nao ha previsao do total')
  show(ativo(1,250,1000,20,300),ativo(2,0,0,0,None,0));check(text('#pct')=='—' and '5 min' in text('.task.active .live'),'sem o tamanho de um, nao inventa a porcentagem')
  show();check(text('#speed')=='0,00' and text('#current')=='Nenhum download ativo','vazio volta ao normal')
 finally:play.window.destroy()
def action(a,k):
 global parallel
 sent.append((a,k))
 if a=='parallel':parallel=int(k)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
 play.mgr=play.Manager(Path(d));play.mgr.snapshot=snapshot;play.mgr.action=action
 size=(850,700) if '--pequena' in sys.argv else (1100,800)
 play.window=webview.create_window('PDU painel',Path('ui/index.html').resolve().as_uri(),width=size[0],height=size[1],js_api=play.Api(),background_color='#080912')
 webview.start(run,gui='edgechromium')
if problems:raise SystemExit('Falharam: '+', '.join(problems))
print('Painel PASS')
