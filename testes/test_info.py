"""Icone de informacoes ao lado do campo de links: abre, fecha e so lista sites compativeis."""
import json,sys,tempfile,time
from pathlib import Path
import webview,play,engine
problems=[]
def check(ok,what):
 print('ok   ' if ok else 'FALHA',what,flush=True)
 if not ok:problems.append(what)
def run():
 js=lambda code:play.window.evaluate_js(code)
 try:
  time.sleep(1.5)
  check(js("!!document.querySelector('#info-open')&&document.querySelector('label[for=links]').parentElement.contains(document.querySelector('#info-open'))"),'icone ao lado do campo de links')
  if problems:return
  check(js("!document.getElementById('guide').open"),'comeca fechado')
  js("document.getElementById('info-open').click()");time.sleep(.3)
  check(js("document.getElementById('guide').open"),'abre com um clique')
  hosts=json.loads(js("JSON.stringify([...document.querySelectorAll('#guide [data-host]')].map(e=>e.dataset.host))"))
  check(set(hosts)=={'fileditchfiles.st','rootz.so','filekeeper.net','datanodes.to','akirabox.to','vikingfile.com','1fichier.com','mocha.my'},'lista os sites compativeis')
  sample=lambda h:f'https://{h}/'+('?abcde12345' if h=='1fichier.com' else 'f/abc')
  check(all(engine.landing(sample(h)) for h in hosts),'o motor reconhece todos')
  akira=js("document.querySelector('#guide [data-host=\"akirabox.to\"]').textContent")
  check('não funciona' in akira and js("document.getElementById('sitesBtn').textContent.replace('⌄','').trim()") in akira,'AkiraBox: explica que e pelo navegador do app, com o nome certo do menu')
  check('Automático' in js("document.querySelector('#guide [data-host=\"1fichier.com\"]').textContent"),'1fichier marcado como automatico')
  check(not js("/datavaults|mediafire/i.test(document.getElementById('guide').textContent)"),'nao cita site fora da lista')
  check(js("(()=>{const g=document.getElementById('guide').getBoundingClientRect();return g.top>=0&&g.left>=0&&g.bottom<=innerHeight&&g.right<=innerWidth&&document.body.scrollWidth<=innerWidth})()"),'cabe na janela')
  if '--foto' in sys.argv:
   import blink,win32gui
   blink.picture(win32gui.FindWindow(None,'PDU info')).save(sys.argv[sys.argv.index('--foto')+1])
  js("document.getElementById('guide-close').click()");time.sleep(.2);check(js("!document.getElementById('guide').open"),'fecha no botao')
  js("document.getElementById('info-open').click();document.getElementById('guide').dispatchEvent(new MouseEvent('click',{bubbles:true}))");time.sleep(.2)
  check(js("!document.getElementById('guide').open"),'fecha clicando fora')
 finally:play.window.destroy()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
 play.mgr=play.Manager(Path(d))
 size=(760,620) if '--pequena' in sys.argv else (1100,800)
 play.window=webview.create_window('PDU info',Path('ui/index.html').resolve().as_uri(),width=size[0],height=size[1],js_api=play.Api(),background_color='#080912')
 webview.start(run,gui='edgechromium')
if problems:raise SystemExit('Falharam: '+', '.join(problems))
print('Info PASS')
