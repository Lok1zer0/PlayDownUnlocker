from versao import VERSION
import os,sys,time,json,re,threading,hashlib,queue,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,unquote,parse_qsl,urlencode
from email.message import Message
import requests
MB=1048576
BLOCK=4*MB
class Stop(Exception):pass
class Limit(Exception):pass
class Unstable(requests.ConnectionError):pass
# Falhas passageiras. 429, 503, 509 e Retry-After continuam sem repetição automática.
TRANSIENT=(408,500,502,504,520,521,522,523,524)
WAITS=(1,2,4,8,15,30,30,30)
def attempts(e):
    if isinstance(e,Unstable):return min(5,len(WAITS))
    if 'CERTIFICATE_VERIFY' in str(e):return 0
    if isinstance(e,(requests.ConnectionError,requests.Timeout,requests.exceptions.ChunkedEncodingError)):return len(WAITS)
    return 0
def direct(url):
    p=urlsplit(url)
    if p.scheme not in ('https','http') or not p.hostname or p.username:raise ValueError('Cole um endereço HTTP ou HTTPS válido.')
    if p.hostname in ('www.dropbox.com','dropbox.com'):
        return p._replace(query=urlencode({**dict(parse_qsl(p.query)),'dl':'1'})).geturl()
    if p.hostname=='pixeldrain.com' and re.fullmatch('/u/[a-zA-Z0-9_-]+',p.path):
        return 'https://pixeldrain.com/api/file/'+p.path[3:]+'?download'
    if p.hostname=='github.com' and '/blob/' in p.path:return p._replace(path=p.path.replace('/blob/','/raw/',1)).geturl()
    if p.hostname=='drive.google.com':
        m=re.match('/file/d/([a-zA-Z0-9_-]+)',p.path)
        if m:return 'https://drive.google.com/uc?export=download&id='+m[1]
    return url
def retry_after(r):
    import email.utils,math
    v=r.headers.get("Retry-After","")
    try:return max(0,int(v))
    except ValueError:
        try:return max(0,math.ceil(email.utils.parsedate_to_datetime(v).timestamp()-time.time()))
        except (ValueError,TypeError,OverflowError):return None
class Local(ValueError):
    """Problema no computador do usuário: outro link não resolve."""
def check(r):
    if r.status_code in (429,503,509):
        msg={429:"Muitas solicitações",503:"Serviço indisponível",509:"Limite de tráfego informado pelo servidor"}[r.status_code]
        delay=retry_after(r)
        when=f"Aguarde {delay} s." if delay else "Tente mais tarde."
        raise Limit(f"HTTP {r.status_code} • {msg}. {when}")
    if r.status_code in TRANSIENT:raise Unstable(f'HTTP {r.status_code} • falha temporária do servidor. Tente de novo mais tarde.')
    if r.status_code>=400:raise ValueError('HTTP %d. Confira o acesso e a validade do link.'%r.status_code)
    if r.headers.get('Content-Encoding','identity').lower()!='identity':raise ValueError('O servidor alterou a codificação dos dados.')
    if 'html' in r.headers.get('Content-Type','').lower():raise ValueError('Recebi uma página HTML. Use o link direto do arquivo.')
class Refused(ValueError):pass    # Um aviso do servidor no lugar do arquivo.
def notice(r):
    """O texto de um aviso curto que veio no lugar do arquivo."""
    if 'html' not in r.headers.get('Content-Type','').lower():return ''
    try:text=next(r.iter_content(4096),b'').decode('utf8','replace')
    except requests.RequestException:return 'página no lugar do arquivo'
    text=' '.join(re.sub(r'(?s)<(script|style|title)\b.*?</\1>|<[^>]+>',' ',text).split())
    return text[:90] if len(text)>1 else 'página no lugar do arquivo'
