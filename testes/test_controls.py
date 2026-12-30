from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
import subprocess,threading
class H(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        print(self.path,flush=True)
        if self.path=='/':
            self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers()
            self.wfile.write(b'<a id="download-link" href="/initial">Download</a><script>setTimeout(()=>document.querySelector("a").href="/ready",900)</script>')
        elif self.path=='/ready':
            self.send_response(302);self.send_header('Location','/real.bin');self.end_headers()
        elif self.path=='/real.bin' and not fail:
            self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Disposition','attachment; filename="real.bin"');self.send_header("Content-Length","65536");self.end_headers()
            self.wfile.write(b'a'*65536)
        else:self.send_error(503)
server=ThreadingHTTPServer(('127.0.0.1',18731),H)
threading.Thread(target=server.serve_forever,daemon=True).start()
p=subprocess.Popen(['verify/TestControls.exe'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
out,_=p.communicate(b'https://mocha.my/share/Test\nRETRY Falha de teste\n',timeout=16)
print(out)
assert out.count(b"WAIT HTTP 503")==2 and b"VISIBLE True True" in out and b"FILE " in out
server.shutdown()
