"""Um parcial na pasta e reaproveitado mesmo que o arquivo venha de outro link."""
import tempfile,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from play import Manager
N=64<<20
data=bytes(range(251))*(N//251+1);data=data[:N]
sent=[0];tag=['"v1"'];lock=threading.Lock()
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  span=self.headers.get('Range');a,b=map(int,span[6:].split('-')) if span else (0,N-1)
  self.send_response(206 if span else 200)
  if span:self.send_header('Content-Range',f'bytes {a}-{b}/{N}')
  if tag[0]:self.send_header('ETag',tag[0])
  self.send_header('Content-Length',str(b-a+1));self.send_header('Content-Disposition','attachment; filename="jogo.pkg"');self.end_headers()
  try:
   for i in range(a,b+1,262144):
    part=data[i:min(i+262144,b+1)];time.sleep(.06);self.wfile.write(part)
    with lock:sent[0]+=len(part)
  except OSError:pass
s=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=s.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{s.server_port}/'
def until(m,test,seconds=25):
 end=time.time()+seconds
 while time.time()<end:
  with m.lock:
   if test():return
  time.sleep(.02)
 raise AssertionError('tempo esgotado',m.snapshot())
def interrupted(m,d,url):
 m.add([base+url],d,False,True);until(m,lambda:m.task and m.task.count>=24<<20);m.action('skip',m.job['id']);until(m,lambda:not m.job)
 have=m.jobs[0]['count'];m.action('remove',m.jobs[0]['id']);assert not m.jobs and have>=24<<20
 return have
def finish(m,d,url):
 with lock:sent[0]=0
 m.add([base+url],d,False,True);until(m,lambda:m.jobs[-1]['state'] in('done','error'));assert m.jobs[-1]['state']=='done',m.jobs
 return sent[0]
def parts(d):return len(list(Path(d).glob('.turbo-*.part')))
def outro_link(m,d):
 have=interrupted(m,d,'pagina1');got=finish(m,d,'pagina2')
 assert got<=N-have+(9<<20),('baixou de novo',got>>20,have>>20)
 assert (Path(d)/'jogo.pkg').read_bytes()==data and not parts(d)
def outra_versao(m,d):
 interrupted(m,d,'pagina1');tag[0]='"v2"';got=finish(m,d,'pagina2')
 assert got>=N and parts(d)==1 and (Path(d)/'jogo.pkg').read_bytes()==data
fails=[]
for f in (outro_link,outra_versao):
 tag[0]='"v1"'
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  m=Manager(Path(d))
  try:f(m,d);print('ok   ',f.__name__,flush=True)
  except Exception as e:fails.append(f.__name__);print('FALHA',f.__name__,type(e).__name__,str(e)[:250],flush=True)
  m.shutdown()
s.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Retoma PASS')
