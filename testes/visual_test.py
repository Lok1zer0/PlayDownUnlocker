import play,webview,tempfile,sys,time
from pathlib import Path
import ctypes,win32ui,win32gui
from PIL import Image
def shoot():
 time.sleep(1.5)
 if '--queue' in sys.argv:
  play.window.evaluate_js(r"""document.getElementById('links').value='https://example.org/a\nhttps://example.org/b';document.getElementById('add').click();document.getElementById('sitesBtn').click()""")
  time.sleep(1)
  print(len(play.mgr.jobs),play.mgr.paused)
 print(play.window.evaluate_js("[document.fonts.check('700 14px Orbitron'),document.body.scrollWidth,document.querySelector('#menu').children.length]"))
 hwnd=win32gui.FindWindow(None,'PDU visual check')
 w,h=win32gui.GetWindowRect(hwnd)[2:];x,y=win32gui.GetWindowRect(hwnd)[:2];w-=x;h-=y
 dc=win32gui.GetWindowDC(hwnd)
 src=win32ui.CreateDCFromHandle(dc)
 mem=src.CreateCompatibleDC()
 bmp=win32ui.CreateBitmap();bmp.CreateCompatibleBitmap(src,w,h);mem.SelectObject(bmp)
 ctypes.windll.user32.PrintWindow(hwnd,mem.GetSafeHdc(),2)
 img=Image.frombuffer('RGB',(w,h),bmp.GetBitmapBits(True),'raw','BGRX',0,1)
 img.thumbnail((1100,840));img.save('preview.png')
 play.window.destroy()
with tempfile.TemporaryDirectory() as d:
 play.mgr=play.Manager(Path(d))
 play.window=webview.create_window('PDU visual check',Path('ui/index.html').resolve().as_uri(),width=1100,height=800,js_api=play.Api(),background_color='#080912')
 webview.start(shoot,gui='edgechromium')

