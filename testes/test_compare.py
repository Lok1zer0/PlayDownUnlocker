from engine import *
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from collections import Counter
counts=Counter()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        counts[self.path]+=1
        if (self.path=='/429' and counts[self.path]==1) or self.path=='/503' or (self.path=='/509' and counts[self.path]>1):
            self.send_response(int(self.path[1:]))
            self.send_header('Retry-After','1')
            self.end_headers()
            return
        a,b=map(int,self.headers['Range'][6:].split('-'))
        assert b>0
        self.send_response(200 if self.path=='/single' else 206)
        self.send_header('Content-Length',str(b-a+1))
        self.send_header('Content-Range',f'bytes {a}-{b}/{32*MB}')
        self.end_headers()
        self.wfile.write(b'x'*(b-a+1))
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
for route in ('/429','/503','/509','/single'):
    t=Transfer(f'http://127.0.0.1:{server.server_port}'+route,'.',32)
    try:
        m=compare(t)
        print(route,m)
        assert counts[route]==(10 if route=='/429' else 1)
    except Limit as e:
        print(e)
        assert route[1:] in str(e)
        if route=='/509':assert t.single_rate>0
        if route in ('/503','/429'):assert counts[route]==1
server.shutdown()