def filename(r):
    msg=Message()
    msg['Content-Disposition']=r.headers.get('Content-Disposition','')
    s=msg.get_filename() or unquote(urlsplit(r.url).path.rsplit('/',1)[-1]) or 'download.bin'
    s=re.sub(r'[\x00-\x1f\\/:*?"<>|\u202a-\u202e]','_',s).strip('. ') or 'download.bin'
    if Path(s).is_reserved():s='_'+s
    return s[:170].rstrip('. ')
CLAIM=threading.Lock()
class DownloadSession(requests.Session):
    def rebuild_auth(self,prepared_request,response):
        super().rebuild_auth(prepared_request,response)
        ref=prepared_request.headers.get('Referer')
        if ref and urlsplit(response.url).netloc!=urlsplit(prepared_request.url).netloc:
            prepared_request.headers['Referer']='https://'+urlsplit(ref).netloc+'/'
class Transfer:
    def __init__(self,url,folder,workers):
        self.url=direct(url.strip())
        self.source=self.url
        self.committed=None;self.claimed=False
        self.folder=Path(folder)
        self.workers=workers
        self.stop=threading.Event()
        self.local=threading.local()
        self.sessions=[]
        self.codes=[]
        self.refusal=None
        self.blocked_until=0
        self.exhausted=False
        self.informed=False     # O site disse quanto esperar.
        self.single=alone(self.source)  # Um pedido só para o arquivo inteiro, como o navegador.
        self.busy=False         # O servidor do arquivo está sobrecarregado, sem relação com as conexões.
        self.count=self.active=self.total=self.peak=self.initial=0
        self.lock=threading.Lock()
        self.mode='Consultando servidor'
        self.name='Aguardando resposta'
    def request(self,span=None):
        if self.refusal:raise Limit(self.refusal)
        if self.stop.is_set():raise Stop()
        if not hasattr(self.local,'s'):
            s=DownloadSession()
            s.headers.update({'Accept-Encoding':'identity','User-Agent':'PlayDownUnlocker/'+VERSION})
            self.local.s=s
            self.sessions.append(s)
        h={}
        if landing(self.source) and self.url!=self.source:
            page=urlsplit(self.source)
            h["Referer"]=page._replace(query="",fragment="").geturl() if page.netloc==urlsplit(self.url).netloc else "https://"+page.netloc+"/"
        if span:
            h['Range']='bytes=%d-%s'%(span[0],'' if span[1] is None else span[1])
            if getattr(self,'tag',None):h['If-Range']=self.tag
        r=self.local.s.get(self.url,headers=h,stream=True,timeout=(10,24))
        if getattr(self,'testing',False):
            with self.lock:
                for prev in r.history:self.codes.append(('redirecionamento',prev.status_code,0))
                self.codes.append(('parte' if span else 'normal',r.status_code,len(r.history)))
        if r.status_code in (429,503,509) or (r.status_code>=400 and 'Retry-After' in r.headers):
            wait=retry_after(r)
            self.informed=self.informed or wait is not None
            with self.lock:self.blocked_until=max(self.blocked_until,time.time()+(wait if wait is not None else 60))
            self.refusal=f'HTTP {r.status_code} • sem nova tentativa automática. '+(f'Aguarde {wait} s.' if wait else 'Aguarde antes de tentar novamente.')
            try:
                if b'<Code>SlowDown</Code>' in next(r.iter_content(2048),b''):
                    self.refusal='SlowDown • o servidor pediu menos requisições. '+(f'Aguarde {wait} s.' if wait else 'Nenhum prazo informado.')
            except requests.RequestException:pass
            finally:r.close()
            self.busy=not self.informed and self.refusal.startswith('SlowDown')
            raise Limit(self.refusal)
        if getattr(self,'browser_size',0)>0 and r.status_code in (200,206):
            length=r.headers.get('Content-Length') if r.status_code==200 else r.headers.get('Content-Range','').split('/')[-1]
            if length and length.isdigit() and int(length)!=self.browser_size:
                said=notice(r)
                r.close()
                if said:raise Refused('O servidor recusou o link: '+said)
                raise ValueError('O tamanho diverge do arquivo confirmado na janela. Transferência interrompida.')
        return r
    def first(self,span):
        self.mode="Primeiro pedido ao servidor"
        self.started=time.monotonic()
        try:return self.request(span)
        except Limit:
            self.busy=self.busy or not self.informed and (self.refusal or '').startswith('HTTP 503')
            raise
    def part(self,span):
        a,b=span
        for attempt in range(1 if getattr(self,'testing',False) else 4):
            with self.lock:
                self.active+=1
                self.peak=max(self.active,self.peak)
            try:
                with self.request(span) as r:
                    check(r)
                    if r.status_code==200 and getattr(self,'testing',False):
                        raise ValueError('HTTP 200 • servidor ignorou a divisão ou o arquivo mudou. Tente baixar em modo automático.')
                    if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {a}-{b}/{self.total}':
                        raise ValueError('Trecho incorreto ou arquivo alterado. Download interrompido para evitar corrupção.')
                    if self.tag and r.headers.get(self.key,self.tag)!=self.tag:raise ValueError('O arquivo mudou no servidor.')
                    data=bytearray()
                    for buf in r.iter_content(256*1024):
                        if self.stop.is_set():raise Stop()
                        data.extend(buf)
                        if len(data)>b-a+1:raise ValueError('Resposta maior que o trecho pedido.')
                    if len(data)==b-a+1:return data
                    if getattr(self,'adaptive',False):raise requests.ConnectionError('Trecho incompleto')
            except requests.RequestException:
                if getattr(self,'adaptive',False):raise
                if attempt==3 or getattr(self,"testing",False):raise
            finally:
                with self.lock:self.active-=1
            if getattr(self,'testing',False):raise ValueError("O servidor enviou um trecho incompleto.")
            if self.stop.wait(1+attempt):raise Stop()
        raise ValueError('Recebi um trecho incompleto quatro vezes.')
    def multi(self,f):
        pos=f.tell()
        while pos<self.total:
            todo=[]
            pool=ThreadPoolExecutor(self.workers)
            try:
                while f.tell()<self.total:
                    if self.stop.is_set():raise Stop()
                    while pos<self.total and len(todo)<self.workers+2:
                        end=min(pos+BLOCK,self.total)
                        todo.append(pool.submit(self.part,(pos,end-1)))
                        pos=end
                    data=todo.pop(0).result()
                    if self.refusal:raise Limit(self.refusal)
                    if self.stop.is_set():raise Stop()
                    f.write(data)
                    self.count=f.tell()
            except Limit:
                raise
            finally:
                for job in todo:job.cancel()
                pool.shutdown(wait=True,cancel_futures=True)
    def run(self):
        fails=restarts=best=0
        try:
            while True:
                try:return self.transfer()
                except requests.RequestException as e:
                    if getattr(self,'testing',False) or self.exhausted:raise
                    self.active=0
                    if getattr(self,'tag',None):
                        # Só o avanço real renova as tentativas.
                        if self.count>best:best=self.count;fails=0
                    elif self.count:
                        restarts+=1
                        self.count=0
                        if restarts>3:raise
                    fails+=1
                    self.wait_retry(e,fails)
        finally:
            for s in self.sessions:s.close()
    def retry_wait(self,e,fails):
        if fails>attempts(e):
            self.exhausted=True
            raise e
        return WAITS[fails-1]
    def wait_retry(self,e,fails):
        if self.refusal:raise Limit(self.refusal)
        if self.stop.is_set():raise Stop()
        wait=self.retry_wait(e,fails)
        self.mode=f'Conexão instável • nova tentativa em {wait} s'
        if self.stop.wait(wait):raise Stop()
    def stream(self):
        """O primeiro pedido aceito já traz o arquivo, a partir do que está salvo."""
        meta=self.folder/('.turbo-'+hashlib.sha256(self.source.encode()).hexdigest()[:18]+'.json')
        size=0;self.tag=None
        try:
            _,total,tag=json.loads(meta.read_text('utf8'))
            have=meta.with_suffix('.part').stat().st_size
            if tag and have<total:size,self.tag=have,tag
        except (OSError,ValueError):pass
        with self.first((size,None)) as r:
            if r.status_code in (400,416):raise ValueError('Retomada recusada. O arquivo parcial foi preservado.')
            check(r)
            if r.status_code==200:return self.simple(r)
            m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('Content-Range',''))
            if r.status_code!=206 or not m or int(m[1])!=size or int(m[2])+1!=int(m[3]):raise ValueError('Resposta de intervalo inválida.')
            self.total=int(m[3])
            self.key='ETag' if r.headers.get('ETag','').startswith('"') else 'Last-Modified'
            self.tag=r.headers.get(self.key)
            self.name=filename(r)
            self.offset=size
            return self.save(True,r)
    def transfer(self):
        if self.single:return self.stream()
        if self.workers==1 and landing(self.source):
            ident=hashlib.sha256(self.source.encode()).hexdigest()[:18]
            if not (self.folder/('.turbo-'+ident+'.part')).exists():
                with self.request() as r:
                    check(r)
                    if r.status_code!=200:raise ValueError('Resposta inesperada ao iniciar a transferência.')
                    self.name=filename(r)
                    self.total=int(r.headers.get('Content-Length',0))
                    self.key='ETag' if r.headers.get('ETag','').startswith('"') else 'Last-Modified'
                    self.tag=r.headers.get(self.key) if self.total and r.headers.get('Accept-Ranges','').lower()=='bytes' else None
                    return self.save(bool(self.tag),r)
        with self.first((0,0)) as r:
            if r.status_code in (416,400):
                r.close()
                with self.request() as other:return self.simple(other)
            check(r)
            if r.status_code==200:return self.simple(r)
            m=re.fullmatch(r'bytes 0-0/(\d+)',r.headers.get('Content-Range',''))
            if not m or r.status_code!=206:raise ValueError('Resposta de intervalo inválida.')
            self.total=int(m[1])
            self.key='ETag' if r.headers.get('ETag','').startswith('"') else 'Last-Modified'
            self.tag=r.headers.get(self.key)
            self.name=filename(r)
        return self.save(True)
    def simple(self,r):
        check(r)
        if r.status_code!=200:raise ValueError('Resposta não suportada.')
        self.name=filename(r)
        self.tag=None
        self.offset=0
        self.total=int(r.headers.get('Content-Length',0))
        return self.save(False,r)
    def adopt(self,record,meta,temp):
        """Continua o parcial do mesmo arquivo obtido por outro link: nome, tamanho e identificador iguais."""
        for other in self.folder.glob('.turbo-*.json'):
            part=other.with_suffix('.part')
            try:
                if other==meta or not part.exists() or json.loads(other.read_text('utf8'))!=record:continue
                part.replace(temp)      # Falha se outro download estiver usando.
                other.replace(meta)
                return
            except (OSError,ValueError):continue
    def save(self,ranges,r=None):
        self.folder.mkdir(parents=True,exist_ok=True)
        path=self.folder/self.name
        ident=hashlib.sha256(self.source.encode()).hexdigest()[:18]
        meta=self.folder/('.turbo-'+ident+'.json')
        temp=meta.with_suffix('.part')
        record=[self.name,self.total,self.tag]
        if r is None and ranges and self.tag and self.total and not temp.exists():self.adopt(record,meta,temp)
        if temp.exists() and (not meta.exists() or json.loads(meta.read_text('utf8'))!=record):
            raise Local('Há uma parte de outra versão. Escolha outra pasta para preservar os dados.')
        if not temp.exists():
            meta.write_text(json.dumps(record),'utf8')
            temp.touch(exist_ok=False)
        with temp.open('r+b') as f:
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            size=f.seek(0,2)
            if not self.tag or not ranges:size=0
            if size>self.total or r is not None and size!=getattr(self,'offset',0):raise ValueError('Tamanho parcial inválido.')
            with CLAIM:
                # O que falta dos outros downloads já está comprometido.
                others=self.committed(self) if self.committed else 0
                if self.total-size>shutil.disk_usage(self.folder).free-others:raise Local('Espaço insuficiente na unidade'+(', contando os outros downloads em andamento.' if others else '.'))
                self.count=size;self.claimed=True
            f.seek(size)
            f.truncate()
            self.initial=self.count=size
            if ranges and self.workers==1 and landing(self.source) and r is None and size<self.total:
                self.mode='Retomando em fluxo contínuo'
                with self.request((size,self.total-1)) as remaining:
                    check(remaining)
                    if remaining.status_code!=206 or remaining.headers.get('Content-Range')!=f'bytes {size}-{self.total-1}/{self.total}':
                        raise ValueError('Retomada recusada. O arquivo parcial foi preservado.')
                    self.active=self.peak=1
                    for buf in remaining.iter_content(256*1024):
                        if self.stop.is_set():raise Stop()
                        if f.tell()+len(buf)>self.total:raise ValueError('Dados além do tamanho previsto.')
                        f.write(buf)
                        self.count=f.tell()
                    self.active=0
            elif ranges and r is None:
                self.mode='Por partes • '+('retomável' if self.tag else 'sem retomada segura')
                self.multi(f)
            else:
                self.mode='Fluxo contínuo • retomável' if ranges else 'Fluxo contínuo • reinicia ao retomar'
                self.active=self.peak=1
                for buf in r.iter_content(256*1024):
                    if self.stop.is_set():raise Stop()
                    f.write(buf)
                    self.count=f.tell()
                self.active=0
            if self.total and f.tell()!=self.total:raise ValueError('Tamanho final incorreto.')
            if not f.tell():raise ValueError('Arquivo vazio.')
            f.flush()
            os.fsync(f.fileno())
        for n in range(10000):
            dest=path if not n else path.with_name(f'{path.stem} ({n}){path.suffix}')
            try:temp.rename(dest);break
            except FileExistsError:continue
        else:raise Local('Escolha outro destino.')
        meta.unlink(missing_ok=True)
        return dest

