"""Conexoes lentas, travadas e ajuste automatico durante o download."""
import sys,tempfile,threading,time
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import adaptive
from play import Manager
adaptive.BLOCK=B=512*1024
adaptive.RESCUE=.6;adaptive.SETTLE=.3;adaptive.EVAL=.7;adaptive.COOL=60;adaptive.BREATH=.5
MB=1048576
refused={}
SIZES={'lentas':96,'trava':48,'escala':110,'teto':60,'recusa':90,'longa':90,'site_lento':6,'limite':90,'largada':40,'insiste':40,'sobe':60,'desce':60}
state={k:dict(n=0,live=0,seen=set(),peak=0,next=0) for k in SIZES};lock=threading.Lock()
def content(i):return bytes([i%251])*B
class Server(ThreadingHTTPServer):
 request_queue_size=256;daemon_threads=True
 def handle_error(self,*a):pass
class H(BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*a):pass
 def do_GET(self):
  k=self.path[1:];s=state[k];size=SIZES[k]*MB
  a,b=map(int,self.headers['Range'][6:].split('-'));counted=True
  with lock:
   s['n']+=1;n=s['n'];first=a not in s['seen'];s['seen'].add(a);s['live']+=1;live=s['live'];s['peak']=max(s['peak'],live)
  try:
   if k in('largada','desce') and live>8 or k=='insiste' and b>0:
    # Recusa sem informar prazo.
    self.send_response(429);self.send_header('Content-Length','0');self.end_headers();return
   if k in('recusa','longa','limite') and live>40:
    refused[k]=refused.get(k,0)+1
    self.send_response(429);self.send_header('Retry-After','120' if k=='longa' else '1');self.send_header('Content-Length','0');self.end_headers();return
   self.send_response(206);self.send_header('Content-Range',f'bytes {a}-{b}/{size}');self.send_header('ETag','"v"');self.send_header('Content-Length',str(b-a+1));self.end_headers()
   rate={'lentas':.03e6 if n%10==5 else 2e6,'trava':2e6,'escala':.5e6,'recusa':.5e6,'longa':.5e6,'limite':.5e6,'site_lento':.12e6,'largada':2e6,'sobe':.5e6,'desce':.5e6}.get(k)
   start=time.monotonic();sent=0;total=b-a+1
   while sent<total:
    if k=='trava' and first and a//B==20 and sent>=total//2:time.sleep(15);return
    pos=a+sent;chunk=content(pos//B)[pos%B:][:16384][:total-sent]
    if k=='teto':
     # Limite unico para todas as conexoes.
     with lock:s['next']=t=max(s['next'],time.monotonic())+len(chunk)/12e6
     time.sleep(max(0,t-time.monotonic()))
    if sent+len(chunk)==total:
     # A conexao deixa de contar antes de o cliente poder pedir outro trecho.
     with lock:s['live']-=1;counted=False
    self.wfile.write(chunk);sent+=len(chunk)
    if rate:time.sleep(max(0,sent/rate-(time.monotonic()-start)))
  except OSError:pass
  finally:
   if counted:
    with lock:s['live']-=1
server=Server(('127.0.0.1',0),H);threading.Thread(target=server.serve_forever,daemon=True).start()
def run(k,profile=None):
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d))
  if profile:m.profiles['127.0.0.1']=dict(n=profile,until=time.time()+999)
  start=time.time();m.add([f'http://127.0.0.1:{server.server_port}/{k}'],d,False,True)
  while True:
   with m.lock:
    if not m.job:break
   if time.time()-start>40:m.shutdown();raise AssertionError('tempo esgotado',m.snapshot())
   time.sleep(.02)
  spent=time.time()-start;j=m.jobs[0]
  if j['state']=='done':
   with (Path(d)/j['name']).open('rb') as f:
    assert all(f.read(B)==content(i) for i in range(SIZES[k]*MB//B)) and not f.read(1),'conteudo diferente'
  return j,spent,m.profiles['127.0.0.1'].get('n') if m.profiles else None,m
def lentas():
 j,t,_,_=run('lentas',16);assert j['state']=='done' and t<9,(t,j)
def trava():
 j,t,_,_=run('trava',16);assert j['state']=='done' and t<8,(t,j)
def escala():
 j,t,n,_=run('escala');assert j['state']=='done' and n==64 and state['escala']['peak']>=60,(t,n,j)
def teto():
 j,t,n,_=run('teto');assert j['state']=='done' and n==16,(t,n,j)
def recusa():
 # O site aceita 32: a tentativa de 64 volta atras, espera o prazo e termina.
 j,t,n,m=run('recusa');assert j['state']=='done' and n==32 and not m.paused,(t,n,j)
def longa():
 j,t,n,m=run('longa');assert j['state']=='wait' and m.blocked(j) and not m.paused and n<=32,(t,n,j)
def finish(m):
 end=time.time()+25
 while time.time()<end:
  with m.lock:
   if not m.job and m.jobs[-1]['state']!='wait':break
  time.sleep(.02)
 assert m.jobs[-1]['state']=='done',m.jobs[-1]
def lembra():
 # Depois da pausa pedida pelo site, nao tenta de novo o numero que ele recusou.
 adaptive.COOL=.3
 try:
  with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
   m=Manager(Path(d));url=f'http://127.0.0.1:{server.server_port}/'
   m.profiles['127.0.0.1']=dict(n=32,until=time.time()+999)
   m.add([url+'longa'],d,False,True);end=time.time()+20
   while m.job and time.time()<end:time.sleep(.02)
   assert m.jobs[0]['state']=='wait',m.jobs[0]
   # As conexoes da primeira tentativa precisam terminar no servidor de teste.
   while state['longa']['live'] and time.time()<end:time.sleep(.02)
   before=refused['longa'];m.profiles['127.0.0.1']['blocked']=0;m.wake();finish(m)
   assert refused['longa']==before,('repetiu o excesso',refused['longa']-before)
   # O proximo arquivo do mesmo site tambem respeita.
   m.add([url+'limite'],d,False,True);finish(m)
   assert not refused.get('limite'),refused
   m.shutdown()
 finally:adaptive.COOL=60
def largada():
 # O site aceita 8 e recusa as 16 iniciais: reduz e segue, sem parar a fila.
 j,t,n,m=run('largada');assert j['state']=='done' and n==8 and not j.get('waits') and not m.blocked(j) and t<12,(t,n,j)
def insiste():
 # Recusa tudo: uma unica nova tentativa, menor, e depois respeita a pausa.
 j,t,n,m=run('insiste');assert j['state']=='wait' and m.blocked(j) and state['insiste']['n']<=25,(state['insiste']['n'],j)
def viking():
 # O VikingFile recusou 16 conexoes e aceitou 8.
 for host in('vik1ngf1le.online','vikingfile.com','www.vikingfile.com'):
  t=adaptive.AdaptiveTransfer(f'https://{host}/f/abc','.',dict(n=64,until=time.time()+999),None);assert (t.workers,t.limit)==(8,16),(host,t.workers,t.limit)
  t=adaptive.AdaptiveTransfer(f'https://{host}/f/abc','.',{},None);assert t.workers==8
  t=adaptive.AdaptiveTransfer(f'https://{host}/f/abc','.',dict(n=2,until=time.time()+999,cap=4,capped=time.time()+999),None);assert (t.workers,t.limit)==(2,4)
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d));m.add(['https://vikingfile.com/f/abc'],d,False,False);assert m.snapshot()['rows'][0]['n']==m.jobs[0]['n']==8;m.shutdown()
def gentil(k):
 # Site que comeca com 8 e pode ir ate 16.
 adaptive.START['127.0.0.1']=8;adaptive.CAPS['127.0.0.1']=16
 try:return run(k)
 finally:del adaptive.START['127.0.0.1'],adaptive.CAPS['127.0.0.1']
