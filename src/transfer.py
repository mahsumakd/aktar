"""Local, authenticated, bounded HTTP file transfer. No third-party Python packages."""
import hmac, http.cookies, ipaddress, json, os, secrets, shutil, stat, tempfile, threading, time, unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote
from collections import deque, OrderedDict

MAX_FILE = 1024**3
MAX_PENDING = 2*1024**3
MAX_COUNT = 60
CHUNK = 256*1024

def filename(value):
    value = unicodedata.normalize('NFC', str(value)).replace('\\', '/').split('/')[-1]
    value = ''.join(c for c in value if unicodedata.category(c)[0] != 'C').strip().strip('.')
    if not value or value in ('.', '..'): value = 'dosya'
    # Limit bytes, not only characters (Linux filenames have a 255-byte limit).
    value = value.encode('utf-8')[:190].decode('utf-8',errors='ignore')
    return value or 'dosya'

def local_ip(value):
    ip = ipaddress.IPv4Address(value)
    return any(ip in ipaddress.IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','127.0.0.0/8'))

class Transfer:
    def __init__(self, directory, ip, port=0, lifetime=3600):
        if not local_ip(ip): raise ValueError('Yalnızca özel yerel IPv4 adresleri kullanılabilir.')
        self.directory = Path(directory).resolve()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.staging = Path(tempfile.mkdtemp(prefix='.aktar-', dir=self.directory))
        self.ip = ip
        self.token = secrets.token_urlsafe(24)
        self.pin = f'{secrets.randbelow(1000000):06d}'
        self.expires = time.monotonic()+lifetime
        self.lock = threading.RLock()
        self.pending = {}
        self.outgoing = {}
        self.received = deque(maxlen=100)
        self.cookies = set()
        self.receipts = {}
        self.attempts = deque()
        self.reserved = 0
        self.inflight = 0
        self.total_received = 0
        self.progress = {}
        self.closed = False
        self.srv = None
        try:
            self.srv = Server((ip, port), Handler)
            self.srv.app = self
        except Exception:
            shutil.rmtree(self.staging, ignore_errors=True)
            raise
        self.thread = threading.Thread(target=self.srv.serve_forever, args=(0.1,), daemon=True)
        self.thread.start()

    @property
    def url(self): return f'http://{self.ip}:{self.srv.server_port}/{self.token}/'

    def authenticate(self, pin):
        with self.lock:
            now = time.monotonic()
            while self.attempts and now-self.attempts[0]>60: self.attempts.popleft()
            if len(self.attempts)>=8 or len(self.cookies)>=40: return None
            if not isinstance(pin, str) or not pin.isascii() or not hmac.compare_digest(pin, self.pin):
                self.attempts.append(now); return None
            c=secrets.token_urlsafe(32)
            self.cookies.add(c)
            self.receipts[c] = OrderedDict()
            return c

    def record(self, client, key, name):
        with self.lock:
            if client not in self.receipts: return
            log=self.receipts[client]
            log[key]={'id':key, 'name':name, 'state':'pending'}
            finished=[k for k,r in log.items() if r['state']!='pending']
            for k in finished[:-50]: del log[k]

    def decide(self,key,state):
        for log in self.receipts.values():
            if key in log:
                log[key]['state']=state
                break

    def snapshot(self):
        with self.lock:
            return (list(self.pending.items()),list(self.outgoing.items()),list(self.received),dict(self.progress))

    def share(self, path):
        p=Path(path).resolve(strict=True)
        st=p.stat()
        if not stat.S_ISREG(st.st_mode): raise ValueError('Yalnızca normal dosyalar seçilebilir.')
        with self.lock:
            if self.closed or len(self.outgoing)>=MAX_COUNT: raise ValueError('Oturum kapalı veya dosya sınırı dolu.')
            key=secrets.token_urlsafe(18)
            self.outgoing[key]=(p,filename(p.name),st.st_size,st.st_dev,st.st_ino,st.st_mtime_ns)
        return key

    def unshare(self, key):
        with self.lock: self.outgoing.pop(key,None)

    def reserve(self, size):
        with self.lock:
            if self.closed or size<0 or size>MAX_FILE or len(self.pending)+self.inflight>=MAX_COUNT or self.reserved+size>MAX_PENDING: return False
            if shutil.disk_usage(self.directory).free < size+32*1024**2: return False
            self.reserved+=size; self.inflight+=1
            return True

    def finish_upload(self, key, name, size, path, success, client=None):
        with self.lock:
            self.inflight-=1
            self.progress.pop(key,None)
            if success and not self.closed:
                self.pending[key]=(name,size,path)
                self.record(client,key,name)
                return True
            self.reserved-=size
        path.unlink(missing_ok=True)
        return False

    def accept(self,key):
        with self.lock:
            name,size,p=self.pending[key]
            stem,suffix=os.path.splitext(name)
            for i in range(10000):
                target=self.directory/(name if i==0 else f'{stem} ({i}){suffix}')
                try:
                    os.link(p,target,follow_symlinks=False)
                    break
                except FileExistsError: continue
            else: raise OSError('Benzersiz dosya adı bulunamadı.')
            p.unlink()
            del self.pending[key]; self.reserved-=size
            self.decide(key,"accepted")
            self.received.appendleft((target,size))
            self.total_received+=size
            return target

    def reject(self,key):
        with self.lock:
            _,size,p=self.pending[key]
            p.unlink(missing_ok=True)
            self.pending.pop(key)
            self.reserved-=size
            self.decide(key,"rejected")

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed=True; self.cookies.clear(); self.receipts.clear()
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.staging,ignore_errors=True)

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    request_queue_size=16
    def __init__(self,*args):
        self.slots=threading.BoundedSemaphore(12)
        super().__init__(*args)
    def process_request(self,request,client_address):
        if not self.slots.acquire(False):
            request.close();return
        try: super().process_request(request,client_address)
        except Exception:
            self.slots.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.slots.release()

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    server_version='Aktar'
    sys_version=''
    def setup(self):
        self.request.settimeout(30)
        super().setup()
    def log_message(self,*args): pass
    @property
    def a(self):return self.server.app
    def route(self):
        if self.a.closed or time.monotonic()>=self.a.expires:
            self.reply(410,{'error':'Oturum kapandı.'});return None
        if self.headers.get('Host') != f'{self.a.ip}:{self.server.server_port}':
            self.reply(403,{'error':'Geçersiz adres.'});return None
        path=urlsplit(self.path).path
        prefix='/'+self.a.token+'/'
        if not path.startswith(prefix):
            self.reply(404,{'error':'Bağlantı bulunamadı.'});return None
        return path[len(prefix):]
    def authenticated(self):
        try:
            cookies=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
            key=cookies['aktar'].value
            with self.a.lock:
                self.client_token=key
                return key in self.a.cookies
        except (KeyError,http.cookies.CookieError):return False
    def headers_common(self):
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    def response(self,code,body,ctype,extra=()):
        self.send_response(code);self.headers_common()
        self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)))
        for k,v in extra:self.send_header(k,v)
        self.end_headers()
        try:self.wfile.write(body)
        except OSError:pass
    def reply(self,code,obj,extra=()):
        self.response(code,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8',extra)
    def do_GET(self):
        route=self.route()
        if route is None:return
        if route in ('','web.js','web.css'):
            fn={'':'web.html','web.js':'web.js','web.css':'web.css'}[route]
            mime={'':'text/html','web.js':'application/javascript','web.css':'text/css'}[route]
            self.response(200,Path(__file__).with_name(fn).read_bytes(),mime+'; charset=utf-8');return
        if not self.authenticated():self.reply(401,{'error':'PIN doğrulaması gerekiyor.'});return
        if route=='list':
            with self.a.lock:
                files=[{'id':k,'name':v[1],'size':v[2]} for k,v in self.a.outgoing.items()]
                receipts=[dict(v) for v in self.a.receipts.get(self.client_token,{}).values()]
            self.reply(200,{'files':files,'receipts':receipts});return
        if route.startswith('download/'):
            key=route.split('/',1)[1]
            with self.a.lock:entry=self.a.outgoing.get(key)
            if not entry:self.reply(404,{'error':'Dosya artık paylaşılmıyor.'});return
            p,name,size,dev,ino,mtime=entry
            try:
                f=os.fdopen(os.open(p,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW),'rb')
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=(dev,ino,size,mtime):
                    f.close();raise OSError('file changed')
            except OSError:self.reply(409,{'error':'Dosya değişti veya okunamadı. Tahtadan yeniden seçin.'});return
            with f:
                self.send_response(200);self.headers_common()
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name,safe=''))
                self.send_header('Content-Length',str(size));self.end_headers()
                remaining=size
                try:
                    while remaining and not self.a.closed and time.monotonic()<self.a.expires:
                        with self.a.lock:
                            if key not in self.a.outgoing:break
                        data=f.read(min(CHUNK,remaining))
                        if not data:break
                        self.wfile.write(data);remaining-=len(data)
                except OSError:pass
            return
        self.reply(404,{'error':'Bulunamadı.'})
    def do_POST(self):
        route=self.route()
        if route is None:return
        if self.headers.get('X-Aktar')!='1' or (self.headers.get('Origin') and self.headers['Origin']!=f'http://{self.a.ip}:{self.server.server_port}'):
            self.reply(403,{'error':'Geçersiz istek.'});return
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:
            self.reply(411,{'error':'Dosya boyutu gerekli.'});return
        try:size=int(self.headers['Content-Length'])
        except (TypeError,ValueError):size=-1
        if route=='login':
            if size<0 or size>1024:self.reply(400,{'error':'Geçersiz PIN.'});return
            try: data=json.loads(self.rfile.read(size)); pin=data.get('pin','')
            except (ValueError,OSError,AttributeError):self.reply(400,{'error':'Geçersiz PIN.'});return
            c=self.a.authenticate(pin)
            if c:
                self.reply(200,{'ok':True},[('Set-Cookie',f'aktar={c}; Path=/{self.a.token}/; HttpOnly; SameSite=Strict')])
            else:self.reply(403,{'error':'PIN hatalı veya deneme sınırı doldu. Bir dakika bekleyin.'})
            return
        if not self.authenticated():self.reply(401,{'error':'PIN doğrulaması gerekiyor.'});return
        if route=='logout':
            with self.a.lock:
                self.a.cookies.discard(self.client_token)
                self.a.receipts.pop(self.client_token,None)
            self.reply(200,{'ok':True},[('Set-Cookie',f'aktar=; Max-Age=0; Path=/{self.a.token}/; HttpOnly; SameSite=Strict')])
            return
        if route!='upload':self.reply(404,{'error':'Bulunamadı.'});return
        if len(self.headers.get('X-Filename',''))>2500:self.reply(400,{'error':'Dosya adı çok uzun.'});return
        if not self.a.reserve(size):self.reply(413,{'error':'Dosya boyutu, bekleyen dosya limiti veya disk alanı yetersiz.'});return
        key=secrets.token_urlsafe(20)
        name=filename(unquote(self.headers.get('X-Filename','dosya')))
        p=self.a.staging/key
        success=False;received=0
        try:
            with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
                while received<size and not self.a.closed and time.monotonic()<self.a.expires:
                    block=self.rfile.read(min(CHUNK,size-received))
                    if not block:break
                    f.write(block);received+=len(block)
                    with self.a.lock:self.a.progress[key]=(name,received,size)
            success=received==size and not self.a.closed and time.monotonic()<self.a.expires
        except OSError:pass
        success=self.a.finish_upload(key,name,size,p,success,self.client_token)
        self.reply(200 if success else 400,{'ok':success,'message':'Tahtada kabul edilmeyi bekliyor.' if success else 'Aktarım tamamlanamadı.'})
