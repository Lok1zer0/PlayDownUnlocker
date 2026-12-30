"""Atualizacao automatica: escolha da versao, download conferido e troca do executavel."""
import hashlib,json,sys,tempfile,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import update
NEW=b'MZ'+b'novo'*50000
class H(BaseHTTPRequestHandler):
 release={};code=200;body=NEW;agents=[]
 def log_message(self,*a):pass
 def do_GET(self):
  H.agents.append(self.headers['User-Agent'])
  body=json.dumps(H.release).encode() if self.path=='/latest' else H.body
  self.send_response(H.code);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
server=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}'
update.API=base+'/latest';update.FILES=base+'/baixar/'
def release(tag='v9.0.0',**k):
 asset=dict(name='PlayDownUnlocker.exe',size=len(NEW),digest='sha256:'+hashlib.sha256(NEW).hexdigest(),browser_download_url=base+'/baixar/'+tag+'/PlayDownUnlocker.exe');asset.update(k)
 H.release=dict(tag_name=tag,draft=False,prerelease=False,assets=[dict(name='x.zip'),asset]);H.code=200;H.body=NEW
def versoes():
 assert update.newer('0.7.10','0.7.9') and update.newer('v1.0.0','0.7.7') and update.newer('0.8','0.7.7')
 assert not any(update.newer(a,'0.7.7') for a in('0.7.7','v0.7.7','0.7.6','0.7','','lixo','0.7.8-beta'))
def procura():
 release();i=update.latest();assert i['version']=='9.0.0' and i['size']==len(NEW),i
 assert set(H.agents)=={'PlayDownUnlocker/'+update.VERSION},H.agents
 release('v'+update.VERSION);assert update.latest() is None
 # Sem o resumo do arquivo, com endereco de outro lugar ou sem o executavel: nao atualiza.
 for bad in(dict(digest=None),dict(digest='md5:abc'),dict(browser_download_url='https://exemplo.com/PlayDownUnlocker.exe'),dict(name='Outro.exe'),dict(size=0)):
  release(**bad);assert update.latest() is None,bad
 for k in('draft','prerelease'):release();H.release[k]=True;assert update.latest() is None,k
 for code in(403,404,500):release();H.code=code;assert update.latest() is None,code
 H.release=[];H.code=200;assert update.latest() is None
def baixa():
 with tempfile.TemporaryDirectory() as d:
  target=Path(d)/'novo.exe';release();i=update.latest();seen=[]
  update.fetch(i,target,seen.append);assert target.read_bytes()==NEW and seen[-1]==100
  # Conteudo trocado, cortado ou maior: descarta.
  for body in(NEW[:-4]+b'ruim',NEW[:-100],NEW+b'x'):
   H.body=body;target.unlink(missing_ok=True)
   try:update.fetch(i,target,seen.append)
   except ValueError:pass
   else:raise AssertionError('aceitou arquivo errado')
   assert not target.exists()
def troca():
 with tempfile.TemporaryDirectory() as d:
  exe=Path(d)/'App.exe';new=Path(d)/'novo.exe';exe.write_bytes(b'velho');new.write_bytes(b'novo')
  update.swap(exe,new);assert exe.read_bytes()==b'novo' and update.aside(exe).read_bytes()==b'velho' and not new.exists()
  update.clean(exe);assert not update.aside(exe).exists() and exe.exists()
  # Falhou no meio: o programa antigo volta ao lugar.
  try:update.swap(exe,Path(d)/'inexistente.exe')
  except OSError:pass
  else:raise AssertionError('sem erro')
  assert exe.read_bytes()==b'novo'
def fluxo():
 with tempfile.TemporaryDirectory() as d:
  exe=Path(d)/'App.exe'
  def go(proves=True):
   exe.write_bytes(b'velho');u=update.Updater(exe);u.proves=lambda p,v:proves;u.run();return u
  release();u=go();assert u.state==dict(phase='pronta',version='9.0.0',pct=100) and exe.read_bytes()==NEW
  # O programa baixado nao abre: fica o atual, com aviso.
  u=go(False);assert u.state['phase']=='falhou' and exe.read_bytes()==b'velho' and [p.name for p in Path(d).iterdir()]==['App.exe'],u.state
  H.code=500;u=go();assert u.state is None and exe.read_bytes()==b'velho'
  release();H.body=b'x'*len(NEW);u=go();assert u.state['phase']=='falhou' and exe.read_bytes()==b'velho'
  # Rodando pelo codigo, sem executavel: nao procura nada.
  before=len(H.agents);u=update.Updater(None);u.run();assert u.state is None and len(H.agents)==before
fails=[]
for f in(versoes,procura,baixa,troca,fluxo):
 try:f();print('ok   ',f.__name__)
 except Exception as e:print('FALHA',f.__name__,type(e).__name__,str(e)[:300]);fails.append(f.__name__)
server.shutdown()
if fails:raise SystemExit('Falharam: '+', '.join(fails))
print('Update PASS')
