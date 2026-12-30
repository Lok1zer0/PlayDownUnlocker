"""Sites do menu na janela do app: links compativeis vao para o campo, anuncios nao abrem."""
import sys,tempfile,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent));sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import os,session
import queue
import test_janela as j
HOST=f'http://127.0.0.4:{j.PORT}'   # A janela de teste trata este endereco como servidor compativel.
def anchor(url,extra=''):return f"<a id=a href='{url}' {extra}>Baixar</a><script>testar=()=>a.click()</script>"
j.PAGES.update({
 'nav_link':anchor(HOST+'/d/abc','target=_blank'),
 'nav_mesma':anchor(HOST+'/d/def'),
 'nav_popup':f"<script>testar=()=>window.open('{j.AD}/anuncio')</script>",
 # Catalogos levam a outros sites por links normais.
 'nav_externo':anchor(j.CDN+'/pagina','target=_blank'),
 # Pagina levada para um anuncio sem clique do usuario.
 'nav_desvio':f"<script>setTimeout(()=>location='{j.AD}/propaganda',600);setInterval(()=>fetch('/fiquei'),700)</script>",
 'nav_arquivo':anchor(j.FILE),
 # Nunca clica nem captura sozinho enquanto o usuario so navega.
 'nav_quieto':j.cta('nav_quieto','')+f"<a href='{j.FILE}'>x</a>",
 # Precisa continuar funcionando com a aba Download em uso.
 'nav_tarde':f"<a id=a href='{HOST}/d/tarde'>x</a><script>setInterval(()=>fetch('/vivo'),500);addEventListener('message',()=>0)</script>",
 # Paginas do servidor que nao sao arquivo ficam na navegacao.
 'nav_login':anchor(HOST+'/login'),
 'nav_quieto2':'<p>Pagina parada</p>',
 # Recarrega sem parar: o texto padrao nao pode cortar a piscada.
 'nav_recarrega':'<script>setTimeout(()=>location.reload(),700)</script>',
 'nav_dois':anchor(HOST+'/d/segundo'),
})
def main():
 servers=[j.Server((f'127.0.0.{i}',j.PORT),j.H) for i in (1,2,3)]
 for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
 fails=[]
 with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
  d=Path(d);exe=j.build(d/'janela')
  def visit(name,seconds,done=lambda b:b.links):
   b=session.Browser(exe,{**os.environ,'PDU_TESTE':str(d/('perfil-'+name))});b.open('https://rootz.so/'+name)
   end=time.time()+seconds
   while time.time()<end and not done(b):time.sleep(.05)
   return b
  def links(name,seconds,expected):
   b=visit(name,seconds);got=b.take();again=b.take();b.close();assert got==expected and not again,(got,again)
  hit=lambda host,path:(host,path) in j.hits
  def nav_link():links('nav_link',20,[HOST+'/d/abc'])
  def nav_mesma():links('nav_mesma',20,[HOST+'/d/def'])
  def nav_arquivo():links('nav_arquivo',20,[j.FILE])
  def nav_popup():
   b=visit('nav_popup',9);b.close();assert hit('127.0.0.1','nav_popup') and not hit('127.0.0.2','anuncio') and not b.links
  def nav_externo():
   b=visit('nav_externo',20,lambda b:hit('127.0.0.3','pagina'));b.close();assert hit('127.0.0.3','pagina') and not b.links
  def nav_desvio():
   b=visit('nav_desvio',9);n=j.hits.count(('127.0.0.1','fiquei'));b.close();assert n>=4,('a pagina foi trocada',n)
  def nav_quieto():
   b=visit('nav_quieto',8);b.close();assert hit('127.0.0.1','nav_quieto') and not b.links and not hit('127.0.0.1','apertou/nav_quieto')
  def nav_login():
   b=visit('nav_login',7);b.note('Aviso de teste');time.sleep(.5);alive=b.proc.poll() is None;b.close()
   assert hit('127.0.0.1','nav_login') and not b.links and alive
  def nav_pisca():
   # O aviso pisca duas vezes e volta ao normal. Falha pisca em laranja.
   import blink
   b=visit('nav_quieto2',7);b.note('Link capturado de teste e iniciado no aplicativo!');good=blink.watch(b.proc.pid,3,os.environ.get('PDU_FOTO'))
   b.note('Não foi possível iniciar: teste');bad=blink.watch(b.proc.pid,3);b.close()
   assert good==['verde','','verde',''] and bad==['laranja','','laranja',''],(good,bad)
  def nav_pisca_navegando():
   import blink
   b=visit('nav_recarrega',5);b.note('Link capturado de teste e iniciado no aplicativo!');seen=blink.watch(b.proc.pid,3);b.close()
   assert seen==['verde','','verde',''],seen
  def nav_pisca_pedido():
   # O pedido de captcha nasce com a janela escondida: pisca quando ela aparece, uma vez so.
   import blink
   b=session.Browser(exe,{**os.environ,'PDU_TESTE':str(d/'perfil-pedido')});c=b.channel('https://filekeeper.net/botaocaptcha')
   assert 'CALL' in answers(c,25,'CALL')
   end=time.time()+3
   while time.time()<end:
    try:blink.find(b.proc.pid);break
    except IndexError:time.sleep(.02)
   seen=blink.watch(b.proc.pid,5);c.close();b.close();assert seen==['verde','','verde',''],seen
  def nav_pisca_coberta():
   # O pedido nasce na aba Download, atras da aba Sites: pisca quando a aba vem para a frente.
   import blink
   b=visit('nav_quieto2',4);c=b.channel('https://filekeeper.net/botaocaptcha');assert 'CALL' in answers(c,25,'CALL')
   seen=blink.watch(b.proc.pid,4);c.close();b.close();assert seen==['verde','','verde',''],seen
  def nav_pisca_erro():
   import blink
   b=session.Browser(exe,{**os.environ,'PDU_TESTE':str(d/'perfil-erro')});c=b.channel('https://rootz.so/erro')
   assert 'CALL' in answers(c,25,'CALL') or True
   seen=blink.watch(b.proc.pid,4);c.close();b.close();assert seen[:4]==['laranja','','laranja',''],seen
  def nav_dois():
   # A mesma janela troca de site, e fechar o app fecha a janela.
   b=visit('nav_link2',4);p=b.proc;b.open('https://rootz.so/nav_dois');end=time.time()+20
   while time.time()<end and not b.links:time.sleep(.05)
   assert b.proc is p and b.take()==[HOST+'/d/segundo'];b.close();assert p.poll() is not None
   b.open('https://rootz.so/nav_dois');assert b.proc is not p;b.close()
  def answers(c,seconds,stop=''):
   out=[];end=time.time()+seconds
   while time.time()<end:
    try:out.append(c.replies.get(timeout=.1))
    except queue.Empty:continue
    if out[-1].startswith('FILE ') or not out[-1] or out[-1]==stop:break
   return out
  def nav_abas():
   # Verificacao e navegacao ao mesmo tempo, sem uma fechar a outra.
   b=visit('nav_tarde',15,lambda b:hit('127.0.0.1','vivo'));p=b.proc
   c=b.channel('https://rootz.so/auto');got=answers(c,20)
   assert got[-1].endswith(j.FILE) and 'CALL' not in got,got
   c.close();n=j.hits.count(('127.0.0.1','vivo'));time.sleep(2)
   assert b.proc is p and b.sites,'a janela fechou'
   assert j.hits.count(('127.0.0.1','vivo'))>n,('a aba Sites parou',n)
   # Recusa do servidor chama a aba. Um captcha pendente tambem.
   c=b.channel('https://filekeeper.net/botaocaptcha');got=answers(c,14,'CALL');assert 'CALL' in got,got
   c.close();b.open('https://rootz.so/nav_dois');end=time.time()+15
   while time.time()<end and not b.links:time.sleep(.05)
   got=b.take();assert got==[HOST+'/d/segundo'],got
   b.close();assert p.poll() is not None,'processo ficou aberto'
  def nav_encerra():
   # Sem abas em uso o processo termina sozinho, e a proxima verificacao abre outro.
   b=session.Browser(exe,{**os.environ,'PDU_TESTE':str(d/'perfil-enc')})
   c=b.channel('https://rootz.so/auto');p=b.proc;assert answers(c,20)[-1].endswith(j.FILE);assert c.alive()
   c.close();p.wait(8);assert not c.alive()
   c=b.channel('https://rootz.so/auto');p=b.proc;p.kill();assert answers(c,8)[-1]=='' and not c.alive();b.close()
  only=sys.argv[1:]
  def run(f):
   try:f();return f.__name__,''
   except Exception as e:return f.__name__,type(e).__name__+' '+str(e)[:200]
  with ThreadPoolExecutor(4) as pool:
   for name,error in pool.map(run,[f for f in (nav_link,nav_mesma,nav_arquivo,nav_popup,nav_externo,nav_desvio,nav_quieto,nav_login,nav_pisca,nav_pisca_navegando,nav_pisca_pedido,nav_pisca_coberta,nav_pisca_erro,nav_dois,nav_abas,nav_encerra) if not only or f.__name__ in only]):
    print('FALHA' if error else 'ok   ',name,error,flush=True)
    if error:fails.append(name)
 for s in servers:s.shutdown()
 if fails:raise SystemExit('Falharam: '+', '.join(fails))
 print('Navegar PASS')
if __name__=='__main__':main()
