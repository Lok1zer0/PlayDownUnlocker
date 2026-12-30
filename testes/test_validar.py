"""Validacao antecipada: os links da fila sao verificados enquanto outro arquivo baixa."""
import tempfile,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import play
from play import Manager
from engine import Stop
play.MIN_WAIT=.3
data=bytes(range(256))*16384   # 4 MiB
opens=[];hits=[];refuse={};gates={};closed=set();latest={};single=False;number=0
lock=threading.Lock()
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  name,_,token=self.path[1:].partition('.');hits.append((time.time(),name,token))
  if refuse.get(name,0)>0 or single and token and token!=latest['token']:
   if refuse.get(name,0)>0:refuse[name]-=1
   return self.send_error(403)
  span=self.headers.get('Range');a,b=map(int,span[6:].split('-')) if span else (0,len(data)-1)
  self.send_response(206 if span else 200)
  if span:self.send_header('Content-Range',f'bytes {a}-{b}/{len(data)}')
  self.send_header('ETag','"e"');self.send_header('Content-Length',str(b-a+1))
  self.send_header('Content-Disposition',f'attachment; filename="{name}.bin"');self.end_headers()
  try:
   for i in range(a,b+1,65536):
    time.sleep(.03);self.wfile.write(data[i:min(i+65536,b+1)])
  except OSError:pass
server=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=server.serve_forever,daemon=True).start()
BASE=f'http://127.0.0.1:{server.server_port}/'
def fake_open(t,hand=''):
 opens.append((time.time(),t.source.rsplit('/',1)[-1],hand));t.release_window=lambda:None
def fake_verify(t):
 global number
 name=t.source.rsplit('/',1)[-1];end=time.time()+.3
 while time.time()<end or name in gates and not gates[name].is_set():
  if name in gates and time.time()>end:t.called=True
  if t.stop.is_set() or name in closed:raise Stop()
  time.sleep(.02)
 with lock:number+=1;latest['token']=str(number)
 t.url=BASE+name+'.'+latest['token'];t.browser_size=t.browser_hops=0
play.open_session,play.verify=fake_open,fake_verify
def page(n,host='www.rootz.so'):return f'https://{host}/d/{n}'
def until(m,test,seconds=15):
 end=time.time()+seconds
 while time.time()<end:
  with m.lock:
   if test():return
  time.sleep(.02)
 raise AssertionError('tempo esgotado',[(j['name'],j['state'],j['note']) for j in m.jobs],opens and [o[1:] for o in opens])
def states(m):return [j['state'] for j in m.jobs]
def opened(n):return [h for _,x,h in opens if x==n]
def first(n):return next(t for t,x,_ in hits if x==n)
def antecipa(m,d):
 m.add([page('a'),page('b'),page('c')],d,False,True);until(m,lambda:states(m)==['done']*3)
 finished=[t for t,x,_ in hits if x=='b'][0]
 assert max(t for t,x,_ in opens)<finished,'validou so depois do primeiro download'
 assert first('a')<first('b')<first('c') and len(opens)==3,opens
 assert all((Path(d)/f'{n}.bin').read_bytes()==data for n in 'abc')
def mostra(m,d):
 m.add([page('a'),page('b')],d,False,True)
 until(m,lambda:m.job and any(r.get('ready') for r in m.snapshot()['rows']))
 assert 'pronto' in m.snapshot()['rows'][1]['note']
 until(m,lambda:states(m)==['done']*2)
def ordem(m,d):
 m.add([page('a'),BASE+'x'],d,False,True);until(m,lambda:states(m)==['done']*2);assert first('a')<first('x')
def espera_usuario(m,d):
 gates['a']=threading.Event();play.HOLD=1
 m.add([page('a'),BASE+'x'],d,False,True)
 until(m,lambda:m.jobs[1]['state']=='done');assert m.jobs[0]['state']=='wait' and m.snapshot()['rows'][0]['check']=='user'
 gates['a'].set();until(m,lambda:states(m)==['done']*2)
