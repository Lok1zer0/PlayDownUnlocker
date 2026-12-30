"""Um site que pede pausa nao para os downloads dos outros."""
import tempfile,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import play
from play import Manager
play.MIN_WAIT=.5;play.MAX_WAITS=2;play.BUSY_WAIT=.6
data=bytes(range(256))*4096
hits=[];limits={};busy={};loads={};spans=[]
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  host=self.headers['Host'].split(':')[0];path=self.path[1:];hits.append((time.time(),host,path))
  if limits.get(path,0)>0:
   limits[path]-=1;self.send_response(429);self.send_header('Retry-After','2');self.send_header('Content-Length','0');self.end_headers();return
  if busy.get(path,0)>0:
   busy[path]-=1;body=b'<?xml version="1.0"?><Error><Code>SlowDown</Code></Error>'
   self.send_response(503);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
  if path=='aviso':
   body=b'<html><style>x{}</style><b>Wrong IP</b></html>';self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
  span=self.headers.get('Range')
  if span and span.endswith('-'):span+=str(len(data)-1)
  a,b=map(int,span[6:].split('-')) if span else (0,len(data)-1)
  if path.startswith('cheio'):
   # So um pedido em cada seis passa. O primeiro fluxo longo cai na metade.
   n=loads[path]=loads.get(path,0)+1;spans.append((n,a,b))
   if n%6 and not (path=='cheio2' and n==1):
    body=b'<Error><Code>SlowDown</Code></Error>';self.send_response(503);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
   self.send_response(206);self.send_header('Content-Range',f'bytes {a}-{b}/{len(data)}');self.send_header('ETag','"e"');self.send_header('Content-Length',str(b-a+1));self.end_headers()
   try:self.wfile.write(data[a:a+len(data)//2] if n==6 else data[a:b+1])
   except OSError:pass
   self.close_connection=True;return
  self.send_response(206 if span else 200)
  if span:self.send_header('Content-Range',f'bytes {a}-{b}/{len(data)}')
  self.send_header('ETag','"e"');self.send_header('Content-Length',str(b-a+1));self.end_headers()
  try:self.wfile.write(data[a:b+1])
  except OSError:pass
servers=[ThreadingHTTPServer((f'127.0.0.{i}',0),H) for i in (1,2)]
for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
A,B=[f'http://127.0.0.{i}:{s.server_port}/' for i,s in enumerate(servers,1)]
def until(m,test,seconds=12):
 end=time.time()+seconds
 while time.time()<end:
  with m.lock:
   if test():return True
  time.sleep(.02)
 raise AssertionError('tempo esgotado',m.snapshot()['rows'],m.paused)
def states(m):return [j['state'] for j in m.jobs]
def segue(m,d):
 limits['a1']=1;m.add([A+'a1',A+'a2',B+'b1'],d,False,True)
 until(m,lambda:m.jobs[2]['state']=='done')
 assert states(m)==['wait','wait','done'] and not m.paused,states(m)
 rows=m.snapshot()['rows'];assert all('continua às' in r['note'] and r['blocked'] for r in rows[:2]) and not rows[2].get('blocked'),rows
 until(m,lambda:states(m)==['done']*3)
 refused=next(t for t,h,p in hits if p=='a1')
 assert min(t for t,h,p in hits if h=='127.0.0.1' and t>refused+.01)-refused>=1.9,'nao respeitou o prazo'
 assert all((Path(d)/n).read_bytes()==data for n in('a1','a2','b1'))
def desiste(m,d):
 limits['nunca']=99;m.add([A+'nunca',B+'b2'],d,False,True)
 until(m,lambda:m.jobs[0]['state']=='error',20)
 assert sum(p=='nunca' for _,_,p in hits)==3 and m.jobs[1]['state']=='done' and not m.paused,(states(m),hits[-5:])
 # Tentar de novo ainda respeita o prazo pedido.
 n=len(hits);m.action('retry',m.jobs[0]['id']);time.sleep(.3)
 assert len(hits)==n and m.jobs[0]['state']=='wait'
def adiciona(m,d):
 limits['a3']=1;m.add([A+'a3'],d,False,True)
 until(m,lambda:not m.job and m.jobs[0]['state']=='wait')
 m.add([B+'b3'],d,False,False)
 assert not m.paused;until(m,lambda:states(m)==['done','done'])
def pausa(m,d):
 limits['a4']=1;m.add([A+'a4'],d,False,True)
 until(m,lambda:not m.job and m.jobs[0]['state']=='wait')
 m.action('pause','');n=len(hits);time.sleep(2.6)
 assert len(hits)==n and states(m)==['wait'];m.action('start','');until(m,lambda:states(m)==['done'])
def reabre(m,d):
 limits['a5']=1;m.add([A+'a5'],d,False,True)
 until(m,lambda:not m.job and m.jobs[0]['state']=='wait');m.shutdown();n=len(hits)
 m=Manager(Path(d));assert m.paused and states(m)==['wait']
 m.action('start','');time.sleep(.3);assert len(hits)==n;until(m,lambda:states(m)==['done'])
def ocupado(m,d):
 # Armazenamento sobrecarregado ja no primeiro pedido: insiste em intervalos curtos, sem reduzir conexoes.
 busy['o1']=6;m.add([A+'o1',B+'b6'],d,False,True)
 until(m,lambda:m.jobs[1]['state']=='done' and m.jobs[0]['state']=='wait')
 r=m.snapshot()['rows'][0];assert r['busy'] and 'sobrecarregado' in r['note'],r
 until(m,lambda:states(m)==['done','done'],15)
 times=[t for t,h,p in hits if p=='o1'][:7];gaps=[b-a for a,b in zip(times,times[1:])]
 assert min(gaps)>=.55 and max(gaps)<2 and m.profiles['127.0.0.1']['n']>=16 and 'cap' not in m.profiles['127.0.0.1'],(gaps,m.profiles)
def fluxo_unico(m,d):
 # Como o navegador: um pedido aceito leva o arquivo todo, e a queda continua de onde parou.
 play.BUSY_WAIT=.1
 try:m.add([A+'cheio1'],d,False,True);until(m,lambda:states(m)==['done'],25)
 finally:play.BUSY_WAIT=.6
 good=[(a,b) for n,a,b in spans if n%6==0]
 assert good==[(0,len(data)-1),(len(data)//2,len(data)-1)],(good,len(spans))
 assert (Path(d)/'cheio1').read_bytes()==data and 'stream' not in m.jobs[0]
def troca_logo(m,d):
 # A sondagem passou e as partes nao: vai direto para o fluxo unico, sem nova rodada de partes.
 play.BUSY_WAIT=.1;spans.clear()
 try:m.add([A+'cheio2'],d,False,True);until(m,lambda:m.jobs[0].get('stream'),4)
 finally:play.BUSY_WAIT=.6
 assert len(spans)<=17 and sum(a==0 and b==len(data)-1 for n,a,b in spans)<=1,spans
 m.action('pause','')
def link_mantido(m,d):
 # A janela achou o servidor cheio, mas o link vale: uma validacao so, e o app insiste sozinho.
 play.BUSY_WAIT=.1;spans.clear();loads.clear();old=play.open_session,play.verify;seen=[]
 def check(t):seen.append(1);t.url,t.browser_size,t.browser_hops,t.overloaded=A+'cheio3',0,0,True
 play.open_session,play.verify=lambda t,hand='':None,check
 try:
  m.add(['https://vikingfile.com/f/abc'],d,False,True);until(m,lambda:states(m)==['done'],25)
  assert len(seen)==1 and spans[0][1:]==(0,len(data)-1),(seen,spans[:3])
 finally:play.BUSY_WAIT=.6;play.open_session,play.verify=old
def janela_ocupada(m,d):
 # A mesma recusa vista pela janela, ao validar: espera e valida de novo, sem falhar.
 old=play.open_session,play.verify;seen=[]
 def check(t):
  seen.append(time.time())
  if len(seen)<3:raise play.Limit('HTTP 503 no navegador.')
  t.url,t.browser_size,t.browser_hops=B+'b7',len(data),0
 play.open_session,play.verify=lambda t,hand='':None,check
 try:
  m.add(['https://vikingfile.com/f/abc'],d,False,True);until(m,lambda:states(m)==['done'],15)
  assert len(seen)==3 and min(b-a for a,b in zip(seen,seen[1:]))>=.55,seen
 finally:play.open_session,play.verify=old
def pausa_informada(m,d):
 # O site disse quanto esperar entre downloads: respeita o prazo e volta sozinho.
 old=play.open_session,play.verify;seen=[]
 def check(t):
  seen.append(time.time())
  if len(seen)==1:t.informed=True;t.blocked_until=time.time()+2;raise play.Limit('espera')
  t.url,t.browser_size,t.browser_hops=B+'b8',0,0
 play.open_session,play.verify=lambda t,hand='':None,check
 try:
  m.add(['https://1fichier.com/?abcde12345fghij67890'],d,False,True);until(m,lambda:seen and not m.checking)
  r=m.snapshot()['rows'][0];assert r['state']=='wait' and r['note'].startswith('O site pediu uma pausa') and not m.jobs[0].get('busy'),r
  until(m,lambda:states(m)==['done'],15);assert len(seen)==2 and seen[1]-seen[0]>=1.95,seen
 finally:play.open_session,play.verify=old
def aviso_no_lugar(m,d):
 # O servidor respondeu com um aviso no lugar do arquivo: mostra o aviso, e nao "tamanho diverge".
 # O link acabou de ser liberado: outro captcha daria no mesmo, entao nao pede de novo.
 old=play.open_session,play.verify;seen=[]
 def check(t):seen.append(1);t.url,t.browser_size,t.browser_hops=A+'aviso',len(data),0
 play.open_session,play.verify=lambda t,hand='':None,check
 try:
  m.add(['https://rootz.so/d/x'],d,False,True);until(m,lambda:states(m)==['error'],15)
  assert m.jobs[0]['note']=='O servidor recusou o link: Wrong IP' and len(seen)==1,(seen,m.jobs[0])
 finally:play.open_session,play.verify=old
def um_por_vez(m,d):
 # Enquanto um arquivo do 1fichier baixa, nao abre a pagina de outro.
 old=play.open_session,play.verify,m.next;seen=[]
 play.open_session,play.verify=lambda t,hand='':None,lambda t:seen.append(t.source)
 try:
  with m.lock:
   m.paused=True;m.add(['https://1fichier.com/?aaaaaa1','https://1fichier.com/?aaaaaa2','https://rootz.so/d/x'],d,False,False)
   m.next=lambda:None;m.running=[play.Active(m.jobs[0],m.make_task(m.jobs[0]))];m.jobs[0]['state']='active';m.validate()
  time.sleep(.3)
  assert seen==['https://rootz.so/d/x'],seen
 finally:m.running=[];play.open_session,play.verify,m.next=old
def uma_conexao(m,d):
 # O 1fichier nao aceita downloads simultaneos nem retomada: um pedido so, do comeco ao fim.
 import engine
 for u,ok in (('https://1fichier.com/?abcde12345fghij67890',True),('https://www.1fichier.com/?abc12345&af=1',True),('https://1fichier.com/tarifs.html',False),('https://1fichier.com/',False),('https://datavaults.co/oqpy7smkstqr/PPSA34579.7z',False),('https://datavaults.co/premium/',False),('https://1fichier.com.evil.st/?abcde12345fghij67890',False)):
  assert engine.landing(u)==ok,u
 t=m.make_task(dict(url='https://1fichier.com/?abcde12345fghij67890',folder=d,test=False));assert t.single and t.workers==1,(t.single,t.workers)
 assert not m.make_task(dict(url='https://rootz.so/d/x',folder=d,test=False)).single
 old=play.open_session,play.verify;spans.clear();loads['cheio2']=0
 def check(t):t.url,t.browser_size,t.browser_hops=A+('compara' if t.source.endswith('outro12345') else 'cheio2'),0,0
 play.open_session,play.verify=lambda t,hand='':None,check
 try:
  m.add(['https://1fichier.com/?abcde12345fghij67890'],d,False,True);until(m,lambda:states(m)==['done'],15)
  assert spans==[(1,0,len(data)-1)],spans
  m.add(['https://1fichier.com/?outro12345'],d,True,True);until(m,lambda:m.jobs[1]['state'] in('done','error'),15)
  assert sum(p=='compara' for _,_,p in hits)==1 and '1 conex' in m.jobs[1]['note'],(hits,m.jobs[1])
 finally:play.open_session,play.verify=old
fails=[]
for f in (segue,desiste,adiciona,pausa,reabre,ocupado,fluxo_unico,troca_logo,link_mantido,janela_ocupada,pausa_informada,aviso_no_lugar,um_por_vez,uma_conexao):
 hits.clear()
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d))
  try:f(m,d);print('ok   ',f.__name__,flush=True)
  except AssertionError as e:fails.append(f.__name__);print('FALHA',f.__name__,str(e)[:300],flush=True)
  m.shutdown()
for s in servers:s.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Espera PASS')
