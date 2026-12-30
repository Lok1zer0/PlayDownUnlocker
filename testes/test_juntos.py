"""Downloads simultaneos: um por site, ate o numero escolhido, dividindo conexoes, memoria e disco."""
import sys,tempfile,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import adaptive,engine,play
from play import Manager
MB=1048576
adaptive.BLOCK=B=256*1024
adaptive.SETTLE=.2;adaptive.EVAL=.4
live={};most={};lock=threading.Lock();refuse=set()
class H(BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*a):pass
 def do_GET(self):
  host=self.headers['Host'].split(':')[0];size=int(self.path.split('/')[1])*MB;v=len(self.path)%251
  if host in refuse:
   self.send_response(429);self.send_header('Retry-After','30');self.send_header('Content-Length','0');self.end_headers();return
  a,b=map(int,self.headers['Range'][6:].split('-'))
  with lock:live[host]=live.get(host,0)+1;most[host]=max(most.get(host,0),live[host])
  try:
   self.send_response(206);self.send_header('Content-Range',f'bytes {a}-{b}/{size}');self.send_header('ETag','"v"');self.send_header('Content-Length',str(b-a+1));self.end_headers()
   n=b-a+1;t=time.monotonic();sent=0
   while sent<n:
    k=min(16384,n-sent);sent+=k;time.sleep(max(0,sent/.3e6-(time.monotonic()-t)));self.wfile.write(bytes([v])*k)   # A espera vem antes: o pedido acaba com o ultimo byte.
  except OSError:pass
  finally:
   with lock:live[host]-=1
class S(ThreadingHTTPServer):
 request_queue_size=256;daemon_threads=True
 def handle_error(self,*a):pass
# Porta livre: partes deste teste podem rodar ao mesmo tempo.
servers=[S(('127.0.0.1',0),H)];PORT=servers[0].server_port
servers+=[S((f'127.0.0.{i}',PORT),H) for i in(2,3,4)]
for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
u=lambda i,name,size=6:f'http://127.0.0.{i}:{PORT}/{size}/{name}'
class Fila:
 def __init__(self,parallel=2):self.parallel=parallel
 def __enter__(self):
  self.d=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.m=Manager(Path(self.d.name)/'dados');self.m.parallel=self.parallel;self.peak=0;return self
 def add(self,*links,now=True):self.m.add(list(links),self.d.name,False,now)
 def active(self):
  with self.m.lock:a=[j['name'] for j in self.m.jobs if j['state']=='active']
  self.peak=max(self.peak,len(a));return a
 def state(self,name):return next(j['state'] for j in self.m.jobs if j['name']==name)
 def until(self,test,limit=20):
  end=time.time()+limit
  while time.time()<end:
   self.active()
   if test():return
   time.sleep(.02)
  raise AssertionError('tempo esgotado',[(j['name'],j['state'],j['note']) for j in self.m.jobs])
 def done(self):return all(j['state']=='done' for j in self.m.jobs)
 def __exit__(self,*a):self.m.shutdown();self.d.cleanup()
def dois():
 with Fila() as f:
  f.add(u(1,'a.bin'),u(2,'bb.bin'),u(3,'ccc.bin'));f.until(lambda:len(f.active())==2)
  assert f.active()==['a.bin','bb.bin'],f.active()
  f.until(f.done);assert f.peak==2
  for i,n in((1,'a.bin'),(2,'bb.bin'),(3,'ccc.bin')):
   data=(Path(f.d.name)/n).read_bytes();assert len(data)==6*MB and set(data)=={len(f'/6/{n}')%251},n
def tres():
 with Fila(3) as f:
  f.add(*[u(i,f'{i}.bin') for i in(1,2,3,4)]);f.until(lambda:len(f.active())==3);f.until(f.done);assert f.peak==3
def um():
 with Fila(1) as f:f.add(u(1,'a.bin',3),u(2,'b.bin',3));f.until(f.done);assert f.peak==1
def mesmo_site():
 # O segundo do mesmo site espera a vez, e diz por que, e o terceiro, de outro site, passa na frente.
 with Fila(3) as f:
  f.add(u(1,'a.bin'),u(1,'b.bin'),u(2,'c.bin'));f.until(lambda:len(f.active())==2);assert f.active()==['a.bin','c.bin'],f.active()
  assert 'deste site' in f.m.snapshot()['rows'][1]['note'],f.m.snapshot()['rows'][1]
  while not f.done():
   a=f.active();assert not {'a.bin','b.bin'}<=set(a),a;time.sleep(.01)
def servico():
 p=play.place
 assert p('https://dn22.datavaults.co/d/x')==p('https://datavaults.co/abc') and p('https://www.vikingfile.com/f/a')==p('https://vik1ngf1le.online/f/b') and p('https://akirabox.com/a')==p('https://akirabox.to/a')
 assert p('https://a-33.1fichier.com/x')==p('https://1fichier.com/?abc') and p('https://a.example.co.uk/')=='example.co.uk' and p('https://rootz.so/d/x')!=p('https://mocha.my/share/x')
 assert p('http://127.0.0.1:80/a')!=p('http://127.0.0.2:80/a')
