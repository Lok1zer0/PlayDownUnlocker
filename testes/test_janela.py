"""Janela do site com paginas simuladas: captura automatica, anuncios e confirmacao.

Compila Verify.cs com LOCALTEST em uma pasta temporaria. Nao usa o perfil real do navegador.
--anuncios tambem testa o uBlock Origin Lite. Esse modo acessa a internet.
"""
import re,os,subprocess,sys,tempfile,threading,time,shutil
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
PORT=18731
CDN=f'http://127.0.0.3:{PORT}';AD=f'http://127.0.0.2:{PORT}'
FILE=CDN+'/files/Meu.Jogo.v1.pkg'
def later(js,ms=600):return f'<script>setTimeout(()=>{{{js}}},{ms})</script>'
def link(url,text='Baixar'):return later(f"document.body.insertAdjacentHTML('beforeend','<a href=\"{url}\">{text}</a>')")
def button(name,action,extra='',attrs=''):
 return f"<button id='download-button' {attrs} onclick=\"fetch('/apertou/{name}');{action}\">Free download</button>{extra}"
def cta(name,action):return f"<button id='x{abs(hash(name))}' type=button onclick=\"fetch('/apertou/{name}');{action}\"><svg width=9 height=9></svg> Download</button>"
CAPTCHA="<div class='cf-turnstile'><input type='hidden' id='r' name='cf-turnstile-response'></div>"
PAGES={
 # O link aparece depois da verificacao: capturado sem clique.
 'auto':link(FILE),
 # O botao do site leva a um servidor sem nome de arquivo no endereco.
 'clique':f"<button>Baixar</button><script>testar=()=>location='{CDN}/t/abc123'</script>",
 # Popup de anuncio no primeiro clique.
 'popup':f"<script>testar=()=>window.open('{AD}/anuncio')</script>"+link(FILE,'x').replace('600','2500'),
 # A pagina e levada para um anuncio e precisa voltar.
 'desvio':f"<script>if(!sessionStorage.a){{sessionStorage.a=1;setTimeout(()=>location='{AD}/propaganda',500)}}else setTimeout(()=>document.body.insertAdjacentHTML('beforeend','<a href=\"{FILE}\">x</a>'),500)</script>",
 # Programa no lugar do arquivo: nunca automatico.
 'falso':f"<script>testar=()=>location='{CDN}/files/Instalador.exe'</script>",
 # Arquivo com outro nome em outro servidor: pergunta.
 'outro':f"<script>testar=()=>location='{CDN}/files/Bonus.zip'</script>",
 # Dois arquivos possiveis: a escolha e do usuario.
 'dois':link(FILE)+link(CDN+'/files/Meu.Jogo.v1.part2.rar'),
 # Link suspeito, sem relacao com a pagina: nao captura.
 'isca':link(AD+'/files/Premio.zip'),
 # Ja falhou antes: mostra o motivo e deixa a tentativa com o usuario.
 'recusa':link(FILE),
 'erro':link(CDN+'/quebrado/Meu.Jogo.v1.pkg'),
 # Botao do Filekeeper: apertado sozinho assim que fica disponivel.
 'botao':button('botao',f"location='{CDN}/t/abc123'",later("document.getElementById('download-button').disabled=false",900),'disabled'),
 'botaojanela':button('botaojanela',f"window.open('{FILE}')"),
 # Captcha pendente: espera o usuario. Resolvido: segue.
 'botaocaptcha':button('botaocaptcha','',CAPTCHA),
 'botaoresolvido':button('botaoresolvido',f"location='{CDN}/t/abc123'",CAPTCHA+later("document.getElementById('r').value='ok'",3000)),
 # O captcha so aparece depois do clique: um segundo clique, apenas quando resolvido.
 'botaodepois':button('botaodepois',f"if(window.v)location='{CDN}/t/abc123';else{{v=1;document.body.insertAdjacentHTML('beforeend',document.getElementById('c').innerHTML);setTimeout(()=>document.getElementById('r').value='ok',3000)}}",'<template id=c>'+CAPTCHA+'</template>'),
 # Rootz: identificador aleatorio, reconhecido pelo texto exato.
 'rootz':"<button type=button>Copy link</button>"+cta('rootz',f"location='{CDN}/t/abc123'"),
 # O primeiro clique so abre anuncio: um segundo clique, e nunca um terceiro.
 'rootzanuncio':cta('rootzanuncio',f"if(window.v)location='{CDN}/t/abc123';else{{v=1;window.open('{AD}/anuncio')}}"),
 'rootzinsiste':cta('rootzinsiste',f"window.open('{AD}/anuncio')"),
 'rootzuma':cta('rootzuma',''),
 # Dois botoes iguais: a escolha e do usuario.
 'rootzdois':cta('rootzdois','')+cta('rootzdois',''),
 # Datanodes: camada invisivel de anuncio sobre o botao, e o segundo botao com contagem.
 'datanodes':f"<button id=c onclick=\"fetch('/apertou/continuar');depois()\">Continuar</button><button onclick=\"fetch('/apertou/pago')\">Download Premium</button><div style='position:fixed;inset:0;z-index:2147483647' onclick=\"window.open('{AD}/camada')\"></div><script>function depois(){{c.remove();let n=4;const b=document.createElement('button');document.body.append(b);b.onclick=()=>{{fetch('/apertou/gratis');if(n>0)fetch('/apertou/cedo');else location='{CDN}/t/abc123'}};const t=setInterval(()=>{{n--;b.innerText=n>0?'Download grátis ('+n+')':'Download grátis';if(n<=0)clearInterval(t)}},1000);b.innerText='Download grátis (4)'}}</script>",
 # Sequencia real: Continuar, captcha, Download gratis e 6 segundos ate comecar.
 'datanodescaptcha':f"<div id=x><button onclick=\"fetch('/apertou/k1');x.innerHTML=document.getElementById('t').innerHTML;setTimeout(()=>document.getElementById('r').value='ok',4000)\">Continuar</button></div><template id=t>{CAPTCHA}<button onclick=\"fetch('/apertou/k2'+(document.getElementById('r').value?'':'cedo'));setTimeout(()=>location='{CDN}/t/abc123',6000)\">Download grátis</button></template>",
 # AkiraBox: o endereco do botao vai direto ao arquivo. O clique e a reserva, e comeca segundos depois.
 **{n:f"<a id=download aria-disabled=true class=download-button href='{u}' onclick=\"event.preventDefault();fetch('/apertou/{n}');setTimeout(()=>location='{CDN}/t/abc123',6000)\"><span>Download</span></a>"+later("document.getElementById('download').setAttribute('aria-disabled','false')",900) for n,u in (('akira',FILE),('akiradesafio',FILE),('akirapreso',FILE),('akiraerro',CDN+'/quebrado/akira/Meu.Jogo.v1.pkg'),('akirapagina',CDN+'/outra/Meu.Jogo.v1.pkg'),('akirasem',CDN+'/x/1'))},
 # VikingFile: o link gerado leva ao armazenamento, que pode estar sobrecarregado.
 **{n:later(f"document.body.insertAdjacentHTML('beforeend','<a id=download-link href=\"{CDN}/{u}\">Download</a>')") for n,u in (('f/viking','files/Meu.Jogo.v1.pkg'),('f/vikingcheio','quebrado/cheio'))},
 # FileDitch: link sem endereco ate o clique, texto no idioma do visitante e download por um quadro invisivel.
 'ditch':f"<a href='{AD}/aviso/Meu.Jogo.v1.pkg' class='btn btn-alt'>Bildir</a><a class='btn btn-main' id=daa3 download tabindex=0 onclick=\"event.preventDefault();fetch('/apertou/ditch');window.open('','_blank');setTimeout(()=>{{const f=document.createElement('iframe');f.style.display='none';f.setAttribute('sandbox','allow-downloads');f.src='{CDN}/t/abc123';document.body.append(f)}},900)\">&#11015; İndir</a>",
 # Link de denuncia com o nome do arquivo no endereco: nunca e o download.
 'denuncia':f"<a href='{AD}/abuse/Meu.Jogo.v1.pkg'>Sinalizar</a>",'denunciatexto':f"<a href='{AD}/x/Meu.Jogo.v1.pkg'>&#128680; Denunciar</a>",
 # O link so aparece depois do clique, com o botao ainda na pagina.
 'botaolink':button('botaolink',f"document.body.insertAdjacentHTML('beforeend','<a href={FILE}>x</a>')"),
 # A pagina veio de um formulario: voltar de um anuncio da erro, e o app reabre o endereco original.
 'formulario':"<form method=post action='/formulario'></form><script>document.forms[0].submit()</script>",
 'formulario_post':f"<script>if(!sessionStorage.a){{sessionStorage.a=1;setTimeout(()=>location='{AD}/propaganda',500)}}else setTimeout(()=>document.body.insertAdjacentHTML('beforeend','<a href=\"{FILE}\">x</a>'),500)</script>",
 # 1fichier: contagem com o botao desativado, formulario e segunda pagina. Texto em qualquer idioma.
 'fichier':"<form method=post action='/fichier'><button id=dlw class='btn-general btn-orange' disabled></button></form><button class=btn-general>Premium</button><script>let n=26;(function t(){if(n>0){dlw.innerHTML='Laden in &#x23F3; '+n--;setTimeout(t,1000)}else{dlw.innerHTML='Herunterladen';dlw.disabled=false;dlw.onclick=()=>fetch('/apertou/f1',{keepalive:true})}})()</script>",
 'fichier_post':f"<a class='btn-general' href='/tarif'>Premium</a><a class='ok btn-general btn-orange' href='{CDN}/files/ficha/Meu.Jogo.v1.pkg' onclick=\"fetch('/apertou/f2',{{keepalive:true}})\">Jetzt laden</a>",
 # Uma hora entre downloads: a janela informa o prazo e nao chama o usuario.
 'fichierpausa':"<button id=dlw class=btn-general disabled></button><script>let n=3354;(function t(){dlw.innerHTML='Laden in &#x23F3; '+n--;setTimeout(t,1000)})()</script>",
 # O site pede outra espera depois do clique: cumpre e clica de novo, ate 3 vezes.
 **{n:f"<form method=post action='/{n}'><button id=dlw class=btn-general disabled></button></form><script>let n=3;(function t(){{if(n>0){{dlw.innerHTML='Laden in &#x23F3; '+n--;setTimeout(t,1000)}}else{{dlw.innerHTML='Herunterladen';dlw.disabled=false;dlw.onclick=()=>fetch('/apertou/{n}',{{keepalive:true}})}}}})()</script>" for n in ('fichiervolta','fichiersempre')},
 # Os passos em paginas separadas, com links no lugar de botoes.
 'datanodesa':"<a role=button href='/datanodesb' onclick=\"fetch('/apertou/a')\">Continuar</a>",
 'datanodesb':f"<a role=button href='{CDN}/t/abc123' onclick=\"fetch('/apertou/b')\"><span>Download grátis</span></a>",
 # Mocha: os dois primeiros cliques abrem anuncio, o terceiro abre o captcha e o site responde com o link para gerenciadores.
 'share/vencido':"<p>Abgelaufen</p><script>setTimeout(()=>fetch('/api/shares/vencido'),500)</script>",
 **{f'share/{n}':f"<main><p><svg class='lucide lucide-download' width=9 height=9></svg>9</p><button onclick=\"fetch('/apertou/{n}principal')\"><svg class='lucide lucide-download' width=9 height=9></svg> Herunterladen</button><button id=lk title='Direktlink'><svg class='lucide lucide-box' width=9 height=9></svg></button></main><div id=m></div><script>let k=0;lk.onclick=()=>{{fetch('/apertou/{n}');if(k++<2)return window.open('{AD}/salto');m.innerHTML=`{CAPTCHA}`;{fim}}}</script>" for n,fim in (('mochapreso',''),('mocha',"setTimeout(()=>{r.value='ok';setTimeout(()=>{m.innerHTML='';lk.disabled=true;fetch('/api/shares/mocha/download?format=json&ticket=abc').then(x=>x.json()).then(x=>{lk.disabled=false;m.textContent=x.url})},700)},3000)"))},
 # Nada aconteceu depois do clique: nao insiste.
 'botaouma':button('botaouma',''),
 # Mesmo botao em outro site, ou de assinatura: nao aperta.
 'botaooutro':button('botaooutro',''),
 'botaoinvisivel':button('botaoinvisivel',f"location='{CDN}/t/abc123'","<div class='grecaptcha-badge'><textarea name=g-recaptcha-response></textarea></div>"),
 # O botao conhecido nao existe mais: avisa.
 'sumiu':'<p>Pagina nova</p>',
 'botaopago':button('botaopago','').replace('Free download','Premium download'),
}
hits=[]
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  self.rfile.read(int(self.headers.get('Content-Length',0)));self.path+='_post';self.do_GET()
 def do_GET(self):
  host=self.headers['Host'].split(':')[0];path=self.path.split('?')[0].strip('/');hits.append((host,path))
  # Como no 1fichier: o link so vale seguido a partir da pagina.
  if path.startswith('files/ficha/') and not self.headers.get('Referer'):return self.send_error(410)
  if path.startswith('files/') or path.startswith('t/'):
   name=path.split('/')[-1] if path.startswith('files/') else 'Meu.Jogo.v1.pkg'
   self.send_response(200);self.send_header('Content-Type','application/octet-stream')
   self.send_header('Content-Disposition',f'attachment; filename="{name}"');self.send_header('Content-Length',str(2<<20));self.end_headers()
   try:self.wfile.write(bytes(2<<20))
   except OSError:pass
   return
  if path.startswith('quebrado/'):return self.send_error(503)
  if path=='api/shares/vencido':
   self.send_response(410);self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'{}');return
  if path.startswith('api/shares/'):
   body=('{"url":"'+CDN+'/files/mocha/Meu.Jogo.v1.pkg"}').encode()
   self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
  if path=='anuncios':
   body='<title>x</title>'+''.join(f"<script src='{u}' onload=\"fetch('/sim/{n}')\" onerror=\"fetch('/nao/{n}')\"></script>" for n,u in (
    ('taboola','https://cdn.taboola.com/libtrc/unip/1/tfa.js'),('criteo','https://static.criteo.net/js/ld/ld.js'),
    ('turnstile','https://challenges.cloudflare.com/turnstile/v0/api.js'),
    ('hcaptcha','https://js.hcaptcha.com/1/api.js'),
    ('recaptcha','https://www.google.com/recaptcha/api.js')))
  elif path=='fichiersempre_post' or path=='fichiervolta_post' and hits.count((host,path))==1:body='<!doctype html><title>Meu.Jogo.v1.pkg</title>'+PAGES[path[:-5]]
  elif path=='fichiervolta_post':body='<!doctype html><title>Meu.Jogo.v1.pkg</title>'+PAGES['fichier_post']
  elif path in PAGES:body='<!doctype html><title>Meu.Jogo.v1.pkg - Site</title><h1>Arquivo</h1>'+PAGES[path]
  else:body='<!doctype html><title>Oferta</title>Propaganda'
  # Verificacao na abertura do site, respondida com 403: resolve sozinha ou fica pendente.
  wall=path=='akirapreso' or path=='akiradesafio' and hits.count((host,path))==1
  if wall:body='<!doctype html><title>Just a moment...</title>'+('' if path=='akirapreso' else '<script>setTimeout(()=>location.reload(),3500)</script>')
  self.send_response(403 if wall else 200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body.encode())
