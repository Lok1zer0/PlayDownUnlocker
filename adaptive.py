"""Per-site transfer policy. Samples are actual blocks of the requested file."""
import ctypes
import queue
import socket
import statistics
import threading
import time
from collections import deque
from urllib.parse import urlsplit
import requests
from engine import BLOCK, Transfer, Stop, Limit, check

LEVELS = (1, 2, 4, 8, 16, 32, 64)
TTL = 24 * 3600
RECOVER = 64    # Good blocks in a row before trying more connections again.
RESCUE = 3      # Seconds before a connection may be judged slow.
SLOW = 3        # Times slower than its peers.
SILENT = 6      # Seconds without a single byte.
SETTLE = 3      # Warm-up after changing the number of connections.
EVAL = 6        # Length of each speed measurement.
GAIN = 1.12     # More connections must be worth it.
COOL = 60       # Wait before trying more again, doubled up to COOL_MAX.
COOL_MAX = 900
BREATH = 10     # Pause after a refused start, when the site gives no time.
# These refused 16 connections at once. They start with fewer and may try up to 16 while downloading.
START = {'1fichier.com': 1, 'vik1ngf1le.online': 8, 'vikingfile.com': 8}
CAPS = {'1fichier.com': 1, 'vik1ngf1le.online': 16, 'vikingfile.com': 16}

def site(url):
    return urlsplit(url).hostname.lower().removeprefix('www.')

# The same service under other addresses.
ALIASES = {'vik1ngf1le.online': 'vikingfile.com', 'akirabox.com': 'akirabox.to'}

def place(url):
    """The service behind an address: dn22.example.com and example.com are the same one."""
    host = site(url)
    names = host.split('.')
    if len(names) > 2 and not names[-1].isdigit():
        host = '.'.join(names[-3 if len(names[-1]) == 2 and len(names[-2]) <= 3 else -2:])
    return ALIASES.get(host, host)