def conexoes():
 # 64 para o app todo. Quem estava sozinho cede, e recupera quando o outro termina.
 with Fila() as f:
  f.m.profiles['127.0.0.1']=dict(n=64,until=time.time()+999);f.add(u(1,'a.bin',150))
  f.until(lambda:f.m.running and f.m.running[0].t.active>=60);f.add(u(2,'b.bin',60));f.until(lambda:len(f.m.running)==2 and f.m.running[0].t.workers<=32,5)
  time.sleep(1.5);seen=[];end=time.time()+2
  while time.time()<end:seen.append((sum(r.t.workers for r in f.m.running),sum(live.values())));time.sleep(.02)
  # Ao trocar conexoes entre os dois, a soma pode passar por instantes.
  assert sum(w<=64 and n<=66 for w,n in seen)>=.8*len(seen),seen
  f.until(lambda:f.state('b.bin')=='done');f.until(lambda:f.state('a.bin')=='done' or f.m.running[0].t.workers==64,5)
  # O que foi medido com companhia nao vira a memoria do site.
  assert f.m.profiles['127.0.0.1']['n']==64,f.m.profiles
def sobra():
 # Um site que so aceita 4 deixa o resto para o outro.
 class T:
  def __init__(s,n):s.workers=n
 p=adaptive.Pool();a,b,c=T(64),T(4),T(16);p.join(a);assert p.quota(a)==64
 p.join(b);assert p.quota(a)==60 and p.quota(b)==32
 p.join(c);assert p.quota(c)==21 and p.quota(a)==44
 p.leave(b);p.leave(c);assert p.quota(a)==64
def memoria():
 old=adaptive.free_memory;adaptive.free_memory=lambda:16<<30
 try:
  p=adaptive.Pool();ts=[adaptive.AdaptiveTransfer(f'http://127.0.0.{i}/a','.',{},None) for i in(1,2,3)]
  for t in ts:t.block=4*MB;t.pool=p;p.join(t)
  assert sum(t.window(21)*t.block for t in ts)<=768*MB
 finally:adaptive.free_memory=old
def disco():
 # O que falta dos outros downloads ja esta comprometido.
 real=engine.shutil.disk_usage
 class U:free=20*MB
 with Fila() as f:
  try:
   f.add(u(1,'a.bin',16));f.until(lambda:f.m.running and f.m.running[0].t.active);engine.shutil.disk_usage=lambda p:U
   f.add(u(2,'b.bin',16));f.until(lambda:f.state('b.bin')=='error',8);assert 'Espaço' in f.m.jobs[1]['note'] and f.state('a.bin')=='active',f.m.jobs[1]
  finally:engine.shutil.disk_usage=real
def pausas():
 with Fila() as f:
  f.add(u(1,'a.bin',20),u(2,'b.bin',20));f.until(lambda:len(f.active())==2 and all(r.t.count for r in f.m.running))
  f.m.action('skip',f.m.jobs[0]['id']);f.until(lambda:f.state('a.bin')=='paused');assert f.state('b.bin')=='active'
  f.m.action('retry',f.m.jobs[0]['id']);f.until(lambda:len(f.active())==2)
  f.m.action('pause','');f.until(lambda:not f.m.running);assert [j['state'] for j in f.m.jobs]==['wait','wait']
  time.sleep(.3);assert not f.active();f.m.action('start','');f.until(lambda:len(f.active())==2)
def recusa():
 # Um site que recusa espera sozinho.
 refuse.add('127.0.0.2')
 try:
  with Fila() as f:
   f.add(u(1,'a.bin'),u(2,'b.bin'),u(3,'c.bin'));f.until(lambda:f.state('a.bin')==f.state('c.bin')=='done');assert f.state('b.bin')=='wait' and f.m.blocked(f.m.jobs[1])
 finally:refuse.clear()
def comparacao():
 # O diagnostico mede sozinho.
 with Fila(3) as f:
  f.add(u(1,'a.bin'));f.m.add([u(2,'b.bin',40)],f.d.name,True,True);f.add(u(3,'c.bin'))
  while f.state('b.bin') in('wait','active'):
   a=f.active();assert a==['b.bin'] or 'b.bin' not in a,a;time.sleep(.01)
def tela():
 with Fila() as f:
  s=f.m.snapshot();assert s['parallel']==2
  f.add(u(1,'a.bin',20),u(2,'b.bin',20));f.until(lambda:len(f.active())==2);time.sleep(1.2);f.m.snapshot();time.sleep(1)
  r=f.m.snapshot()['rows'];assert all(x['state']=='active' and x['rate']>0 and x['active']>0 and x['total']==20*MB for x in r),r
  f.m.action('parallel','3');assert f.m.parallel==3
  for bad in('0','9','x',''):f.m.action('parallel',bad);assert f.m.parallel==3
  assert Manager(Path(f.d.name)/'dados').parallel==3
def ordem():
 # As setas passam por cima de quem esta baixando.
 with Fila() as f:
  f.add(u(1,'a.bin',20),u(1,'b.bin'),u(2,'c.bin',20),u(2,'d.bin'));f.until(lambda:len(f.active())==2)
  assert f.active()==['a.bin','c.bin'];f.m.action('up',f.m.jobs[3]['id']);assert [j['name'][0] for j in f.m.jobs]==['a','d','c','b'],[j['name'] for j in f.m.jobs]
  f.m.action('up',f.m.jobs[1]['id']);assert [j['name'][0] for j in f.m.jobs]==['a','d','c','b']
fails=[]
for t in(dois,tres,um,mesmo_site,servico,conexoes,sobra,memoria,disco,pausas,recusa,comparacao,tela,ordem):
 if sys.argv[1:] and t.__name__ not in sys.argv[1:]:continue
 try:t();print('ok   ',t.__name__,flush=True)
 except Exception as e:print('FALHA',t.__name__,type(e).__name__,str(e)[:300],flush=True);fails.append(t.__name__)
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Juntos PASS')
