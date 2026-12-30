from bench21 import *
from session import open_session,verify
from engine import Stop,Limit,MB
class Enough(Exception):pass
class Sample:
 def __init__(self):self.n=0;self.start=time.monotonic()
 def tell(self):return self.n
 def write(self,b):
  if self.n>=256*MB:raise Enough
  self.n+=len(b)
  if self.n in [128*MB,256*MB]:
   print('stage',self.n//MB,'MiB',round(128*MB/(time.monotonic()-self.start)/1e6,2),'MB/s',flush=True)
   self.start=time.monotonic()
class Probe(AdaptiveTransfer):
 def save(self,ranges,r=None):
  print('size',self.total,'ranges',ranges,flush=True)
  self.ts=time.monotonic()
  if r is None:
   self.multi(Sample())
  else:
   self.workers=self.peak=1
   for b in r.iter_content(262144):
    self.count+=len(b)
    if self.count>=32*MB or self.stop.is_set():break
def measure(k,browser):
 t=Probe(links[k],'.',{},lambda n,r:print('choice',n,r,flush=True))
 start=time.monotonic()
 print('START',k,flush=True)
 timer=None
 try:
  if browser:
   open_session(t)
   guard=threading.Timer(125,t.stop.set);guard.daemon=True;guard.start()
   try:verify(t)
   finally:guard.cancel()
   print('verified',k,site(t.url),t.browser_size,flush=True)
  timer=threading.Timer(100,t.stop.set);timer.daemon=True;timer.start()
  t.run()
 except Enough:pass
 except Exception as e:print(k,type(e).__name__,str(e)[:145] if isinstance(e,(ValueError,Limit)) else t.mode[:95],flush=True)
 finally:
  if timer:timer.cancel()
  if hasattr(t,'ts'):
   elapsed=time.monotonic()-t.ts
   print(k,'peak',t.peak,'written',t.count,'read',t.received,'seconds',round(elapsed,2),'MB/s',round(t.count/1e6/elapsed,2),flush=True)
  if hasattr(t,'release_window'):t.release_window()
if __name__=='__main__':
 from getpass import getpass
 url=getpass('Cole o link autorizado para medir (entrada oculta): ').strip()
 if not url.startswith(('https://','http://')) or not site(url):raise SystemExit('Endereço inválido')
 key=site(url)
 links[key]=url
 measure(key,landing(url))



