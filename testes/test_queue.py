from play import Manager,Api,sites
from tempfile import TemporaryDirectory
import time, threading, play
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch
data=bytes(range(256))*65536
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  if self.path=='/404':return self.send_error(404)
  span=self.headers.get('Range')
  a,b=map(int,span[6:].split('-')) if span else (0,len(data)-1)
  self.send_response(206 if span else 200)
  if span:self.send_header('Content-Range',f'bytes {a}-{b}/{len(data)}')
  self.send_header('Content-Length',str(b-a+1))
  self.send_header('ETag','"one"')
  self.send_header('Content-Disposition',f'attachment; filename="{self.path[1:]}.bin"')
  self.end_headers()
  try:
   for i in range(a,b+1,65536):
    time.sleep(.008)
    self.wfile.write(data[i:min(i+65536,b+1)])
  except OSError:pass
def wait(test):
 for _ in range(350):
  with m.lock:
   if test():return
  time.sleep(.02)
 raise AssertionError(m.snapshot())
if __name__=='__main__':
 # Os sites do menu abrem na janela do app; o navegador padrao so entra se ela falhar.
 with patch('play.browser.open') as visit,patch('webbrowser.open') as outside:
  for s in sites:Api().visit(s)
  assert [c.args[0] for c in visit.call_args_list]==list(sites.values()) and not outside.called
  visit.side_effect=OSError;Api().visit(next(iter(sites)))
  assert outside.call_args.args[0]==next(iter(sites.values()))
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 with TemporaryDirectory() as d:
  m=Manager(Path(d))
  base=f'http://127.0.0.1:{server.server_port}/'
  m.add([base+s for s in ['a','b','b','c','404']],d,False,False)
  assert len(m.jobs)==4 and m.paused and base.encode() not in m.path.read_bytes()
  m.action('remove',m.jobs[2]['id'])
  m.action('up',m.jobs[1]['id'])
  m=Manager(Path(d))
  assert m.paused and [j['name'] for j in m.jobs]==['b','a','404']
  m.action('start','')
  wait(lambda:m.task and m.task.active>0)
  m.action('pause','')
  wait(lambda:not m.job)
  assert m.jobs[0]['state']=='wait',m.snapshot()
  m.action('start','')
  wait(lambda:m.task and m.task.active>0)
  m.action('skip',m.job['id'])
  wait(lambda:not m.job)
  assert [j['state'] for j in m.jobs]==['paused','done','error'],m.snapshot()
  m.action('retry',m.jobs[0]['id'])
  wait(lambda:not m.job)
  m.action('clean','')
  assert len(m.jobs)==1 and all((Path(d)/f'{s}.bin').read_bytes()==data for s in 'ab')
  # Link clicado na aba Sites: comeca sozinho, e a janela diz o que aconteceu.
  said=[]
  with patch.object(play.browser,'note',said.append):
   play.mgr=m;api=Api()
   assert api.capture([base+'d'],d)=='' and 'iniciado' in said[-1] and m.job
   assert api.capture([base+'e'],d)=='' and 'fila' in said[-1]
   assert api.capture([base+'e'],d)=='' and 'já está' in said[-1]
   assert api.capture([base+'f'],'relativa') and 'Não' in said[-1]
   wait(lambda:not m.job)
   assert [j['state'] for j in m.jobs][-2:]==['done','done'],m.snapshot()
  # Ocultar concluidos: a escolha e lembrada, e mover pula os itens que nao aparecem.
  m.action('pause','')
  for j in [j for j in m.jobs if j['state']!='done']:m.action('remove',j['id'])
  m.add([base+'g',base+'h'],d,False,False)
  g,h=m.jobs[-2:];m.jobs.remove(h);m.jobs.insert(0,h)
  m.action('hide','');assert m.snapshot()['hide'] and all(j['state']=='done' for j in m.jobs[1:-1]) and len(m.jobs)>3
  m.action('up',g['id']);assert m.jobs[0] is g and m.jobs[-1] is h,m.snapshot()
  m=Manager(Path(d));assert m.snapshot()['hide'];m.action('hide','');assert not m.snapshot()['hide']
  print('queue OK')
 server.shutdown()