class Server(ThreadingHTTPServer):
 # Duas suites na mesma porta dividiriam os pedidos em silencio. Assim, a segunda para com erro.
 allow_reuse_address=False
 def handle_error(self,*a):pass
def build(folder,adblock=False):
 csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
 folder.mkdir()
 for dll in (ROOT/'verify').glob('*.dll'):shutil.copy(dll,folder)
 if adblock:shutil.copy(ROOT/'verify'/'ubol.zip',folder)
 exe=folder/'Janela.exe'
 r=subprocess.run([str(csc),'/nologo','/platform:x64','/define:LOCALTEST','/r:System.Web.Extensions.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:'+str(ROOT/'verify/Microsoft.Web.WebView2.Core.dll'),'/r:'+str(ROOT/'verify/Microsoft.Web.WebView2.WinForms.dll'),'/out:'+str(exe),str(ROOT/'Verify.cs'),str(ROOT/'Shell.cs')],capture_output=True,text=True,errors='replace')
 assert not r.returncode,r.stdout
 return exe
def window(exe,route,data,seconds,answer=None,host='rootz.so',wait=''):
 """Devolve as linhas da janela ate FILE, ASK ou o prazo."""
 p=subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW,env={**os.environ,'PDU_TESTE':str(data)})
 lines=[]
 def read():
  for l in p.stdout:lines.append(l.decode('utf8','replace').strip().partition(' ')[2].partition(' ')[2])
 t=threading.Thread(target=read,daemon=True);t.start()
 p.stdin.write((f'HAND 1 https://{host}/{route} {answer}\n' if answer else f'DOWN 1 https://{host}/{route}\n').encode());p.stdin.flush()
 end=time.time()+seconds
 while time.time()<end and p.poll() is None:
  if any(l.startswith(('FILE ','ASK ')) for l in lines) or wait and wait in lines:break
  time.sleep(.05)
 p.kill();p.wait();t.join(2)
 return lines
