from engine import *
from adaptive import START,AdaptiveTransfer,Pool,place,site,initial,TTL
from session import browser,downloads,open_session,verify
import webview,webbrowser,win32crypt,uuid
import update
from versao import VERSION
sites={'SuperPSX':'https://www.superpsx.com','DLPS Game · PS5':'https://dlpsgame.com/category/ps5/','Loja Henrique Louro':'https://lojacanalhenriquelouro.vercel.app/','GFS · DLPS':'https://catalog.gfs-dlps.workers.dev/','PSPKG':'https://pspkg.com/'}
title='PlayDownUnlocker by Lok1zer0'
updater=update.Updater(None)
# Pausas pedidas por um site: só os itens dele esperam.
MIN_WAIT=5
MAX_WAITS=5
MAX_BACKOFF=900
# Servidor do arquivo sobrecarregado: um pedido a cada 20 s por 5 minutos, depois um por minuto, por quase uma hora.
BUSY_WAIT=20
BUSY_TRIES=60
# Links validados com antecedência. Ficam só na memória.
READY_TTL=3*3600
TURN=120       # Segundos que uma verificação espera o usuário antes de ceder a vez, se outro item pode começar.
PEEK=2
HOLD=20        # Segundos que a fila espera o primeiro item ser validado antes de adiantar outro.
MAX_TRIES=4    # Validações seguidas de um item sem avanço no download.
class Forecast:
    """Tempo restante pela velocidade média dos últimos segundos."""
    WINDOW=25
    LEAST=4
    def __init__(self):self.marks=[]
    def add(self,now,amount,left):
        if self.marks and amount<self.marks[-1][1]:self.marks=[]
        self.marks.append((now,amount))
        while len(self.marks)>2 and now-self.marks[1][0]>=self.WINDOW:self.marks.pop(0)
        start,before=self.marks[0]
        if now-start<self.LEAST or amount<=before or left<=0:return None
        return left*(now-start)/(amount-before)
class Pace:
    """Velocidade mostrada: média dos últimos segundos, para o número não pular a cada leitura."""
    WINDOW=4
    def __init__(self):self.marks=[]
    def add(self,now,amount):
        if self.marks and amount<self.marks[-1][1]:self.marks=[]
        self.marks.append((now,amount))
        while len(self.marks)>2 and now-self.marks[1][0]>=self.WINDOW:self.marks.pop(0)
        start,before=self.marks[0]
        return (amount-before)/(now-start) if now>start else 0
MOST=3          # Downloads ao mesmo tempo, no máximo. Nunca dois do mesmo site.
class Active:
    """Um download em andamento e as medidas dele."""
    def __init__(self,j,t):
        self.j=j;self.t=t
        self.last=time.monotonic()
        self.rate=0;self.pace=Pace();self.pace.add(self.last,0)
        self.forecast=Forecast();self.eta=None
    def measure(self):
        t=self.t
        amount=max(0,getattr(t,'received',0) or t.count-t.initial)
        now=time.monotonic()
        if now-self.last>=.7:
            self.rate=self.pace.add(now,amount);self.last=now
            self.eta=None if t.testing or t.stop.is_set() or not t.total else self.forecast.add(now,amount,t.total-t.initial-amount)
