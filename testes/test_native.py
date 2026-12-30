from engine import *
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        span=self.headers.get('Range')
        if self.path=='/busy' or span and self.path=='/reject':
            self.send_error(503);return
        a,b=map(int,span[6:].split('-')) if span else (0,16*MB-1)
        self.send_response(206 if span else 200)
        if span:self.send_header('Content-Range',f'bytes {a}-{b}/{16*MB}')
        self.send_header('Content-Length',str(b-a+1))
        if self.path=='/single':self.send_header('Accept-Ranges','none')
        self.end_headers()
        self.wfile.write(b'x'*(b-a+1))
server=ThreadingHTTPServer(('127.0.0.1',0),H)
threading.Thread(target=server.serve_forever,daemon=True).start()
for route in ['/busy','/reject','/single','/ok']:
    t=Transfer('https://vik1ngf1le.online/f/Test','.',32)
    t.url=f'http://127.0.0.1:{server.server_port}'+route
    try:
        print(route,compare(t))
        assert route in ('/single','/ok')
        assert len(t.codes)==(1 if route=='/single' else 9)
    except Limit as e:
        print(route,e)
        assert '503' in str(e) and (route=='/busy' or route=='/reject' and t.single_rate>0)
    assert t.codes[0][0]=='normal'
server.shutdown()
