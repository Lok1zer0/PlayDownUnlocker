"""Observa a cor da barra de avisos da janela de um processo."""
import ctypes,threading,time,win32gui,win32process,win32ui
from PIL import Image
COLORS={'verde':(25,196,164),'laranja':(255,140,0)}
def find(pid):
 found=[]
 def each(h,_):
  if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1]==pid and win32gui.GetWindowText(h):found.append(h)
 win32gui.EnumWindows(each,None)
 return found[0]
# Uma captura por vez: o Windows reaproveita identificadores, e um teste apagaria a imagem de outro.
LOCK=threading.Lock()
def picture(h):
 with LOCK:return capture(h)
def capture(h):
 x,y,r,b=win32gui.GetWindowRect(h);w,t=r-x,b-y
 dc=win32gui.GetWindowDC(h);src=win32ui.CreateDCFromHandle(dc);mem=src.CreateCompatibleDC();bmp=win32ui.CreateBitmap()
 try:
  bmp.CreateCompatibleBitmap(src,w,t);mem.SelectObject(bmp);ctypes.windll.user32.PrintWindow(h,mem.GetSafeHdc(),2)
  return Image.frombuffer('RGB',(w,t),bmp.GetBitmapBits(True),'raw','BGRX',0,1).copy()
 finally:
  mem.DeleteDC();win32gui.DeleteObject(bmp.GetHandle());src.DeleteDC();win32gui.ReleaseDC(h,dc)
def color(im):
 # Uma linha acesa ocupa quase toda a largura.
 for y in range(0,min(220,im.height),6):
  row=[im.getpixel((x,y)) for x in range(20,im.width-20,12)]
  for name,c in COLORS.items():
   if sum(all(abs(a-b)<12 for a,b in zip(p,c)) for p in row)>.4*len(row):return name
 return ''
def watch(pid,seconds,save=None):
 h=find(pid);seen=[];end=time.time()+seconds
 while time.time()<end:
  im=picture(h);c=color(im)
  if not seen and not c:continue
  if not seen or seen[-1]!=c:
   seen.append(c)
   if save and len(seen)==1:im.crop((0,0,im.width,min(260,im.height))).save(save)
  time.sleep(.03)
 return seen