class Manager:
    def __init__(self,base):
        base.mkdir(parents=True,exist_ok=True)
        self.path=base/'fila.bin'
        self.lock=threading.RLock()
        self.jobs=[]
        self.profiles={}
        self.folder=downloads()
        self.running=[];self.pool=Pool();self.parallel=2
        self.alarm=None
        self.checking=self.check=None   # Item em validação e a tarefa dela.
        self.ready={}
        self.overlap=set()              # Sites validados durante um download deles mesmos.
        self.solo=set()                 # Sites em que isso derrubou o download.
        self.paused=self.closing=self.hide=False
        self.error=''
        if self.path.exists():
            try:
                data=json.loads(win32crypt.CryptUnprotectData(self.path.read_bytes(),None,None,None,1)[1])
                self.jobs=data['jobs']
                self.profiles=data.get('profiles',{})
                for host,p in self.profiles.items():
                    # Limite de versões que abriam 16 conexões de uma vez nesses sites: vale tentar aos poucos.
                    if host in START and 'cap' in p and not p.get('gradual'):del p['cap'],p['capped'];p['until']=0
                    elif host in START and p.get('reason')=='Limite do servidor' and not p.get('gradual'):p['until']=0
                    # Recusa gravada por versões que não guardavam o limite.
                    if p.get('reason')=='Limite do servidor' and 'cap' not in p:p.update(cap=p['n'],capped=p['until'])
                self.folder=data['folder']
                self.hide=bool(data.get('hide'))
                if data.get('parallel') in range(1,MOST+1):self.parallel=data['parallel']
                for j in self.jobs:
                    if j['state']=='active':j['state']='wait'
                    j.pop('resume_pending',None)
                self.paused=any(j['state']=='wait' for j in self.jobs)
            except Exception:
                self.error='Fila anterior ilegível. O arquivo original foi preservado.'
                self.path=base/('fila-'+uuid.uuid4().hex+'.bin')
    @property
    def job(self):return self.running[0].j if self.running else None
    @property
    def task(self):return self.running[0].t if self.running else None
    def runner(self,j):return next((r for r in self.running if r.j is j),None)
    def committed(self,t):
        """Espaço que os outros downloads da mesma unidade ainda vão ocupar."""
        drive=os.stat(t.folder).st_dev
        return sum(max(0,r.t.total-r.t.count) for r in list(self.running) if r.t is not t and r.t.claimed and os.stat(r.t.folder).st_dev==drive)
    def save(self):
        try:
            data=json.dumps(dict(parallel=self.parallel,jobs=self.jobs,folder=self.folder,profiles=self.profiles,hide=self.hide)).encode()
            tmp=self.path.with_suffix('.tmp')
            tmp.write_bytes(win32crypt.CryptProtectData(data,None,None,None,None,1))
            tmp.replace(self.path)
        except OSError:self.error='O Windows não conseguiu salvar a fila.'
    def add(self,links,folder,test,now):
        with self.lock:
            if not Path(folder).is_absolute():raise ValueError('Verifique a pasta.')
            if not links or len(links)>100:raise ValueError('Cole de 1 a 100 links.')
            add=[]
            for link in dict.fromkeys(links):
                if not isinstance(link,str) or any(c.isspace() for c in link) or len(link)>8192:raise ValueError('Use um link válido por linha.')
                direct(link)
                u=urlsplit(link)
                if landing(link) and u.scheme!='https':raise ValueError('Use HTTPS para páginas de compartilhamento.')
                if any(j['url']==link and j['test']==test and j['state'] in ('wait','active','paused') for j in self.jobs):continue
                name=unquote(u.path.rsplit('/',1)[-1])[:130] or u.hostname
                if landing(link):name=u.hostname+' / '+(name if not u.query else 'arquivo')
                add.append(dict(id=uuid.uuid4().hex,url=link,folder=folder,n=initial(self.profiles.get(site(link),{}),site(link)),test=test,name=name,state='wait',note='',count=0,total=0))
            if not add:raise ValueError('O link já está na fila.')
            idle=not self.running and not any(j['state']=='wait' for j in self.jobs)
            self.jobs+=add
            self.folder=folder
            if now and not self.running:self.paused=False
            if not now and idle:self.paused=True
            self.save()
            self.next()
    def make_task(self,j):
        host=site(j['url'])
        def remember(n,reason,cap=None):
            with self.lock:
                # Medida com outro download junto não diz do que o site é capaz.
                if not cap and len(self.running)>1:return
                old=self.profiles.get(host,{})
                p=self.profiles[host]=dict(n=n,until=time.time()+TTL,reason=reason)
                if cap:p.update(cap=cap,capped=p['until'],gradual=True)
                elif old.get('capped',0)>time.time():p.update(cap=old['cap'],capped=old['capped'],gradual=old.get('gradual',False))
                self.save()
        if j['test']:return Transfer(j['url'],j['folder'],1)
        t=AdaptiveTransfer(j['url'],j['folder'],self.profiles.get(host,{}),remember)
        t.single=t.single or bool(j.get('stream'))
        return t
    def prepared(self,j):
        if not landing(j['url']):return True
        link=self.ready.get(j['id'])
        return bool(link) and time.time()-link['when']<READY_TTL
    def next(self):
        if self.alarm:self.alarm.cancel();self.alarm=None
        if self.paused or self.closing:return
        self.validate()
        while True:
            j,wakes=self.choose()
            if not j:break
            self.begin(j)
        if look:=self.patience():wakes.append(look)
        if wakes:
            self.alarm=threading.Timer(max(.05,min(wakes)-time.time()+.05),self.wake)
            self.alarm.daemon=True
            self.alarm.start()
        self.validate()
    def choose(self):
        """O próximo item que pode começar já, e quando vale olhar de novo."""
        waiting=[x for x in self.jobs if x['state']=='wait']
        wakes=[self.blocked(x) for x in waiting if self.blocked(x)]
        # O diagnóstico mede sozinho.
        if len(self.running)>=self.parallel or any(r.t.testing for r in self.running):return None,wakes
        busy={place(r.j['url']) for r in self.running}
        usable=[x for x in waiting if not self.blocked(x) and place(x['url']) not in busy]
        j=next((x for x in usable if self.prepared(x)),None)
        if j and self.checking and self.checking in usable and usable.index(self.checking)<usable.index(j) and not self.check.called and not self.checking.get('aside'):
            # A validação costuma levar segundos: respeita a ordem da lista.
            end=self.check.began+HOLD
            if time.time()<end:j=None;wakes.append(end)
        if j and j['test'] and self.running:j=None
        return j,wakes
    def begin(self,j):
        j.update(state='active',note='')
        t=self.make_task(j)
        t.testing=j['test']
        t.committed=self.committed
        if landing(j['url']):
            link=self.ready[j['id']]
            t.url,t.browser_size,t.browser_hops=link['url'],link['size'],link['hops']
        self.overlap.discard(site(j['url']))
        self.running.append(Active(j,t))
        self.pool.join(t)
        if not t.testing:t.pool=self.pool;t.workers=min(t.workers,self.pool.quota(t))
        self.save()
        threading.Thread(target=self.run,args=(j,t),daemon=True).start()
    def validate(self):
        """Verifica, um por vez, os links que ainda dependem da janela do site."""
        if self.checking:return
        todo=self.unverified()
        if not todo:return
        # Quem já precisou do usuário fica por último, para não segurar os demais. Antes de todos, quem pode começar já.
        j=min(todo,key=lambda x:(bool(x.get('hand') or x.get('aside')),not self.startable(x)))
        t=self.check=self.make_task(j)
        t.testing=j['test'];t.called=t.quiet=False;t.began=time.time();t.since=0
        self.checking=j
        threading.Thread(target=self.examine,args=(j,t),daemon=True).start()
    def startable(self,j):
        """Há vaga, e nenhum download do mesmo site. Sem vaga, vale a ordem da lista."""
        # Um link já validado vai começar em seguida.
        soon=[x for x in self.jobs if x is not j and x['state']=='wait' and self.prepared(x) and not self.blocked(x)]
        return len(self.running)>=self.parallel or place(j['url']) not in {place(x['url']) for x in [r.j for r in self.running]+soon}
    def patience(self):
        """Uma verificação que ninguém atende cede a vez, uma vez só, a um item que poderia começar."""
        j,t=self.checking,self.check
        if not j or t.quiet or j.get('aside') or len(self.running)>=self.parallel:return
        if not any(x is not j and self.startable(x) for x in self.unverified()):return
        now=time.time()
        if t.called and not t.since:t.since=now
        if t.since and now>=t.since+TURN:
            j['aside']=True
            self.hush()
            return
        return t.since+TURN if t.since else now+PEEK
    def unverified(self):
        busy={site(r.j['url']) for r in self.running}
        return [x for x in self.jobs if x['state']=='wait' and not self.blocked(x) and not self.prepared(x) and not (site(x['url']) in busy and (site(x['url']) in self.solo or alone(x['url'])))]
    def examine(self,j,t):
        link=None;state='error';note=''
        try:
            open_session(t,j.get('hand',''))
            verify(t)
            link=dict(url=t.url,size=t.browser_size,hops=t.browser_hops,when=time.time())
        except Stop:state='paused';note='Validação cancelada. Clique em Retomar para tentar de novo.'
        except Limit as e:note=str(e);state='busy'
        except Exception as e:note=str(e)[:165] or type(e).__name__
        finally:
            try:
                if hasattr(t,'release_window'):t.release_window()
            except OSError:pass
            with self.lock:
                self.checking=self.check=None
                if j in self.jobs and not t.quiet:
                    j.pop('aside',None)
                    if link:
                        self.ready[j['id']]=link
                        if getattr(t,'overloaded',False):j['stream']=True
                        if any(site(r.j['url'])==site(j['url']) for r in self.running):self.overlap.add(site(j['url']))
                    elif state=='busy' and getattr(t,'informed',False) and t.blocked_until>time.time():
                        j.update(state='wait',note=note)
                        self.profiles.setdefault(site(j['url']),dict(n=16,until=0))['blocked']=t.blocked_until
                    elif state=='busy':self.later(j,note)
                    else:j.update(state=state,note=note)
                    self.save()
                self.next()
    def hush(self):
        """Interrompe a validação sem marcar o item como cancelado."""
        if self.check:self.check.quiet=True;self.check.stop.set()
    def again(self,j,t,e):
        """O link validado não serviu: decide se vale obter outro."""
        link=self.ready.pop(j['id'],None)
        # Recusado logo depois de liberado: outro captcha daria no mesmo.
        if isinstance(e,Refused) and link and time.time()-link['when']<60:
            j.pop('tries',None);j.pop('hand',None)
            return False
        host=site(j['url'])
        moved=t.count-t.initial>=4*MB
        if host in self.overlap:self.solo.add(host)
        j['tries']=1 if moved else j.get('tries',0)+1
        if t.testing or j['tries']>=MAX_TRIES:
            j.pop('tries');j.pop('hand',None)
            return False
        # A primeira vez pode ser só um link vencido. Depois disso, o usuário precisa ver.
        if j['tries']>1:j['hand']='Falha de rede' if isinstance(e,requests.RequestException) and not isinstance(e,Unstable) else str(e)[:100]
        return True
    def later(self,j,note):
        """O servidor do arquivo está sobrecarregado: tenta de novo em breve, sem culpar as conexões."""
        j['busy']=j.get('busy',0)+1
        j['stream']=True    # Muitos pedidos pequenos não passam; um só para o arquivo todo, sim.
        if j['busy']>BUSY_TRIES:
            j.pop('busy')
            j.update(state='error',note='O servidor do arquivo continua sobrecarregado. Tente mais tarde ou use outro servidor.')
            return
        j.update(state='wait',note=note)
        self.profiles.setdefault(site(j['url']),dict(n=16,until=0))['blocked']=time.time()+BUSY_WAIT*(1 if j['busy']<=15 else 3)
    def blocked(self,j):
        end=self.profiles.get(site(j['url']),{}).get('blocked',0)
        return end if end>time.time() else 0
    def wake(self):
        with self.lock:self.next()
    def run(self,j,t):
        state='error';note='Transferência interrompida'
        failure=None
        try:
            if t.testing:note=compare(t)
            else:
                path=t.run()
                j['name']=path.name
                note='Salvo em '+str(path.parent)
            state='done'
        except Limit as e:
            t.refusal=note=str(e)
        except Stop:state='paused';note='Pausado. A retomada depende do servidor.'
        except Unstable as e:failure=e;note=str(e)
        except requests.RequestException as e:failure=e;note='Falha de rede • '+type(e).__name__
        except (Local,OSError) as e:note=str(e)[:165]
        except Exception as e:failure=e;note=str(e)[:165]
        if failure and t.refusal:note=t.refusal;failure=None
        for s in t.sessions:s.close()
        if t.testing:
            try:(self.path.parent/'ultimo-teste.json').write_text(json.dumps(dict(version=VERSION,time=time.strftime('%Y-%m-%d %H:%M:%S'),phase=t.mode,requests=t.codes,received=t.count,rate=getattr(t,'single_rate',None))),'utf8')
            except OSError:pass
        with self.lock:
            if j.pop('resume_pending',False) and state=='paused':state='wait';note='Na fila para retomar'
            if failure and landing(j['url']) and self.again(j,t,failure):state='wait';note='O link venceu. Buscando outro.'
            if state=='done':
                self.ready.pop(j['id'],None)
                j.pop('tries',None);j.pop('hand',None);j.pop('stream',None)
            if t.count-j.get('mark',0)>=4*MB or state=='done':j['waits']=0;j.pop('busy',None)
            busy=t.busy and state=='error' and not j['test']
            j['mark']=t.count
            if t.refusal and state=='error' and not busy:
                j['waits']=j.get('waits',0)+1
                if j['waits']>MAX_WAITS:note='O site continua recusando. '+note;j['waits']=0
                elif not j['test']:state='wait'
            j.update(state=state,note=note,count=t.count,total=t.total)
            j['n']=1 if t.single else t.workers
            j['peak']=t.peak
            if busy:self.later(j,note)
            elif t.refusal:
                host=site(j['url'])
                n=initial(self.profiles.get(host,{}),host) if j['test'] else t.workers
                # Recusas seguidas sem avanço esperam cada vez mais, mesmo com prazo curto do site.
                back=0 if j.get('waits',0)<2 else min(MAX_BACKOFF,MIN_WAIT*6*2**j['waits'])
                end=max(t.blocked_until or time.time()+60,time.time()+max(MIN_WAIT,back))
                n=max(min(2,n),n//2)
                old=self.profiles.get(host,{})
                p=self.profiles[host]=dict(n=n,until=time.time()+TTL,blocked=end,reason='Limite do servidor')
                # 429 com o download andando indica conexões demais. Repetido sem avanço, a causa é outra.
                if '429' in t.refusal and j.get('waits',0)<2:p.update(cap=n,capped=p['until'],gradual=True)
                elif old.get('capped',0)>time.time():p.update(cap=old['cap'],capped=old['capped'],gradual=old.get('gradual',False))
            self.running=[r for r in self.running if r.t is not t]
            self.pool.leave(t)
            self.save()
            self.next()
    def action(self,action,key):
        with self.lock:
            if action=='start':self.paused=False
            elif action=='pause':
                self.paused=True
                self.hush()
                for r in self.running:
                    r.j['resume_pending']=True
                    r.t.stop.set()
            elif action=='parallel':
                if key in [str(n) for n in range(1,MOST+1)]:self.parallel=int(key)
            elif action=='hide':self.hide=not self.hide
            elif action=='clean':self.jobs=[j for j in self.jobs if j['state']!='done']
            else:
                j=next((x for x in self.jobs if x['id']==key),None)
                if not j:return
                if action=='folder':
                    if Path(j['folder']).is_dir():os.startfile(j['folder'])
                    return
                if r:=self.runner(j):
                    if action=='skip':r.t.stop.set()
                    return
                if action=='remove':
                    self.jobs.remove(j)
                    self.ready.pop(j['id'],None)
                    if j is self.checking:self.hush()
                elif action=='retry':
                    j.update(state='wait',note='',waits=0)
                    j.pop('tries',None);j.pop('hand',None)
                    self.paused=False
                elif action in ['up','down']:
                    step=1 if action=='down' else -1
                    a=self.jobs.index(j);b=a+step
                    # Itens em andamento ou ocultos na tela não contam como vizinhos.
                    while 0<=b<len(self.jobs) and (self.runner(self.jobs[b]) or self.hide and self.jobs[b]['state']=='done'):b+=step
                    if 0<=b<len(self.jobs):self.jobs[a],self.jobs[b]=self.jobs[b],self.jobs[a]
            self.save()
            self.next()
    def snapshot(self):
        with self.lock:
            rows=[]
            # Com vaga livre, quem espera é por causa de outro download do mesmo site.
            busy={place(r.j['url']) for r in self.running} if len(self.running)<self.parallel else ()
            for j in self.jobs:
                d={k:v for k,v in j.items() if k not in('url','hand')}
                d['host']=urlsplit(j['url']).hostname
                if j['state']=='wait':
                    d['n']=initial(self.profiles.get(site(j['url']),{}),site(j['url']))
                    end=self.blocked(j)
                    if end:
                        at=time.localtime(end+1)
                        d['blocked']=time.strftime('%H:%M' if at[:3]==time.localtime()[:3] else '%d/%m %H:%M',at)
                        d['until']=end
                        d['note']=('O servidor do arquivo está sobrecarregado • nova tentativa às ' if j.get('busy') else 'O site pediu uma pausa • continua às ')+d['blocked']
                    elif j is self.checking:
                        d['check']='user' if self.check.called else 'auto'
                        d['note']=self.check.mode
                    elif landing(j['url']) and self.prepared(j):d['ready']=True;d['note']='Link validado • pronto para baixar'
                    elif j.get('waits'):d['note']=''
                    if not end and j is not self.checking and place(j['url']) in busy:
                        d['note']='Link validado • pronto, espera o outro download deste site' if d.get('ready') else 'Espera terminar o outro download deste site'
                if r:=self.runner(j):
                    t=r.t;r.measure()
                    d.update(state='active',n=t.workers,note='Pausando…' if t.stop.is_set() else t.mode,count=t.count,total=min(t.total,16*MB) if t.testing else t.total,rate=r.rate,active=t.active,eta=r.eta)
                    if t.name!='Aguardando resposta':d['name']=t.name
                rows.append(d)
            return dict(rows=rows,parallel=self.parallel,paused=self.paused,hide=self.hide,folder=self.folder,sites=list(sites),error=self.error)
    def shutdown(self):
        with self.lock:
            self.closing=True
            if self.alarm:self.alarm.cancel()
            self.hush()
            for r in self.running:r.j['resume_pending']=True;r.t.stop.set()
            self.save()
        for i in range(40):
            if not self.running and not self.checking:break
            time.sleep(.05)
class Api:
    def state(self):return dict(mgr.snapshot(),found=browser.take(),update=updater.state,version=VERSION,fresh='--depois' in sys.argv)
    def renew(self):
        """Reinicia na versão nova, que já está no lugar. Nunca interrompe um download."""
        with mgr.lock:
            if mgr.running or mgr.checking:return 'Há um download em andamento. A versão nova entra quando você fechar e abrir o app.'
        mgr.shutdown();browser.close();updater.restart();window.destroy()
    def news(self):webbrowser.open(update.PAGE)
    def enqueue(self,links,folder,test,now):
        try:mgr.add(links,folder,test,now)
        except (ValueError,OSError) as e:return str(e)
    def capture(self,links,folder):
        """Links clicados na aba Sites: iniciam sozinhos. Devolve o erro, se houver."""
        error=''
        for link in links:
            with mgr.lock:
                before=bool(mgr.running or mgr.checking)
                known=any(j['url']==link and not j['test'] and j['state'] in ('wait','active','paused') for j in mgr.jobs)
                error=self.enqueue([link],folder,False,True) or ''
            host=urlsplit(link).hostname
            if known:error='';said=f'Esse link de {host} já está na fila do aplicativo.'
            elif error:said='Não foi possível iniciar: '+error
            elif before:said=f'Link capturado de {host}! Entrou na fila e começa sozinho.'
            else:said=f'Link capturado de {host} e iniciado no aplicativo!'
            browser.note(said)
            if error:break
        return error
    def act(self,action,key):mgr.action(action,key)
    def pick(self):
        picked=window.create_file_dialog(webview.FileDialog.FOLDER,directory=mgr.folder)
        if picked:
            with mgr.lock:mgr.folder=picked[0];mgr.save()
        return picked[0] if picked else ''
    def reveal(self):
        if Path(mgr.folder).is_dir():os.startfile(mgr.folder)
    def visit(self,name):
        if name not in sites:return
        try:browser.open(sites[name])
        except OSError:webbrowser.open(sites[name])
    def browse(self,url):
        if landing(url) and url.startswith('https://'):webbrowser.open(url)
    def paste(self):
        import win32clipboard as c
        c.OpenClipboard()
        try:return c.GetClipboardData(c.CF_UNICODETEXT) if c.IsClipboardFormatAvailable(c.CF_UNICODETEXT) else ''
        finally:c.CloseClipboard()
if __name__=='__main__':
    import ctypes
    if '--conferir' in sys.argv:
        # Chamado pela versão anterior antes da troca: tudo abriu e os arquivos estão aqui?
        here=Path(__file__).resolve().parent
        sys.exit(0 if sys.argv[-1]==VERSION and (here/'ui'/'index.html').is_file() and browser.helper.is_file() else 3)
    if '--depois' in sys.argv:update.wait_for(int(sys.argv[sys.argv.index('--depois')+1]))
    # Nome antigo mantido: a versão anterior e esta usam a mesma fila.
    handle=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\PlayDownloadUnlocker2')
    if ctypes.windll.kernel32.GetLastError()==183:
        hwnd=ctypes.windll.user32.FindWindowW(None,title)
        if hwnd:ctypes.windll.user32.ShowWindow(hwnd,9);ctypes.windll.user32.SetForegroundWindow(hwnd)
        sys.exit()
    mgr=Manager(Path(os.environ['LOCALAPPDATA'])/'TurboPC')
    updater=update.Updater(update.program());updater.start()
    window=webview.create_window(title,(Path(__file__).parent/'ui'/'index.html').resolve().as_uri(),js_api=Api(),width=1100,height=800,min_size=(850,610),background_color='#080912',text_select=True)
    window.events.closing+=mgr.shutdown
    window.events.closing+=browser.close
    def checkui():
        time.sleep(2)
        print(window.evaluate_js('document.body.innerText.slice(0,500)'))
        window.destroy()
    webview.start(checkui if '--test-ui' in sys.argv else None,gui='edgechromium',icon=str(Path(__file__).resolve().parent/'ui'/'play.ico'))




