from engine import *
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from tempfile import TemporaryDirectory
calls=[]
data=os.urandom(5*MB)
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  calls.append(self.headers.get('Range'))
  if self.path=='/slow':
   self.send_response(503);self.end_headers();self.wfile.write(b'<Error><Code>SlowDown</Code></Error>');return
  pos=int(calls[-1].split('=')[1].split('-')[0]) if calls[-1] else 0
  end=int(calls[-1].split('-')[1])+1 if calls[-1] else len(data)
  self.send_response(206 if calls[-1] else 200)
  if calls[-1]:self.send_header("Content-Range",f"bytes {pos}-{end-1}/{len(data)}")
  self.send_header('ETag','"test"');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-pos));self.end_headers()
  try:
   for i in range(pos,end,262144):
    self.wfile.write(data[i:min(end,i+262144)]);time.sleep(.02)
  except OSError:pass
server=ThreadingHTTPServer(('127.0.0.1',0),H)
threading.Thread(target=server.serve_forever,daemon=True).start()
with TemporaryDirectory() as folder:
 for mode in ('slow','pause','resume'):
  t=Transfer('https://vik1ngf1le.online/f/Test',folder,1)
  t.url=f'http://127.0.0.1:{server.server_port}/'+('slow' if mode=='slow' else 'data')
  if mode=='pause':threading.Timer(.16,t.stop.set).start()
  try:
   path=t.run()
   assert mode=='resume' and path.read_bytes()==data and t.initial>0
  except Stop:assert mode=='pause'
  except Limit as e:assert mode=='slow' and 'SlowDown' in str(e);print(e)
 assert len(calls)==4 and calls[-1].startswith('bytes=')
 print(calls)
server.shutdown()
