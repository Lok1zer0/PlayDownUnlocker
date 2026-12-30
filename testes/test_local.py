from engine import *
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from tempfile import TemporaryDirectory
data=os.urandom(32*MB+18)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        span=self.headers.get("Range") if self.path!='/single' else None
        a,b=map(int,span[6:].split('-')) if span else (0,len(data)-1)
        self.send_response(206 if span else 200)
        if span:self.send_header('Content-Range',f'bytes {a if self.path!="/bad" or b==0 else 2}-{b}/{len(data)}')
        self.send_header('Content-Length',str(b-a+1))
        self.send_header('ETag','"one"')
        self.send_header('Content-Disposition','attachment; filename="test.bin"')
        self.end_headers()
        try:
            for i in range(a,b+1,262144):
                time.sleep(.02)
                self.wfile.write(data[i:min(i+262144,b+1)])
        except OSError:pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
with TemporaryDirectory() as folder:
    for route,w in [('range',1),('range',8),('single',8),('bad',2),('pause',1),('pause',8)]:
        task=Transfer(f'http://127.0.0.1:{server.server_port}/'+route,folder,w)
        start=time.monotonic()
        if route=='pause' and w==1:threading.Timer(.56,task.stop.set).start()
        try:p=task.run()
        except Stop:assert task.count>0;print('pausado',task.count);continue
        except ValueError:assert route=='bad';print('intervalo incorreto rejeitado');continue
        assert route!='bad' and p.read_bytes()==data
        if route=='pause':assert task.initial>0
        print(route,w,p.name,round((len(data)-task.initial)/MB/(time.monotonic()-start),2),'MiB/s')
server.shutdown()

