"""Quedas passageiras: o download deve se recuperar sem ação do usuário."""
import threading,tempfile,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch
import requests
import engine,adaptive,play
from play import Manager
engine.WAITS=(.01,)*8
adaptive.BLOCK=B=16*1024
N=1200
hits=[];seen={};lock=threading.Lock()
def content(i):return bytes([i%251])*B
class Server(ThreadingHTTPServer):
 request_queue_size=128
 def handle_error(self,*a):pass # O cliente fecha conexoes de proposito.
class H(BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1' # Reaproveita conexoes e nao esgota as portas do Windows.
 def log_message(self,*a):pass
 def fail(self,code,**headers):
  self.send_response(code)
  for k,v in headers.items():self.send_header(k.replace('_','-'),v)
  self.send_header('Content-Length','0');self.end_headers()
 def do_GET(self):
  path=self.path[1:];header=self.headers.get('Range')
  a,b=map(int,header[6:].split('-')) if header else (0,N*B-1)
  with lock:
   hits.append((a,b));seen[a,b]=n=seen.get((a,b),0)+1
  i=a//B
  if path=='glitch' and b and i%100==50 and n==1:return self.fail(502)
  if path=='520' and b and i==50 and n==1:return self.fail(520)
  if path=='first' and not b and n<=2:return self.fail(502)
  if path=='dead':return self.fail(502)
  if path=='404':return self.fail(404)
  if path=='limit':return self.fail(429,Retry_After='90')
  if path=='outage' and b and i>=300 and seen.get((300*B,301*B-1),0)<=6:
   # Queda completa: nenhuma resposta HTTP.
   self.close_connection=True;self.connection.close();return
  whole=path in ('drop','always')
  self.send_response(200 if whole or not header else 206)
  if header and not whole:self.send_header('Content-Range',f'bytes {a}-{b}/{N*B}')
  if whole:a,b=0,N*B-1
  if path!='always' and path!='drop':self.send_header('ETag','"t"');self.send_header('Accept-Ranges','bytes')
  self.send_header('Content-Length',str(b-a+1));self.end_headers()
  cut=b-a+1
  if path=='always' or path=='drop' and n==1 or path=='stream' and len(hits)==1:cut=N*B//2;self.close_connection=True
  try:
   while cut>0:
    part=content(a//B)[a%B:][:cut];self.wfile.write(part);a+=len(part);cut-=len(part)
  except OSError:pass
server=Server(('127.0.0.1',0),H)
threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}/'
def intact(path):
 with path.open('rb') as f:return all(f.read(B)==content(i) for i in range(N)) and not f.read(1)
def run(route,profile=None,during=None):
 hits.clear();seen.clear()
 with tempfile.TemporaryDirectory() as d:
  m=Manager(Path(d))
  if profile:m.profiles['127.0.0.1']=dict(n=profile,until=time.time()+999)
  m.add([base+route],d,False,True)
  if during:during(m)
  limit=time.time()+40
  while True:
   with m.lock:
    if not m.job:break
   if time.time()>limit:m.shutdown();raise AssertionError('tempo esgotado',m.snapshot())
   time.sleep(.01)
  j=m.jobs[0];ok=j['state']=='done' and intact(Path(d)/j['name'])
  return j,ok,m
fails=[]
def case(name,test):
 try:test();print('ok   ',name,flush=True)
 except AssertionError as e:fails.append(name);print('FALHA',name,'|',str(e)[:200],flush=True)
def glitch():
 j,ok,m=run('glitch',16)
 assert ok,j
 # Doze falhas isoladas nao podem deixar o site preso em uma conexao.
 assert m.profiles['127.0.0.1']['n']>=4,m.profiles
def cloudflare():
 j,ok,_=run('520',16);assert ok,j
def first():
 j,ok,_=run('first');assert ok,j
def drop():
 j,ok,_=run('drop');assert ok,j
def always():
 j,ok,_=run('always');assert j['state']=='error' and 2<=len(hits)<=5,(j,len(hits))
def outage():
 # A rede volta apenas depois de seis tentativas do mesmo trecho.
 j,ok,_=run('outage',16);assert ok,j
def dead():
 j,ok,_=run('dead');assert j['state']=='error' and 'HTTP 502' in j['note'] and 2<=len(hits)<=6,(j,len(hits))
def permanent():
 j,ok,_=run('404');assert j['state']=='error' and len(hits)==1,(j,len(hits))
def limited():
 j,ok,m=run('limit');assert j['state']=='wait' and len(hits)==1 and m.blocked(j) and not m.paused,(j,len(hits))
def pausing():
 def pause(m):
  time.sleep(.3);assert m.job,'desistiu sem esperar';m.action('skip',m.job['id'])
 with patch.object(engine,'WAITS',(30,)*8):
  start=time.time();j,ok,_=run('dead',None,pause)
 assert j['state']=='paused' and time.time()-start<3,j
def stream():
 # Fluxo unico com retomada, como nas paginas confirmadas no navegador.
 hits.clear();seen.clear()
 with tempfile.TemporaryDirectory() as d:
  t=engine.Transfer('https://vik1ngf1le.online/f/Test',d,1);t.url=base+'stream'
  try:p=t.run()
  except requests.RequestException as e:raise AssertionError(repr(e))
  assert intact(p) and t.initial>0 and hits[-1][0]>0,hits
for name,test in [('falhas isoladas ao longo do arquivo',glitch),('HTTP 520 em um trecho',cloudflare),('falha no primeiro pedido',first),('queda em fluxo sem retomada',drop),('fluxo que sempre cai tem limite',always),('fluxo unico retoma de onde parou',stream),('rede fora do ar por um tempo',outage),('servidor morto termina em erro',dead),('404 nao repete',permanent),('429 nao repete e espera o prazo',limited),('pausar durante a espera',pausing)]:case(name,test)
server.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Retry PASS')