def sobe():
 j,t,n,_=gentil('sobe');assert j['state']=='done' and n==16 and state['sobe']['peak']<=17 and t<12,(t,n,state['sobe']['peak'],j)
def desce():
 # 16 recusadas no meio, sem prazo: volta para 8 em instantes, guarda o limite e nao para a fila.
 j,t,n,m=gentil('desce');p=m.profiles['127.0.0.1']
 assert j['state']=='done' and n==8 and p['cap']==8 and state['desce']['peak']>8 and not j.get('waits') and not m.blocked(j) and t<22,(t,p,j)
def blocos():
 # Menos pedidos, maiores, sem passar da memoria combinada.
 t=adaptive.AdaptiveTransfer('https://vikingfile.com/f/a','.',{},None);t.budget=320<<20;assert t.block==16<<20 and t.window(16)*t.block<=320<<20 and t.window(16)>=16,(t.block,t.window(16))
 t=adaptive.AdaptiveTransfer('https://rootz.so/d/a','.',{},None);assert t.block==B
 adaptive.BLOCKS['127.0.0.1']=4*B
 try:j,_,_,_=run('site_lento',4);assert j['state']=='done' and state['site_lento']['n']<=SIZES['site_lento']*MB//(4*B)+1,(state['site_lento']['n'],j)
 finally:del adaptive.BLOCKS['127.0.0.1'];state['site_lento'].update(n=0)