def accepted(lines):
 """O que o aplicativo entende da saida real da janela."""
 import queue,types
 sys.path.insert(0,str(ROOT));import session
 task=types.SimpleNamespace(stop=threading.Event(),replies=queue.Queue(),codes=[],mode='',name='')
 for l in lines:
  if not l.startswith('SHIELD'):task.replies.put(l.replace('http://','https://'))
 task.replies.put('')
 try:session.verify(task);return task.url
 except Exception as e:return type(e).__name__+' '+str(e)
def files(lines):return [l for l in lines if l.startswith('FILE ')]
def main():
 servers=[Server((f'127.0.0.{i}',PORT),H) for i in (1,2,3)]
 for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
 fails=[]
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  d=Path(d);exe=build(d/'sem')
  def case(item):
   name,seconds,answer,test=item
   lines=window(exe,name,d/('perfil-'+name.split('?')[0]),seconds,answer,wait='CALL' if name in('share/mochapreso','fichiersempre?abcde12345','f/vikingcheio','botaocaptcha','botaooutro','sumiu','akirapreso') else '',host='mocha.my' if name.startswith('share/') else '1fichier.com' if name.startswith('fichier') else 'fileditchfiles.st' if name=='ditch' else 'vikingfile.com' if name.startswith('f/viking') else 'akirabox.to' if name.startswith('akira') else 'mocha.my' if name=='botaooutro' else 'datanodes.to' if name.startswith('datanodes') else 'filekeeper.net' if name.startswith('botao') else 'rootz.so');return name,bool(test(lines)),lines
  got=lambda url:lambda l:accepted(l).endswith(url.replace('http://','https://')) and len(files(l))==1 and files(l)[0].endswith(url) and not any(x.startswith(('ASK','WAIT','CALL')) for x in l)
  pressed=lambda n:sum(p=='apertou/'+n for _,p in hits)
  asks=lambda n:lambda l:any(x=='ASK '+n for x in l) and not files(l)
  cases=[('auto',20,None,got(FILE)),('clique',20,None,got('/t/abc123')),('popup',20,None,lambda l:got(FILE)(l) and any(x.startswith('BLOCKED') for x in l) and ('127.0.0.2','anuncio') not in hits),
   ('desvio',25,None,got(FILE)),('falso',20,None,asks('Instalador.exe')),('outro',20,None,asks('Bonus.zip')),
   ('dois',9,None,lambda l:not files(l)),('isca',9,None,lambda l:not files(l) and ('127.0.0.2','files/Premio.zip') not in hits),
   ('recusa',9,'Falha de teste',lambda l:not files(l) and any('Falha de teste' in x for x in l) and 'CALL' in l),
   ('erro',14,None,lambda l:not files(l) and hits.count(('127.0.0.3','quebrado/Meu.Jogo.v1.pkg'))==1 and any(x.startswith('WAIT HTTP 503') for x in l)),
   ('botao',20,None,lambda l:got('/t/abc123')(l) and pressed('botao')==1),('botaojanela',20,None,got(FILE)),
   ('botaocaptcha',20,None,lambda l:not pressed('botaocaptcha') and 'CALL' in l),('botaoresolvido',20,None,got('/t/abc123')),
   ('botaodepois',20,None,lambda l:got('/t/abc123')(l) and pressed('botaodepois')==2),
   ('botaouma',11,None,lambda l:pressed('botaouma')==1),('botaooutro',20,None,lambda l:not pressed('botaooutro') and 'CALL' in l),
   # Captcha invisivel nao pede nada do usuario.
   ('botaoinvisivel',20,None,lambda l:got('/t/abc123')(l) and pressed('botaoinvisivel')==1),
   ('sumiu',30,None,lambda l:'CALL' in l),
   ('datanodes',30,None,lambda l:got('/t/abc123')(l) and [pressed(x) for x in('continuar','gratis','cedo','pago')]==[1,1,0,0] and ('127.0.0.2','camada') not in hits),
   ('datanodescaptcha',35,None,lambda l:got('/t/abc123')(l) and [pressed(x) for x in('k1','k2','k2cedo')]==[1,1,0]),
   ('akira',30,None,lambda l:got(FILE)(l) and not pressed('akira')),
   ('akiradesafio',30,None,lambda l:got(FILE)(l) and not pressed('akiradesafio')),
   ('akiraerro',35,None,lambda l:got('/t/abc123')(l) and pressed('akiraerro')==1 and hits.count(('127.0.0.3','quebrado/akira/Meu.Jogo.v1.pkg'))==1),
   ('akirapagina',45,None,lambda l:got('/t/abc123')(l) and pressed('akirapagina')==1 and hits.count(('127.0.0.3','outra/Meu.Jogo.v1.pkg'))==1),
   ('akirasem',30,None,lambda l:got('/t/abc123')(l) and pressed('akirasem')==1),
   ('akirapreso',20,None,lambda l:'CALL' in l and not any(x.startswith('WAIT') for x in l) and not pressed('akirapreso')),
   ('f/viking',30,None,got(FILE)),('f/vikingcheio',14,None,lambda l:accepted(l).endswith('/quebrado/cheio') and not any(x.startswith(('WAIT','CALL')) for x in l)),
   ('ditch',30,None,lambda l:got('/t/abc123')(l) and pressed('ditch')==1 and ('127.0.0.2','aviso/Meu.Jogo.v1.pkg') not in hits),
   ('fichier?abcde12345',50,None,lambda l:got('/files/ficha/Meu.Jogo.v1.pkg')(l) and pressed('f1')==1 and ('127.0.0.3','files/ficha/Meu.Jogo.v1.pkg') not in hits),
   ('fichiervolta?abcde12345',40,None,lambda l:got('/files/ficha/Meu.Jogo.v1.pkg')(l) and pressed('fichiervolta')==2),
   ('fichierpausa?abcde12345',10,None,lambda l:any(re.fullmatch(r'PAUSE 33[45]\d',x) for x in l) and 'CALL' not in l and accepted(l).startswith('Limit')),
   ('fichiersempre?abcde12345',50,None,lambda l:pressed('fichiersempre')==3 and 'CALL' in l),
   ('denuncia',9,None,lambda l:not files(l) and ('127.0.0.2','abuse/Meu.Jogo.v1.pkg') not in hits),
   ('denunciatexto',9,None,lambda l:not files(l) and ('127.0.0.2','x/Meu.Jogo.v1.pkg') not in hits),
   ('share/mocha',40,None,lambda l:got('/files/mocha/Meu.Jogo.v1.pkg')(l) and pressed('mocha')==3 and not pressed('mochaprincipal') and not {('127.0.0.2','salto'),('127.0.0.3','files/mocha/Meu.Jogo.v1.pkg')}&set(hits)),
   ('share/vencido',12,None,lambda l:'GONE' in l and 'CALL' not in l and 'venceu' in accepted(l)),
   ('share/mochapreso',35,None,lambda l:'CALL' in l and not files(l) and pressed('mochapreso')==3),
   ('botaolink',20,None,lambda l:got(FILE)(l) and pressed('botaolink')==1),
   ('formulario',30,None,got(FILE)),
   ('datanodesa',30,None,lambda l:got('/t/abc123')(l) and pressed('a')==pressed('b')==1),
   ('rootz',20,None,lambda l:got('/t/abc123')(l) and pressed('rootz')==1),
   ('rootzanuncio',20,None,lambda l:got('/t/abc123')(l) and pressed('rootzanuncio')==2 and ('127.0.0.2','anuncio') not in hits),
   ('rootzinsiste',16,None,lambda l:pressed('rootzinsiste')==2),('rootzuma',12,None,lambda l:pressed('rootzuma')==1),
   ('rootzdois',9,None,lambda l:not pressed('rootzdois')),
   ('botaopago',9,None,lambda l:not pressed('botaopago'))]
  only=[a for a in sys.argv[1:] if not a.startswith('-')]
  if only:cases=[c for c in cases if c[0].startswith(tuple(only))]
  with ThreadPoolExecutor(6) as pool:
   for name,ok,lines in pool.map(case,cases):
    print('ok   ' if ok else 'FALHA',name,'' if ok else (lines,accepted(lines)),flush=True)
    if not ok:fails.append(name)
  if '--anuncios' in sys.argv:
   def ads(on):
    e=build(d/'com',True) if on else exe
    hits_before=len(hits);print([l for l in window(e,'anuncios',d/f'perfil-ads{on}',14) if 'SHIELD' in l]);return sorted({p for h,p in hits[hits_before:] if p.startswith(('sim/','nao/'))})
   off=ads(False);on=ads(True);
   # Segunda abertura com o mesmo perfil: a extensao ja instalada continua valendo.
   again=[l for l in window(d/'com'/'Janela.exe','auto',d/'perfil-adsTrue',20)];print('captura com bloqueio',files(again))
   if len(files(again))!=1:fails.append('captura com bloqueio')
   print('sem bloqueio',off);print('com bloqueio',on)
   captchas={'sim/turnstile','sim/hcaptcha','sim/recaptcha'}
   if not ({'sim/taboola','sim/criteo'}<=set(off) and {'nao/taboola','nao/criteo'}<=set(on) and captchas<=set(on)):fails.append('anuncios')
 for s in servers:s.shutdown()
 if fails:raise SystemExit('Falharam: '+', '.join(fails))
 print('Janela PASS')
if __name__=='__main__':main()
