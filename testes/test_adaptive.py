from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
import time,threading,tempfile,hashlib,sys
from pathlib import Path
import adaptive
from play import Manager
from adaptive import initial
if '--full' not in sys.argv:adaptive.BLOCK=128*1024
B=adaptive.BLOCK
calls=[]
class Server(ThreadingHTTPServer):request_queue_size=128
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  path=self.path[1:]
  size=B*(66 if path in ('fast','slow') else 18)
  header=self.headers.get('Range')
  a,b=map(int,header[6:].split('-')) if header and path!='single' else (0,size-1)
  calls.append((path,a,b))
  if path=='limit' or (path=='burst' and b>0 and a==0):
   self.send_response(429);self.send_header('Retry-After','120');self.end_headers();return
  if path=='flaky' and a==0 and b>0 and calls.count((path,a,b))==1:
   self.send_response(502);self.end_headers();return
  if b>0:time.sleep(.8 if path=='slow' and a>=32*B else .24)
  partial=header and path!='single'
  self.send_response(206 if partial else 200)
  if partial:self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
  self.send_header('Content-Length',str(b-a+1))
  self.send_header('ETag','"test"')
  self.end_headers()
  try:
   for pos in range(a,b+1,B):self.wfile.write(bytes([pos//B])*min(B,b-pos+1))
  except OSError:pass
server=Server(('127.0.0.1',0),H)
threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}/'
for path,n in [('fast',16),('single',1),('flaky',8),('limit',8),('burst',8)]:
 with tempfile.TemporaryDirectory() as d:
  calls.clear()
  m=Manager(Path(d))
  m.add([base+path],d,False,True)
  for _ in range(1500):
   with m.lock:
    if not m.job:break
   time.sleep(.02)
  j=m.snapshot()['rows'][0]
  print(path,j['state'],j.get('peak'),m.profiles,flush=True)
  m=Manager(Path(d))
  assert initial(m.profiles.get('127.0.0.1',{}))==n and initial(m.profiles.get('example.org',{}))==16
  assert m.make_task(m.jobs[0]).workers==n
  if path in ('limit','burst'):
   attempts=len(calls)
   m.action('start','')
   assert j['state']=='wait' and j['blocked'] and len(calls)==attempts and not m.job
   continue
  assert j['state']=='done'
  if path=='fast':assert j['peak']==16 and len(calls)==67
  with (Path(d)/j['name']).open('rb') as f:
   for i in range(66 if path in ('fast','slow') else 18):assert f.read(B)==bytes([i])*B
   assert not f.read(1)
server.shutdown()
print('Adaptive PASS')

