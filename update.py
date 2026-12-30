"""Atualização pelo GitHub: procura ao abrir, baixa, confere e troca o executável."""
import hashlib,os,re,subprocess,sys,threading,time
from pathlib import Path
import requests
from versao import VERSION,REPO
API=f'https://api.github.com/repos/{REPO}/releases/latest'
FILES=f'https://github.com/{REPO}/releases/download/'
PAGE=f'https://github.com/{REPO}/releases/latest'
ASSET='PlayDownUnlocker.exe'
LIMIT=300<<20
def parts(v):
    m=re.fullmatch(r'v?(\d+)\.(\d+)(?:\.(\d+))?',v or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None
def newer(a,b):
    a,b=parts(a),parts(b)
    return bool(a and b and a>b)
def get(url,**k):return requests.get(url,headers={'User-Agent':'PlayDownUnlocker/'+VERSION},timeout=(5,20),**k)
def latest():
    """A versão publicada, se for mais nova e tiver como ser conferida."""
    try:
        with get(API) as r:
            if r.status_code!=200:return None
            data=r.json()
        if data.get('draft') or data.get('prerelease') or not newer(data['tag_name'],VERSION):return None
        for a in data['assets']:
            if a.get('name')!=ASSET:continue
            digest=re.fullmatch(r'sha256:([0-9a-f]{64})',a.get('digest') or '')
            if digest and 0<a['size']<=LIMIT and a['browser_download_url'].startswith(FILES):
                return dict(version=data['tag_name'].removeprefix('v'),url=a['browser_download_url'],size=a['size'],sha=digest[1])
    except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError):pass
    return None
def fetch(info,target,progress):
    """Só deixa o arquivo na pasta se tamanho e SHA-256 forem os publicados."""
    sha=hashlib.sha256();got=0
    try:
        with get(info['url'],stream=True) as r,open(target,'wb') as f:
            r.raise_for_status()
            for data in r.iter_content(1<<18):
                got+=len(data)
                if got>info['size']:break
                sha.update(data);f.write(data);progress(100*got//info['size'])
        if got!=info['size'] or sha.hexdigest()!=info['sha']:raise ValueError('O arquivo baixado não confere com o publicado.')
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise
def aside(exe):return exe.with_name(exe.stem+'.antiga.exe')
def swap(exe,new):
    """O Windows deixa renomear um programa aberto. Se algo falhar, o atual volta ao lugar."""
    old=aside(exe)
    os.replace(exe,old)
    try:os.replace(new,exe)
    except OSError:
        os.replace(old,exe)
        raise
def clean(exe):
    # A versão anterior ainda pode estar terminando de fechar.
    for i in range(20):
        try:aside(exe).unlink(missing_ok=True);return
        except OSError:time.sleep(1)
def environment():
    # Sem isto, o executável novo usaria a pasta temporária do antigo.
    return {**os.environ,'PYINSTALLER_RESET_ENVIRONMENT':'1'}
def program():return Path(sys.executable) if getattr(sys,'frozen',False) else None
class Updater:
    def __init__(self,exe):
        self.exe=exe
        self.state=None     # phase: baixando, pronta ou falhou.
    def start(self):
        if self.exe:threading.Thread(target=self.run,daemon=True).start()
    def proves(self,path,version):
        """O programa baixado abre neste computador e é mesmo a versão anunciada?"""
        try:return subprocess.run([str(path),'--conferir',version],env=environment(),timeout=90).returncode==0
        except (OSError,subprocess.SubprocessError):return False
    def run(self):
        if not self.exe:return
        clean(self.exe)
        info=latest()
        if not info:return
        version=info['version'];new=self.exe.with_name(self.exe.stem+'.nova.exe')
        def progress(pct):self.state=dict(phase='baixando',version=version,pct=pct)
        try:
            progress(0)
            fetch(info,new,progress)
            if not self.proves(new,version):raise ValueError('A versão nova não abriu.')
            swap(self.exe,new)
            self.state=dict(phase='pronta',version=version,pct=100)
        except (requests.RequestException,OSError,ValueError):
            self.state=dict(phase='falhou',version=version,pct=0)
        finally:
            try:new.unlink(missing_ok=True)
            except OSError:pass
    def restart(self):
        subprocess.Popen([str(self.exe),'--depois',str(os.getpid())],env=environment())
def wait_for(pid):
    """Espera o programa anterior fechar, pois só uma cópia pode ficar aberta."""
    import ctypes
    k=ctypes.windll.kernel32;k.OpenProcess.restype=ctypes.c_void_p
    handle=k.OpenProcess(0x100000,False,pid)
    if handle:
        k.WaitForSingleObject(ctypes.c_void_p(handle),30000)
        k.CloseHandle(ctypes.c_void_p(handle))