def cede(m,d):
 # Ninguem atende a verificacao: os outros sites passam, e ela volta uma vez.
 play.TURN=1;play.PEEK=.2;gates['a']=threading.Event()
 m.add([page('a'),page('b','mocha.my/share')],d,False,True)
 until(m,lambda:m.jobs[1]['state']=='done');assert m.jobs[0]['state']=='wait' and [o[1] for o in opens][:2]==['a','b'],opens
 until(m,lambda:len(opened('a'))==2);gates['a'].set();until(m,lambda:states(m)==['done']*2)
def nao_cede(m,d):
 # Sem ninguem esperando, o usuario tem todo o tempo.
 play.TURN=.5;play.PEEK=.2;gates['a']=threading.Event();m.add([page('a')],d,False,True)
 time.sleep(2);assert m.checking and len(opens)==1,opens
def livre_antes(m,d):
 # Com vaga livre, verifica antes o site que pode comecar ja.
 m.add([page('a'),page('b'),page('c','mocha.my/share')],d,False,True);until(m,lambda:states(m)==['done']*3)
 assert [o[1] for o in opens]==['a','c','b'],opens
def vencido(m,d):
 refuse['b']=1;m.add([page('a'),page('b')],d,False,True);until(m,lambda:states(m)==['done']*2)
 assert opened('b')==['',''],opens
def recusado(m,d):
 refuse['a']=99;m.add([page('a'),page('b')],d,False,True);until(m,lambda:states(m)==['error','done'])
 got=opened('a');assert 2<=len(got)<=4 and got[0]==got[1]=='' and '403' in got[-1],got
def pausa(m,d):
 gates['a']=threading.Event();m.add([page('a')],d,False,True);until(m,lambda:m.checking)
 m.action('pause','');until(m,lambda:not m.checking);time.sleep(.3);assert states(m)==['wait'] and len(opens)==1
 gates['a'].set();m.action('start','');until(m,lambda:m.task and m.task.active>0);m.action('pause','');until(m,lambda:not m.job)
 # O link validado continua valendo: retomar nao abre a janela de novo.
 m.action('start','');until(m,lambda:states(m)==['done']);assert len(opens)==2,opens
def fechou(m,d):
 closed.add('a');m.add([page('a'),page('b')],d,False,True);until(m,lambda:states(m)==['paused','done']);assert len(opened('a'))==1
def remove(m,d):
 gates['a']=threading.Event();m.add([page('a'),page('b')],d,False,True);until(m,lambda:m.checking is m.jobs[0])
 m.action('remove',m.jobs[0]['id']);until(m,lambda:states(m)==['done'])
def um_por_vez(m,d):
 # O site invalida o link anterior quando gera outro: a fila deixa de antecipar nele.
 global single
 single=True;m.add([page(n) for n in 'abcd'],d,False,True);until(m,lambda:states(m)==['done']*4,25)
 assert len(opens)<=8,[o[1:] for o in opens]
def comparar(m,d):
 m.add([page('a')],d,True,True);until(m,lambda:m.jobs[0]['state'] in('done','error'));assert m.jobs[0]['state']=='done',m.jobs
def fecha_app(m,d):
 gates['a']=threading.Event();m.add([page('a')],d,False,True);until(m,lambda:m.checking);m.shutdown();until(m,lambda:not m.checking,3)
 m=Manager(Path(d));assert m.paused and states(m)==['wait']
fails=[]
for f in (antecipa,mostra,ordem,espera_usuario,cede,nao_cede,livre_antes,vencido,recusado,pausa,fechou,remove,um_por_vez,comparar,fecha_app):
 opens.clear();hits.clear();refuse.clear();gates.clear();closed.clear();single=False;play.HOLD=20;play.TURN=120;play.PEEK=2
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d))
  try:f(m,d);print('ok   ',f.__name__,flush=True)
  except Exception as e:fails.append(f.__name__);print('FALHA',f.__name__,type(e).__name__,str(e)[:350],flush=True)
  m.shutdown()
server.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Validar PASS')
