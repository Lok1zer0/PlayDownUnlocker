from engine import *
import winreg
def downloads():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
            return os.path.expandvars(winreg.QueryValueEx(key,'{374DE290-123F-4565-9164-39C4925E467B}')[0])
    except OSError:return str(Path.home()/'Downloads')
class Channel:
    """Uma verificação na aba Download."""
    def __init__(self,browser,key):
        self.browser,self.key,self.replies=browser,key,queue.Queue()
    def alive(self):return self.key in self.browser.channels
    def close(self):
        b=self.browser
        with b.lock:
            if b.channels.pop(self.key,None):
                b.send(f'END {self.key}')
                b.rest()
class Browser:
    """A janela com as abas Sites e Download. Um processo só, aberto enquanto houver uso."""
    def __init__(self,helper=None,env=None):
        self.helper=helper or Path(__file__).resolve().parent/'verify'/'VikingWindow.exe'
        self.env=env
        self.lock=threading.RLock()
        self.proc=self.last=None
        self.channels={}
        self.links=[]
        self.sites=False
        self.number=0
    def send(self,line,start=False):
        import subprocess
        with self.lock:
            if start and (not self.proc or self.proc.poll() is not None):
                self.proc=self.last=subprocess.Popen([str(self.helper)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=self.env,creationflags=subprocess.CREATE_NO_WINDOW)
                threading.Thread(target=self.read,args=(self.proc,),daemon=True).start()
            if not self.proc:return
            try:
                self.proc.stdin.write((line+'\n').encode())
                self.proc.stdin.flush()
            except OSError:
                if start:raise
    def open(self,url):
        with self.lock:
            self.send('SITE '+url,True)
            self.sites=True
    def note(self,text):
        """Mostra na aba Sites o que o aplicativo fez com o link."""
        with self.lock:
            if self.sites:self.send('NOTE '+' '.join(text.split()))
    def channel(self,url,hand=''):
        """Com hand, a janela mostra esse erro e deixa a próxima tentativa com o usuário."""
        with self.lock:
            self.number+=1
            c=Channel(self,str(self.number))
            self.send(f'HAND {c.key} {url} '+' '.join(hand.split()) if hand else f'DOWN {c.key} {url}',True)
            self.channels[c.key]=c
            return c
    def read(self,p):
        for line in p.stdout:
            kind,_,text=line.decode('utf8','replace').strip().partition(' ')
            with self.lock:
                if p is not self.proc:continue
                if kind=='S':self.site(text)
                elif kind=='D':
                    key,_,text=text.partition(' ')
                    if key in self.channels:self.channels[key].replies.put(text)
        with self.lock:
            p.stdout.close()
            if p is self.proc:
                # A janela fechou de vez: quem esperava por ela para.
                for c in self.channels.values():c.replies.put('')
                self.channels.clear()
                self.proc=None
                self.sites=False
    def site(self,text):
        if text.startswith('LINK '):
            link=text[5:]
            if link not in self.links and len(self.links)<100:self.links.append(link)
        elif text=='CLOSED':
            self.sites=False
            self.rest()
    def take(self):
        with self.lock:
            links,self.links=self.links,[]
            return links
    def rest(self):
        """Sem abas em uso, encerra o processo e libera a memória do navegador."""
        if self.proc and not self.channels and not self.sites:
            p,self.proc=self.proc,None
            try:p.stdin.close()
            except OSError:pass
    def close(self):
        import subprocess
        with self.lock:
            self.sites=False
            for c in list(self.channels.values()):c.replies.put('')
            self.channels.clear()
            self.rest()
            p=self.last
        if p:
            try:p.wait(3)
            except subprocess.TimeoutExpired:p.kill();p.wait()
browser=Browser()
def open_session(task,hand=''):
    if urlsplit(task.url).scheme!='https':raise ValueError('Use o endereço HTTPS do site.')
    task.mode='Validando o site em segundo plano…'
    task.called=False
    task.name='Aguardando '+urlsplit(task.url).hostname
    task.channel=browser.channel(task.url,hand)
    task.replies=task.channel.replies
    task.release_window=task.channel.close

def verify(task):
    replies=task.replies
    while True:
        if task.stop.is_set():raise Stop()
        try:
            target=replies.get(timeout=.2)
            if target.startswith('WAIT '):
                task.called=True
                task.mode=target[5:]+' • Use a aba Download da janela.'
                continue
            if target=='CALL':
                if not task.called:task.mode='O site precisa de você na aba Download da janela.'
                task.called=True
                continue
            # Anúncio que a janela já bloqueou. O usuário segue na página.
            if target.startswith('BLOCKED '):continue
            break
        except queue.Empty:continue
    if target=='ERROR':raise ValueError('Falha no WebView2. Tente o botão Navegador.')
    if not target:raise Stop()
    task.mode='Validação no navegador integrado'
    # O site gerou o link, mas o servidor do arquivo está cheio: o link vale, e o aplicativo insiste.
    task.overloaded=target.startswith('BUSY ')
    if task.overloaded:
        _,hops,link=target.split(' ',2)
        target=f'FILE {hops} 0 {link}'
    if target.startswith('PAUSE '):
        task.informed=True
        task.blocked_until=time.time()+min(int(target[6:]),86400)+5
        raise Limit('O site pede uma espera entre downloads.')
    if target.startswith('HTTP '):
        _,code,hops=target.split()
        task.codes.append(('navegador',int(code),int(hops)))
        if code in ('429','503','509'):raise Limit(f'HTTP {code} no navegador. Transferência interrompida. Aguarde antes de tentar novamente.')
        raise ValueError(f'HTTP {code} no navegador após {hops} redirecionamento(s). O servidor não entregou o arquivo.')
    if target.startswith('PAGE'):raise ValueError('O botão abriu outra página em vez de iniciar a transferência.')
    if target.startswith('NETWORK'):raise ValueError('Falha de rede no navegador • '+target[8:65])
    if target=='GONE':raise ValueError('O link venceu ou foi removido do site. Pegue um link novo.')
    if target=='TIMEOUT':raise ValueError('O navegador não recebeu o arquivo em 45 segundos.')
    if not target.startswith('FILE '):raise ValueError('O navegador não confirmou o arquivo.')
    _,hops,nbytes,target=target.split(' ',3)
    if not target.startswith('https://') or (landing(target) and not provider(target)):raise ValueError('Destino não confirmado.')
    task.browser_size=int(nbytes)
    task.browser_hops=int(hops)
    task.name='Arquivo confirmado pelo navegador'

    task.url=target
    task.mode='Link liberado. Conectando…'