def folga():
 # Um trecho atrasado nao pode parar os outros: folga de duas vezes as conexoes, se houver memoria livre.
 old=adaptive.free_memory
 try:
  for free,blocks in((16<<30,192),(2<<30,128),(1<<30,80),(0,80)):
   adaptive.free_memory=lambda:free
   t=adaptive.AdaptiveTransfer('https://rootz.so/d/a','.',{},None);t.block=4<<20
   assert t.window(64)==blocks and t.window(8)==24,(free,t.window(64),t.window(8))
 finally:adaptive.free_memory=old
 assert adaptive.free_memory()>64<<20
def ritmo():
 # A tela mostra a media dos ultimos segundos, e uma parada de verdade ainda aparece.
 from play import Pace
 p=Pace();got=0;seen=[]
 for i in range(20):
  got+=100 if i%2 else 20;seen.append(p.add(i*.7,got))
 assert max(seen[8:])-min(seen[8:])<=25 and all(70<x<105 for x in seen[8:]),seen
 for i in range(20,28):last=p.add(i*.7,got)
 assert last==0,last
def antigo():
 # O limite que veio da largada com 16 nao impede a tentativa gradual. Um limite novo vale.
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d));late=time.time()+999
  m.profiles.update({'vik1ngf1le.online':dict(n=8,until=late,reason='Velocidade medida',cap=8,capped=late),'rootz.so':dict(n=32,until=late,reason='x',cap=32,capped=late)});m.save()
  m=Manager(Path(d));assert 'cap' not in m.profiles['vik1ngf1le.online'] and m.profiles['vik1ngf1le.online']['until']==0 and m.profiles['rootz.so']['cap']==32,m.profiles
  t=m.make_task(dict(url='https://vik1ngf1le.online/f/a',folder=d,test=False));assert (t.workers,t.limit)==(8,16)
  t.remember(8,'Limite do site',8);t.remember(8,'Velocidade medida')
  m=Manager(Path(d));t=m.make_task(dict(url='https://vik1ngf1le.online/f/a',folder=d,test=False));assert (t.workers,t.limit)==(8,8)
def site_lento():
 # Todas as conexoes iguais: nenhuma troca, so um pedido por bloco mais o primeiro.
 j,t,_,_=run('site_lento',4);assert j['state']=='done' and state['site_lento']['n']==SIZES['site_lento']*MB//B+1,(state['site_lento']['n'],j)
def case(f):
 try:f();return f.__name__,''
 except Exception as e:return f.__name__,(type(e).__name__+" "+str(e))[:400]
fails=[]
for f in (lentas,trava,escala,teto,recusa,longa,lembra,largada,insiste,viking,sobe,desce,blocos,folga,ritmo,antigo,site_lento):
 if sys.argv[1:] and f.__name__ not in sys.argv[1:]:continue
 name,error=case(f);print('FALHA' if error else 'ok   ',name,error,flush=True)
 if error:fails.append(name)
server.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Velocidade PASS')