class Pool:
    """Downloads running together share the connections and the memory of one."""
    def __init__(self):
        self.members = []
        self.version = 0

    def join(self, t):
        self.members = self.members+[t]
        self.version += 1

    def leave(self, t):
        self.members = [m for m in self.members if m is not t]
        self.version += 1

    def quota(self, t):
        """An equal part, or more when the others cannot use theirs."""
        others = [m.workers for m in self.members if m is not t]
        return max(LEVELS[-1]//(len(others)+1), LEVELS[-1]-sum(others))

    def turn(self, t):
        """One measurement at a time: two would be judging each other."""
        return not any(getattr(m, 'trying', False) for m in self.members if m is not t)

# Storage that limits requests gets fewer, larger ones.
BLOCKS = {'vik1ngf1le.online': 16 << 20, 'vikingfile.com': 16 << 20}
# Blocks are written in order, so a late one holds back those after it. The more of them fit in
# memory, the longer the other connections keep working. Taken from what the computer has free.
MEMORY = 320 << 20
MEMORY_MAX = 768 << 20

class MemoryStatus(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
        ('total', 'free', 'total_page', 'free_page', 'total_virtual', 'free_virtual', 'extended')]

def free_memory():
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    return status.free if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else 0

def initial(profile, host=''):
    known = profile.get('n') in LEVELS and time.time() < profile.get('until', 0)
    return min(profile['n'] if known else 16, START.get(host, LEVELS[-1]), limit(profile, host))

def limit(profile, host=''):
    """Connections the site refused to exceed, for as long as that is remembered."""
    top = CAPS.get(host, LEVELS[-1])
    return min(top, profile['cap']) if time.time() < profile.get('capped', 0) else top

class Tuner:
    """Doubles the connections while that makes the download faster."""
    def __init__(self, known):
        self.cap = self.room = LEVELS[-1]     # What the site takes and what the other downloads leave.
        self.turn = True
        self.previous = None
        self.cool = COOL
        self.next = time.monotonic() + (COOL if known else 0)
        self.restart(0)

    def restart(self, got):
        self.start = time.monotonic() + SETTLE
        self.base = got
        self.best = 0
        self.measuring = False

    def hold(self, got, cap=None):
        """After failures: what was being tried is not worth repeating soon."""
        if cap: self.cap = cap
        self.previous = None
        self.next = time.monotonic() + self.cool
        self.restart(got)

    def tick(self, n, got, left):
        """The new number of connections and why, or None."""
        now = time.monotonic()
        if now < self.start: return None
        if not self.measuring:
            self.start, self.base, self.measuring = now, got, True
            return None
        spent = now-self.start
        if spent < EVAL: return None
        rate = (got-self.base)/spent
        self.start, self.base = now, got
        if not rate: return None
        if self.previous:
            before, best = self.previous
            self.previous = None
            if rate < best*GAIN:
                self.next = now + self.cool
                self.cool = min(COOL_MAX, self.cool*2)
                self.restart(got)
                return before, 'Melhor velocidade medida'
            self.cool = COOL
        # Too close to the end, a measurement would not pay off.
        cap = min(self.cap, self.room)
        if self.turn and now >= self.next and n < cap and left > rate*(SETTLE+EVAL):
            self.previous = n, rate
            self.restart(got)
            return min(cap, n*2), 'Testando mais conexões'
        return None

class Block:
    def __init__(self, start, size):
        self.start, self.size = start, size
        self.data = bytearray()
        self.fetch = None
        self.tries = self.swaps = 0
        self.after = 0

class Fetch:
    """One request for what is missing from a block. A replaced one is ignored."""
    def __init__(self, block):
        self.block = block
        self.data = bytearray(block.data)
        self.first = len(self.data)
        self.started = self.last = time.monotonic()
        self.cancelled = False
        self.response = None

    def speed(self, now):
        return (len(self.data)-self.first)/max(now-self.started, .001)

    def cancel(self):
        self.cancelled = True
        # Shutting the socket down wakes up a thread stuck reading from it.
        raw = getattr(self.response, 'raw', None)
        for find in (lambda: raw._connection.sock, lambda: raw._fp.fp.raw._sock):
            try:
                find().shutdown(socket.SHUT_RDWR)
                return
            except (AttributeError, OSError, ValueError): continue

class AdaptiveTransfer(Transfer):
    adaptive = True

    def __init__(self, url, folder, profile, remember):
        super().__init__(url, folder, initial(profile, site(url)))
        self.remember = remember
        self.pool = None
        self.trying = False
        self.known = time.time() < profile.get('until', 0)
        self.received = 0
        self.limit = limit(profile, site(url))
        self.block = BLOCKS.get(site(url), BLOCK)
        self.budget = min(MEMORY_MAX, max(MEMORY, free_memory()//4))

    def window(self, n):
        """Blocks in progress or waiting to be written."""
        share = len(self.pool.members) if self.pool else 1
        return max(n, min(self.budget//max(1, share)//self.block, n+max(4, 2*n)))

    def select(self, n, reason, keep=True):
        self.workers = n
        self.mode = f'Auto • {n}× • {reason}'
        if keep: self.remember(n, reason)

    def simple(self, response):
        path = super().simple(response)
        self.select(1, 'Fluxo único')
        return path

    def fetch(self, job):
        block = job.block
        first, last = block.start+job.first, block.start+block.size-1
        with self.request((first, last)) as r:
            job.response = r
            check(r)
            if r.status_code != 206 or r.headers.get('Content-Range') != f'bytes {first}-{last}/{self.total}':
                raise ValueError('Trecho incorreto ou arquivo alterado. Download interrompido para evitar corrupção.')
            if self.tag and r.headers.get(self.key, self.tag) != self.tag:
                raise ValueError('O arquivo mudou no servidor.')
            for data in r.iter_content(65536):
                if self.stop.is_set(): raise Stop()
                if job.cancelled: return
                job.data.extend(data)
                job.last = time.monotonic()
                if len(job.data) > block.size: raise ValueError('Resposta maior que o trecho pedido.')
        if len(job.data) != block.size: raise requests.ConnectionError('Trecho incompleto')

    def worker(self, jobs, events):
        while (job := jobs.get()) is not None:
            error = None
            try: self.fetch(job)
            except Exception as e: error = e
            job.response = None
            events.put((job, error))

    def multi(self, f):
        jobs, events = queue.SimpleQueue(), queue.SimpleQueue()
        blocks = deque()    # In file order, from the first one not written.
        threads = busy = 0
        try:
            tuner = Tuner(self.known)
            tuner.cap = self.limit
            initial_size = pos = f.tell()
            speeds = deque(maxlen=48)
            ceiling = self.workers
            good = 0
            last_cut = 0
            pause = 0       # No new requests before this moment.
            forgiven = False
            before = 0      # Connections in use when another download took part of them.
            seen = self.pool.version if self.pool else 0
            label = self.mode = f'Auto • {self.workers}× • Baixando por partes'

            def change(n, reason, keep=True):
                nonlocal label
                self.select(n, reason, keep)
                label = self.mode

            while f.tell() < self.total:
                try: job, error = events.get(timeout=.1)
                except queue.Empty: job = error = None
                if self.stop.is_set(): raise Stop()
                now = time.monotonic()

                while job:
                    busy -= 1
                    block = job.block
                    if block.fetch is job:      # Otherwise it was replaced.
                        block.fetch = None
                        if len(job.data) > len(block.data):
                            block.data = job.data
                            block.tries = 0
                        if error is None:
                            if len(job.data)-job.first >= self.block//2: speeds.append(job.speed(now))
                            good += 1
                        elif isinstance(error, requests.RequestException):
                            good = 0
                            block.tries += 1
                            wait = self.retry_wait(error, block.tries)
                            block.after = now+wait
                            # Failures from a single burst count as one reduction.
                            if job.started >= last_cut:
                                last_cut = now
                                if tuner.previous: ceiling = tuner.previous[0]
                                else: ceiling = max(ceiling, self.workers)
                                tuner.hold(self.received, ceiling if tuner.previous else None)
                                # One connection would keep some sites in a plain stream all day.
                                n = max(1, self.workers//2)
                                change(n, 'Instabilidade • reduzindo', keep=False)
                                self.remember(max(2, n), 'Instabilidade • reduzindo')
                            self.mode = f'Conexão instável • nova tentativa em {wait} s'
                        elif not isinstance(error, Limit): raise error
                    try: job, error = events.get_nowait()
                    except queue.Empty: job = None

                if self.refusal and not (tuner.previous or forgiven or self.informed or self.busy) and self.workers > 2 and f.tell() == initial_size:
                    # Too many connections right at the start: one more try with half of them.
                    forgiven = refused = True
                    n = ceiling = self.workers//2
                    tuner.hold(self.received, n)
                    change(n, 'Limite do site', keep=False)
                    self.remember(n, 'Limite do site', n)
                    pause = now+BREATH
                    self.mode = f'O site recusou tantas conexões • continuando com {n}'
                elif self.refusal:
                    # Refused only because more connections were being tried: go back to what
                    # worked and respect the wait. Any other refusal stops the queue.
                    wait = self.blocked_until-time.time() if self.informed else BREATH
                    if not tuner.previous or forgiven or self.busy or wait > 60:
                        if tuner.previous: self.workers = tuner.previous[0]*2
                        raise Limit(self.refusal)
                    forgiven = True
                    n = ceiling = tuner.previous[0]
                    tuner.hold(self.received, n)
                    change(n, 'Limite do site', keep=False)
                    self.remember(n, 'Limite do site', n)
                    pause = now+max(1, wait)
                    self.mode = f'O site aceita até {n} conexões • continuando em {max(1, int(wait)+1)} s'
                    refused = True
                else: refused = False

                while blocks and len(blocks[0].data) == blocks[0].size:
                    f.write(blocks.popleft().data)
                    self.count = f.tell()

                if self.pool:
                    tuner.room, tuner.turn = self.pool.quota(self), self.pool.turn(self)
                live = [b for b in blocks if b.fetch]
                self.received = f.tell()-initial_size+sum(len(b.fetch.data if b.fetch else b.data) for b in blocks)
                if self.pool and self.pool.version != seen:
                    # Another download started or ended: what was being measured no longer counts.
                    seen = self.pool.version
                    if tuner.previous:
                        ceiling = tuner.previous[0]
                        tuner.previous = None
                        change(ceiling, 'Baixando por partes', keep=False)
                    tuner.restart(self.received)
                back = min(before, tuner.room, tuner.cap)
                if self.workers > tuner.room:
                    before = max(before, self.workers)
                    ceiling = tuner.room
                    tuner.previous = None
                    change(ceiling, 'Dividindo com outro download', keep=False)
                    tuner.restart(self.received)
                elif self.workers == ceiling < back:
                    ceiling = back
                    if back == before: before = 0
                    change(back, 'Baixando por partes', keep=False)
                    tuner.restart(self.received)
                elif self.workers < ceiling:
                    if good >= RECOVER:
                        good = 0
                        change(min(ceiling, self.workers*2), 'Conexão recuperada')
                    tuner.restart(self.received)
                elif now >= pause and (step := tuner.tick(self.workers, self.received, self.total-initial_size-self.received)):
                    # A trial is only remembered once it proves faster.
                    change(*step, keep=not tuner.previous)
                    ceiling = self.workers
                elif tuner.measuring and not tuner.previous and self.workers != getattr(self, 'kept', None):
                    self.kept = self.workers
                    self.remember(self.workers, 'Velocidade medida')
                self.trying = bool(tuner.previous)

                if refused:
                    # Requests already sent may still bring refusals. Wait for all of them.
                    while busy:
                        try: job, error = events.get(timeout=.1)
                        except queue.Empty:
                            if self.stop.is_set(): raise Stop()
                            continue
                        busy -= 1
                        if job.block.fetch is job:
                            job.block.fetch = None
                            if len(job.data) > len(job.block.data): job.block.data = job.data
                            if error and not isinstance(error, (Limit, requests.RequestException)): raise error
                    if self.informed and self.blocked_until-time.time() > 60: raise Limit(self.refusal)
                    self.refusal = None
                    self.informed = self.busy = False
                    self.blocked_until = 0
                    continue
                if now < pause: continue

                self.rescue(live, speeds, now)
                room = self.workers-sum(1 for b in blocks if b.fetch)
                window = self.window(self.workers)
                waiting = [b for b in blocks if not b.fetch and len(b.data) < b.size and b.after <= now]
                while room > 0:
                    if waiting: block = waiting.pop(0)
                    elif pos < self.total and len(blocks) < window:
                        block = Block(pos, min(self.block, self.total-pos))
                        pos += block.size
                        blocks.append(block)
                    else: break
                    block.fetch = Fetch(block)
                    if busy == threads:
                        threads += 1
                        threading.Thread(target=self.worker, args=(jobs, events), daemon=True).start()
                    busy += 1
                    room -= 1
                    jobs.put(block.fetch)
                self.active = sum(1 for b in blocks if b.fetch)
                self.peak = max(self.peak, self.active)
                if not any(b.after > now for b in blocks): self.mode = label
        finally:
            for block in blocks:
                if block.fetch: block.fetch.cancel()
            for _ in range(threads): jobs.put(None)
            self.active = 0
            self.trying = False

    def rescue(self, live, speeds, now):
        """Hands the rest of a block to a new connection when its own is far behind the others."""
        if len(speeds) < 4: return
        usual = statistics.median(speeds)
        slow = []
        for block in live:
            job = block.fetch
            if now-job.started < RESCUE or block.swaps >= 6: continue
            left = block.size-len(job.data)
            silent = now-job.last > SILENT
            if silent or job.speed(now) < usual/SLOW and left/max(job.speed(now), 1) > SLOW*left/usual+1:
                slow.append(block)
        if not slow or now < getattr(self, 'next_rescue', 0): return
        # A few at a time: when all are slow, the cause may be the site or the network.
        self.next_rescue = now+RESCUE/3
        for block in slow[:max(1, len(live)//4)]:
            old = block.fetch
            # A replacement that is slow as well means this is the usual speed now.
            if block.swaps: speeds.append(old.speed(now))
            block.data = bytearray(old.data)
            block.fetch = None
            block.swaps += 1
            old.cancel()
