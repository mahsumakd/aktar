import http.client,json,os,sys,tempfile,threading,time,unittest
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from transfer import Transfer, filename, MAX_FILE, local_ip
from qr import png

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.a=Transfer(self.t.name,'127.0.0.1')
        self.prefix='/'+self.a.token+'/'
        self.cookie=''
    def tearDown(self):
        self.a.close();self.t.cleanup()
    def request(self,method,path,body=None,headers=None,auth=True):
        h=dict(headers or {})
        if auth and self.cookie:h['Cookie']=self.cookie
        c=http.client.HTTPConnection('127.0.0.1',self.a.srv.server_port,timeout=5)
        c.request(method,self.prefix+path,body,h);r=c.getresponse();data=r.read();result=r.status,dict(r.getheaders()),data;c.close();return result
    def login(self,pin=None):
        s,h,d=self.request('POST','login',json.dumps({'pin':pin if pin is not None else self.a.pin}),{'X-Aktar':'1','Content-Type':'application/json'})
        if s==200:self.cookie=h['Set-Cookie'].split(';')[0]
        return s
    def upload(self,name,data):
        return self.request('POST','upload',data,{'X-Aktar':'1','X-Filename':quote(name)})[0]
    def test_web_and_auth(self):
        self.assertEqual(self.request('GET','')[0],200)
        self.assertEqual(self.request('GET','web.js')[0],200)
        self.assertEqual(self.request('GET','list')[0],401)
        self.assertEqual(self.upload('x.txt',b'bad'),401)
        self.assertEqual(self.login('000000' if self.a.pin!='000000' else '111111'),403)
        self.assertEqual(self.login(),200)
        self.assertEqual(self.request('GET','list')[0],200)
        self.assertEqual(self.request('POST','upload',b'bad',{'X-Aktar':'1','Origin':'https://wrong.example'})[0],403)
        self.assertEqual(self.request('POST','upload',b'bad')[0],403)
    def test_upload_approval_and_names(self):
        self.login()
        self.assertEqual(self.upload('../../Türkçe.pdf',b'first'),200)
        pending=self.a.snapshot()[0];key=pending[0][0]
        self.assertFalse((Path(self.t.name)/'Türkçe.pdf').exists())
        p=self.a.accept(key);self.assertEqual(p.read_bytes(),b'first')
        self.assertEqual(self.upload('Türkçe.pdf',b'second'),200)
        q=self.a.accept(self.a.snapshot()[0][0][0]);self.assertNotEqual(p,q);self.assertEqual(q.read_bytes(),b'second')
        self.assertEqual(self.upload('reject.txt',b'no'),200)
        self.a.reject(self.a.snapshot()[0][0][0]);self.assertFalse((Path(self.t.name)/'reject.txt').exists())
        self.assertFalse(self.a.snapshot()[0])
    def test_download(self):
        self.login()
        p=Path(self.t.name)/'ders sunumu.txt';p.write_bytes(b'lesson')
        k=self.a.share(p)
        files=json.loads(self.request('GET','list')[2])['files'];self.assertEqual(files[0]['name'],p.name)
        self.assertEqual(self.request('GET','download/'+k)[2],b'lesson')
        self.assertEqual(self.request('GET','download/'+k,auth=False)[0],401)
        p.write_bytes(b'changed-size')
        self.assertEqual(self.request('GET','download/'+k)[0],409)
        self.a.unshare(k);self.assertEqual(self.request('GET','download/'+k)[0],404)
    def test_limits_and_expiry(self):
        self.login()
        self.assertFalse(self.a.reserve(MAX_FILE+1))
        self.a.expires=time.monotonic()-1
        self.assertEqual(self.request('GET','list')[0],410)
    def test_pin_throttling(self):
        bad='000000' if self.a.pin!='000000' else '111111'
        for _ in range(8):self.assertEqual(self.login(bad),403)
        self.assertEqual(self.login(),403)
    def test_input(self):
        self.assertEqual(filename('..\\../test.pdf'),'test.pdf')
        self.assertEqual(filename('\x00\x01'),'dosya')
        self.assertLessEqual(len(filename('汉'*500).encode()),190)
        self.assertTrue(local_ip('192.168.1.1'));self.assertFalse(local_ip('8.8.8.8'))
        self.assertEqual(png('http://127.0.0.1:8080/test/')[:8],b'\x89PNG\r\n\x1a\n')
    def test_receipts_isolated_and_logout(self):
        self.assertEqual(self.login(),200)
        first=self.cookie
        self.assertEqual(self.upload('dosya1.txt',b'example'),200)
        def receipts():
            return json.loads(self.request('GET','list')[2])['receipts']
        self.assertEqual(receipts()[0]['state'],'pending')
        key=self.a.snapshot()[0][0][0]
        self.assertEqual(self.login(),200)
        second=self.cookie
        self.assertEqual(receipts(),[])
        self.a.accept(key)
        self.assertEqual(receipts(),[])
        self.cookie=first
        self.assertEqual(receipts()[0]['state'],'accepted')
        self.upload('dosya2.txt',b'no')
        self.a.reject(self.a.snapshot()[0][0][0])
        self.assertEqual(receipts()[1]['state'],'rejected')
        self.assertEqual(self.request('POST','logout',b'',{'X-Aktar':'1'})[0],200)
        self.assertEqual(self.request('GET','list')[0],401)
        self.cookie=second
        self.assertEqual(self.request('GET','list')[0],200)
        self.assertEqual(receipts(),[])

    def test_malformed_pin(self):
        self.assertEqual(self.login('şifre'),403)
        self.assertEqual(self.login(),200)

    def test_same_length_change(self):
        self.login()
        p=Path(self.t.name)/'değişen.txt'
        p.write_bytes(b'111')
        k=self.a.share(p)
        stamp=p.stat().st_mtime_ns+2_000_000_000
        p.write_bytes(b'222')
        os.utime(p,ns=(stamp,stamp))
        self.assertEqual(self.request('GET','download/'+k)[0],409)

    def test_empty_file(self):
        self.login();self.assertEqual(self.upload('empty.txt',b''),200)
        self.assertEqual(self.a.accept(self.a.snapshot()[0][0][0]).stat().st_size,0)

if __name__=='__main__':unittest.main(verbosity=2)