# Não aceitam downloads simultâneos nem divisão: uma conexão, um pedido.
ALONE=("1fichier.com",)
def alone(url):return (urlsplit(url).hostname or "").removeprefix("www.") in ALONE
def provider(url):
    p=urlsplit(url)
    # No 1fichier, o arquivo é identificado pelo código depois da interrogação.
    if alone(url):return bool(re.match(r"[a-z0-9]{5,}(&|$)",p.query,re.I))
    return (p.hostname or "").removeprefix("www.") in ("akirabox.to","rootz.so","datanodes.to","fileditchfiles.st","filekeeper.net","mocha.my")
def landing(url):
    if provider(url):return True
    p=urlsplit(url)
    return p.hostname in ('vik1ngf1le.online','vikingfile.com','www.vikingfile.com') and p.path.startswith('/f/')
def compare(task):
    if landing(task.source):return compare_verified(task)
    cap=16*MB
    task.active=task.peak=1
    try:
        with task.first((0,cap-1)) as r:
            check(r)
            m=re.fullmatch(r'bytes 0-([0-9]+)/([0-9]+)',r.headers.get('Content-Range',''))
            if r.status_code==200:
                task.mode="Amostra única"
                task.total=cap
            elif r.status_code==206 and m:
                task.total=int(m[2])
                if int(m[1])+1!=min(cap,task.total):raise ValueError("A faixa recebida diverge da solicitada.")
                task.mode="Medindo 1 conexão"
            else:raise ValueError("Intervalo inválido na primeira amostra.")
            task.key='ETag' if r.headers.get('ETag','').startswith('"') else 'Last-Modified'
            task.tag=r.headers.get(task.key)
            task.name=filename(r)
            target=min(cap,task.total)
            h=hashlib.sha256()
            for data in r.iter_content(256*1024):
                if task.stop.is_set():raise Stop()
                if len(data)+task.count>target:raise ValueError("Amostra maior que a solicitada.")
                h.update(data)
                task.count+=len(data)
                if task.count==target:break
            if not task.count:raise ValueError("O servidor retornou uma amostra vazia.")
            rate=task.count/1e6/max(.001,time.monotonic()-task.started)
            if r.status_code==200:return f"1 conexão   {rate:.2f} MB/s • servidor sem divisão"
            if task.count!=target:raise ValueError("Amostra incompleta.")
            if target<524288:raise ValueError("Arquivo pequeno demais para comparar.")
    finally:task.active=0
    task.single_rate=rate
    task.count=0
    task.mode="Medindo 8 conexões"
    ranges=[(i*target//8,(i+1)*target//8-1) for i in range(8)]
    other=hashlib.sha256()
    start=time.monotonic()
    with ThreadPoolExecutor(8) as pool:
        for data in pool.map(task.part,ranges):
            task.count+=len(data)
            other.update(data)
    rate8=task.count/1e6/max(.001,time.monotonic()-start)
    if h.digest()!=other.digest():raise ValueError("As amostras não coincidem. Confira o link.")
    return f"1 conexão   {rate:.2f} MB/s     •     8 conexões   {rate8:.2f} MB/s"

def compare_verified(task):
    cap=16*MB
    task.testing=True
    task.mode="Pedido normal • sem divisão"
    task.active=task.peak=1
    start=time.monotonic()
    h=hashlib.sha256()
    try:
        with task.request() as r:
            check(r)
            if r.status_code!=200:raise ValueError(f'HTTP {r.status_code} • resposta inesperada ao pedido normal.')
            task.name=filename(r)
            task.total=int(r.headers.get('Content-Length') or 0)
            task.key='ETag' if r.headers.get('ETag','').startswith('"') else 'Last-Modified'
            task.tag=r.headers.get(task.key)
            target=min(task.total or cap,cap)
            for b in r.iter_content(256*1024):
                if task.stop.is_set():raise Stop()
                b=b[:target-task.count]
                h.update(b)
                task.count+=len(b)
                if task.count==target:break
            if not task.count or (task.total and task.count<target):
                raise ValueError("Amostra vazia ou incompleta.")
            rate=task.count/1e6/max(.001,time.monotonic()-start)
            accept=r.headers.get("Accept-Ranges","").lower()
    finally:task.active=0
    task.single_rate=rate
    if alone(task.source) or not task.total or accept=='none' or task.count<524288:
        task.single_only=True
        task.mode='O site só aceita uma conexão.' if alone(task.source) else 'Sem tamanho confirmado, sem divisão ou arquivo pequeno.'
        return f'1 conexão   {rate:.2f} MB/s • somente amostra simples'
    task.count=0
    task.mode='Oito partes • conferindo o mesmo conteúdo'
    ranges=[(i*target//8,(i+1)*target//8-1) for i in range(8)]
    start=time.monotonic()
    other=hashlib.sha256()
    with ThreadPoolExecutor(8) as pool:
        for data in pool.map(task.part,ranges):
            other.update(data)
            task.count+=len(data)
    rate8=task.count/1e6/max(.001,time.monotonic()-start)
    if other.digest()!=h.digest():raise ValueError("As amostras recebidas não coincidem.")
    return f'1 conexão   {rate:.2f} MB/s     •     8 partes   {rate8:.2f} MB/s'

