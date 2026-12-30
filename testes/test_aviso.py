"""Faixa de atualizacao: progresso, reinicio sozinho so com o app parado, e versao no rodape."""
import sys,tempfile,time
from pathlib import Path
import webview,play,update
problems=[];calls=[]
def check(ok,what):
 print('ok   ' if ok else 'FALHA',what,flush=True)
 if not ok:problems.append(what)
class Fake:
 state=None
 def restart(self):calls.append(1)
def run():
 js=lambda c:play.window.evaluate_js(c)
 text=lambda:js("document.getElementById('update').hidden?'':document.getElementById('update').innerText")
 def put(phase,pct=100):play.updater.state=dict(phase=phase,version='9.9.9',pct=pct);time.sleep(1.3)
 try:
  time.sleep(2)
  check('V'+update.VERSION in js("document.querySelector('footer').innerText"),'versao no rodape')
  check(text()=='','sem novidade, sem faixa')
  put('baixando',42);check('9.9.9' in text() and '42%' in text(),'mostra o progresso')
  # Usuario com links digitados: nao reinicia sozinho.
  js("document.getElementById('links').value='https://x';document.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true}))")
  put('pronta');check(not calls and 'Reiniciar agora' in text(),'em uso: so oferece o botao')
  if '--foto' in sys.argv:
   sys.path.insert(0,'testes');import blink,win32gui
   blink.picture(win32gui.FindWindow(None,'PDU aviso')).save(sys.argv[sys.argv.index('--foto')+1])
  with play.mgr.lock:play.mgr.job=dict(id='x',url='https://rootz.so/d/x',state='active')
  check(play.Api().renew() and not calls,'com download, nao reinicia')
  with play.mgr.lock:play.mgr.job=None
  put('falhou');check('9.9.9' in text() and js("!!document.querySelector('#update button')"),'falha: leva a pagina')
  js("touched=false;document.getElementById('links').value=''")
  play.window.destroy=lambda:calls.append(2)
  put('pronta');time.sleep(1);check(calls==[1,2],'parado: reinicia sozinho, uma vez '+str(calls))
 finally:type(play.window).destroy(play.window)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
 play.mgr=play.Manager(Path(d));play.updater=Fake()
 play.window=webview.create_window('PDU aviso',Path('ui/index.html').resolve().as_uri(),width=1100,height=800,js_api=play.Api(),background_color='#080912')
 webview.start(run,gui='edgechromium')
if problems:raise SystemExit('Falharam: '+', '.join(problems))
print('Aviso PASS')
