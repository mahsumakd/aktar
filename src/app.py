#!/usr/bin/python3
import os,sys,time,threading,subprocess,json
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
gi.require_version('GdkPixbuf','2.0')
from gi.repository import Gtk,Gdk,GLib,Gio,GdkPixbuf,Pango
from transfer import Transfer,MAX_FILE
from network import addresses,inspect_wifi,phone_addresses,enable_wifi
from qr import png
BASE=Path(__file__).resolve().parent
STYLE=b"""
window {background:#eef4f6;color:#163247;font-family:Sans;}
.header {background:#17356c;color:white;padding:10px 22px;}
.brand {font-size:25px;font-weight:bold;color:white;}
.subtitle {color:#d1e6f3;}
.card {background:white;border-radius:16px;padding:16px;border:1px solid #dce8eb;}
.heading {font-size:19px;font-weight:bold;color:#17356c;}
.muted {color:#526b79;font-size:13px;}
.pin {font-size:30px;font-weight:bold;color:#087f8c;letter-spacing:3px;}
button {min-height:38px;border-radius:9px;padding:5px 12px;}
button.primary {background-image:none;background-color:#087f8c;color:white;border-color:#087f8c;font-weight:bold;}
button.primary:hover {background-color:#006773;}
button.danger {color:#a63232;background-image:none;background-color:#fff2ef;border-color:#f5d8d1;}
.card label {color:#163247;}
.card .heading {color:#17356c;}
.card .muted {color:#50667a;}
.card .pin {color:#087f8c;}
button.primary label {color:white;}
button.danger label {color:#a63232;}
button:not(.primary):not(.danger) {background-image:none;background-color:#ecf3fa;border-color:#dce6ee;}
button:not(.primary):not(.danger) label {color:#17356c;}
button:disabled {opacity:0.58;}
.card .data {color:#334d60;}
.card .hot {color:#065e66;font-weight:bold;}
.card .empty {background:#f2f6fa;border-radius:10px;padding:14px;color:#526b79;}
.card .row {background:#f1f6f8;border-radius:9px;padding:5px 9px;}
.status {color:#befff2;font-size:14px;font-weight:bold;}
.hint {font-size:14px;}

entry,combobox {min-height:34px;}
"""
def label(s='',cls=None,x=0):
    w=Gtk.Label(label=s);w.set_xalign(x);w.set_line_wrap(True);w.set_selectable(False)
    if cls:w.get_style_context().add_class(cls)
    return w
def button(s,fn,cls=None):
    b=Gtk.Button(label=s);b.connect('clicked',fn)
    if cls:b.get_style_context().add_class(cls)
    return b
def box(vertical=True,spacing=10,cls=None):
    b=Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=spacing)
    if cls:b.get_style_context().add_class(cls)
    return b
def add(b,w,expand=False):b.pack_start(w,expand,expand,0);return w
def clear(b):
    for child in b.get_children():b.remove(child)
def size(n):
    return f'{n/1048576:.2f} MB' if n>=1048576 else f'{n/1024:.1f} KB' if n>=1024 else f'{n} B'
def info(parent,msg):
    d=Gtk.MessageDialog(transient_for=parent,modal=True,message_type=Gtk.MessageType.INFO,buttons=Gtk.ButtonsType.OK,text=str(msg));d.run();d.destroy()
def yes(parent,msg,detail):
    d=Gtk.MessageDialog(transient_for=parent,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text=msg);d.format_secondary_text(detail);r=d.run();d.destroy();return r==Gtk.ResponseType.OK

class Window(Gtk.ApplicationWindow):
    def __init__(self,application):
        super().__init__(application=application,title='Aktar')
        self.set_default_size(1000,720);self.set_icon_name('aktar')
        self.wifi_data=None;self.show_wifi=False
        self.scanning=False;self.scan_id=0;self.choices=[];self.wifi_report=None
        self.session=None;self.hotspot=None;self.busy=False;self.closing=False;self.sig=None
        self.directory=Path.home()/'Aktar'/'Gelen Dosyalar'
        self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.connect('delete-event',self.on_close)
        root=box();self.add(root)
        header=box(False,14,'header')
        icon=BASE/'aktar.png'
        if not icon.exists():icon=BASE.parent/'assets'/'aktar.png'
        if icon.exists():
            self.set_icon_from_file(str(icon))
            logo=Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon),54,54,True))
        else:logo=Gtk.Image.new_from_icon_name('aktar',Gtk.IconSize.DIALOG)
        add(header,logo)
        titles=box(spacing=2);add(titles,label('Aktar','brand'));add(titles,label('Kablosuz dosya aktarımı','subtitle'));add(header,titles,True)
        self.live=label('','status',1);add(header,self.live)
        add(root,header)
        scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC);add(root,scroll,True)
        main=box(spacing=10);main.set_border_width(14);scroll.add(main)
        self.status=label('','muted');self.status.set_max_width_chars(104);add(main,self.status)
        cols=box(False,14);add(main,cols,True)
        left=box(spacing=9,cls='card');left.set_size_request(310,-1);add(cols,left)
        self.controls=box(spacing=12);add(left,self.controls)
        add(self.controls,label('Bağlantı','heading'))
        def hint(parent,txt):
            w=label(txt,'muted');w.set_max_width_chars(32);add(parent,w);return w
        self.mode=Gtk.ComboBoxText()
        for title in ('Mevcut yerel ağ','Tahtadan geçici Wi-Fi aç','Telefonun erişim noktası'):
            self.mode.append_text(title)
        self.mode.set_active(1)
        self.mode.connect('changed',self.refresh)
        add(self.controls,self.mode)
        self.guide=hint(self.controls,'')
        self.enable=button('Wi-Fi’yi aç',self.turn_on_wifi,'primary');add(self.controls,self.enable)
        self.interface=Gtk.ComboBoxText();add(self.controls,self.interface)
        self.refreshbtn=button('Ağları yenile',self.refresh);add(self.controls,self.refreshbtn)
        self.startbtn=button('Aktarımı başlat',self.start,'primary');add(self.controls,self.startbtn)
        self.phone=button('Telefonun ağını kullan',lambda *_:self.mode.set_active(2),'primary');add(self.controls,self.phone)
        self.diag=button('Wi-Fi denetimi',self.show_report);add(self.controls,self.diag)
        self.connected=box(spacing=7);add(left,self.connected)
        self.title_qr=label('Telefondan bağlan','heading',.5);add(self.connected,self.title_qr)
        self.qr=Gtk.Image();add(self.connected,self.qr)
        self.pin=label('','pin',.5);add(self.connected,self.pin)
        self.network_text=label('','hot',.5);self.network_text.set_selectable(True);self.network_text.set_max_width_chars(33);add(self.connected,self.network_text)
        self.wifi_button=button('Wi-Fi kodunu göster',self.switch_code);add(self.connected,self.wifi_button)
        self.url=label('','muted');self.url.set_selectable(True);self.url.set_max_width_chars(33);self.url.set_line_wrap_mode(Pango.WrapMode.CHAR);add(self.connected,self.url)
        self.copy=button('Bağlantıyı kopyala',self.copy_url);add(self.connected,self.copy)
        self.stopbtn=button('Oturumu kapat',self.stop_clicked,'danger');add(left,self.stopbtn)
        hint(left,'Yalnızca güvendiğin ağda kullan. Yerel HTTP bağlantısı şifreli değildir.')
        right=box(spacing=12);right.set_size_request(365,-1);add(cols,right,True)
        def panel(title,action=None):
            card=box(spacing=9,cls='card');bar=box(False)
            add(bar,label(title,'heading'),True)
            if action:add(bar,action)
            add(card,bar);add(right,card,True);return card
        incoming=panel('Gelen dosyalar',button('Klasörü aç',self.open_folder))
        self.incoming=box(spacing=7);add(incoming,self.incoming)
        self.progress=Gtk.ProgressBar();self.progress.set_show_text(True);add(incoming,self.progress)
        self.sharebtn=button('Dosya seç',self.choose,'primary')
        outgoing=panel('Telefona gönder',self.sharebtn)
        self.outgoing=box(spacing=7);add(outgoing,self.outgoing)
        outgoing.drag_dest_set(Gtk.DestDefaults.ALL,[],Gdk.DragAction.COPY)
        outgoing.drag_dest_add_uri_targets()
        outgoing.connect('drag-data-received',self.drop)
        received=panel('Bu oturumda alınanlar')
        self.received=box(spacing=7);add(received,self.received)
        footer=label('Mahsum Akdemir  ·  mahsum.akd@gmail.com','muted',1);footer.set_margin_end(18);footer.set_margin_bottom(10);add(root,footer)
        self.refresh();self.show_all();self.update_controls();self.tick()
        self.timer_id=GLib.timeout_add(350,self.tick)
        self.connect('destroy',self.cleanup)

    def cleanup(self,*_):
        self.closing=True
        if self.timer_id:
            GLib.source_remove(self.timer_id);self.timer_id=None
        if self.session:self.session.close();self.session=None
        if self.hotspot:self.stop_hotspot()

    def refresh(self,*_):
        if self.busy or self.session or self.closing:return
        self.scan_id+=1
        scan=self.scan_id
        mode=self.mode.get_active()
        self.interface.remove_all()
        self.choices=[]
        self.scanning=True
        self.wifi_report=None
        self.guide.set_text((
            'İki cihaz aynı ağa bağlıysa tahtanın yerel adresini seç.',
            'Tahta kendi Wi-Fi ağını açar. Önce telefonla ağ kodunu, sonra dosya aktarım kodunu okut.',
            '1. Telefonda kişisel erişim noktasını aç.\n2. Pardus ağ menüsünden bu ağa bağlan.\n3. Ağları yenile ve aktarımı başlat.'
            )[mode])
        self.status.set_text('Bağlantılar kontrol ediliyor…')
        self.update_controls()
        def collect():
            try:
                report=inspect_wifi() if mode else None
                if mode==1:rows=report['cards']
                elif mode==2:rows=phone_addresses(addresses(),report['names'])
                else:rows=addresses()
                GLib.idle_add(self.scanned,scan,mode,rows,report)
            except Exception:
                GLib.idle_add(self.scanned,scan,mode,[],None)
        threading.Thread(target=collect,daemon=True).start()

    def scanned(self,scan,mode,rows,report):
        if self.closing or scan!=self.scan_id or self.session:return False
        self.choices=rows
        self.scanning=False
        self.wifi_report=report
        for dev,val in rows:
            value=val if mode!=1 else ('Bağlı' if val=='connected' else 'Hazır')
            self.interface.append_text(f'{dev}  •  {value}')
        self.interface.set_active(0 if rows else -1)
        if mode==1:
            msg=report['message'] if report else 'Kart bilgileri okunamadı. Telefonun erişim noktasını deneyebilirsin.'
        elif mode==2:
            msg='Pardus’un telefonun ağına bağlı olduğunu kontrol et. Ardından aktarımı başlat.' if rows else 'Telefondaki erişim noktasına Pardus ağ menüsünden bağlan ve ağları yenile.'
            if not rows and report and (report['can_enable'] or not report['names'] or report.get('hardware_off')):
                msg=report['message']
        else:
            msg='Kullanmak istediğin yerel adresi seç.' if rows else 'Yerel adres bulunamadı. Tahtadan ağ açmayı veya telefonun erişim noktasını kullanmayı dene.'
        self.status.set_text(msg)
        self.update_controls()
        return False

    def show_report(self,*_):
        if self.wifi_report:
            text=self.wifi_report['detail']+'\n\n'+self.wifi_report['message']
            info(self,text)

    def turn_on_wifi(self,*_):
        if self.busy or self.session or self.scanning:return
        self.scanning=True
        self.update_controls()
        self.status.set_text('Wi-Fi açılıyor…')
        def worker():
            try:
                enable_wifi()
                time.sleep(1.5)
                GLib.idle_add(self.refresh)
            except Exception:
                GLib.idle_add(self.enable_failed)
        threading.Thread(target=worker,daemon=True).start()

    def enable_failed(self):
        if self.closing:return False
        self.scanning=False
        self.status.set_text('Wi-Fi açılamadı. Pardus ağ menüsünü ve kullanıcı izinlerini kontrol et.')
        self.update_controls()
        return False

    def update_controls(self):
        active=self.session is not None
        selectable=not active and not self.busy and not self.scanning
        for w in (self.mode,self.interface,self.refreshbtn,self.diag,self.phone,self.enable):
            w.set_sensitive(selectable)
        self.interface.set_visible(bool(self.choices))
        self.enable.set_visible(bool(self.wifi_report and self.wifi_report['can_enable']))
        self.diag.set_visible(bool(self.wifi_report))
        self.phone.set_visible(self.mode.get_active()==1 and (not self.choices or getattr(self,"hotspot_error",False)) and not self.scanning)
        self.startbtn.set_sensitive(selectable and bool(self.choices))
        self.startbtn.set_visible(bool(self.choices))
        self.startbtn.set_label('Geçici ağı başlat' if self.mode.get_active()==1 else 'Aktarımı başlat')
        self.stopbtn.set_sensitive(active or self.busy)
        self.copy.set_sensitive(active);self.sharebtn.set_sensitive(active)
        self.controls.set_visible(not active)
        self.connected.set_visible(active)
        self.stopbtn.set_visible(active or self.busy)
        self.stopbtn.set_label('Hazırlığı iptal et' if self.busy else 'Oturumu kapat')
        self.wifi_button.set_visible(active and bool(self.wifi_data))
        self.progress.set_visible(False)
        if not active:self.live.set_text('')

    def start(self,*_):
        idx=self.interface.get_active()
        if idx<0 or self.busy or self.session or self.scanning:return
        dev,val=self.choices[idx]
        if self.mode.get_active()!=1:
            if (dev,val) not in addresses():
                self.refresh();return
            self.start_server(val);return
        if not yes(self,'Geçici Wi-Fi ağı oluşturulsun mu?',
            'Seçilen Wi-Fi bağlantısı geçici olarak kesilebilir; kablolu arayüz değiştirilmez. NetworkManager bu ağdaki cihazlara tahtanın internetini de paylaşabilir. Okul ağ politikan izin veriyorsa devam et.'):return
        self.busy=True;self.status.set_text('Geçici Wi-Fi ağı hazırlanıyor…');self.update_controls()
        try:
            p=subprocess.Popen([sys.executable,'-B',str(BASE/'network.py'),'hotspot',dev],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
            self.hotspot=p;self.hotspot_error=False
        except OSError:self.busy=False;self.update_controls();info(self,'Ağ yardımcı işlemi açılamadı.');return
        threading.Thread(target=self.watch_hotspot,args=(p,),daemon=True).start()
    def watch_hotspot(self,p):
        for line in p.stdout:
            try:GLib.idle_add(self.hotspot_message,p,json.loads(line))
            except ValueError:pass
        p.wait();GLib.idle_add(self.hotspot_done,p)
    def hotspot_message(self,p,msg):
        if self.hotspot is not p:return False
        kind=msg.get('kind')
        if kind=='ready' and self.busy and not self.closing and not p.stdin.closed:
            self.busy=False
            self.start_server(msg['ip'],(msg['ssid'],msg['password']))
        elif kind=='error':self.hotspot_error=True;self.status.set_text(msg['message'])
        elif kind=='closed' and not msg.get('restored',True):self.hotspot_error=True;self.status.set_text('Önceki Wi-Fi ağı geri yüklenemedi. Ağ menüsünden yeniden bağlan.')
        return False
    def hotspot_done(self,p):
        if self.hotspot is not p:return False
        self.hotspot=None;self.busy=False
        if self.session:self.end_session()
        if p.returncode and not self.hotspot_error:
            self.hotspot_error=True
            self.status.set_text('Geçici ağ açılamadı. Telefonun erişim noktasını seçebilirsin.')
        if not self.hotspot_error:self.status.set_text('Geçici ağ kapatıldı.')
        self.update_controls();self.tick()
        if self.closing:self.destroy()
        return False
    def start_server(self,ip,network=None):
        self.wifi_data=network
        self.show_wifi=bool(network)
        try:
            self.session=Transfer(self.directory,ip)
            self.render_code()
        except Exception as e:
            self.end_session();self.stop_hotspot();self.status.set_text('Bağlantı açılamadı: '+str(e));self.update_controls();return
        self.status.set_text('Önce Wi-Fi kodunu okut. Ağa bağlanınca “Aktarım kodunu göster” düğmesine bas.' if network else 'QR kodu telefon kamerasıyla okut ve açılan sayfaya PIN kodunu gir.')
        self.sig=None;self.update_controls();self.tick()
    def render_code(self):
        if not self.session:return
        payload=self.session.url
        if self.show_wifi:
            ssid,pwd=self.wifi_data
            payload=f'WIFI:T:WPA;S:{ssid};P:{pwd};;'
            self.title_qr.set_text('1. Wi-Fi ağına bağlan')
            self.network_text.set_text(f'{ssid}\nParola  {pwd}')
            self.wifi_button.set_label('Aktarım kodunu göster')
        else:
            self.title_qr.set_text('2. Aktarım sayfasını aç' if self.wifi_data else 'Telefondan bağlan')
            self.wifi_button.set_label('Wi-Fi kodunu göster')
        self.pin.set_visible(not self.show_wifi)
        self.network_text.set_visible(self.show_wifi)
        self.url.set_visible(not self.show_wifi)
        self.copy.set_visible(not self.show_wifi)
        self.url.set_text(self.session.url);self.pin.set_text('PIN  '+self.session.pin)
        loader=GdkPixbuf.PixbufLoader.new_with_type('png')
        loader.write(png(payload,4 if self.wifi_data else 5));loader.close()
        self.qr.set_from_pixbuf(loader.get_pixbuf())
    def switch_code(self,*_):
        if not self.session or not self.wifi_data:return
        self.show_wifi=not self.show_wifi
        self.render_code()
        self.status.set_text('Telefonu bu ağa bağla ve ardından aktarım kodunu göster.' if self.show_wifi else 'Aynı telefonda bu kodu okut ve açılan sayfaya PIN kodunu gir.')
    def copy_url(self,*_):
        if self.session:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.session.url,-1)
    def choose(self,*_):
        if not self.session:return
        dlg=Gtk.FileChooserDialog(title='Paylaşılacak dosyaları seç',parent=self,action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons('Vazgeç',Gtk.ResponseType.CANCEL,'Paylaş',Gtk.ResponseType.OK);dlg.set_select_multiple(True)
        paths=dlg.get_filenames() if dlg.run()==Gtk.ResponseType.OK else [];dlg.destroy()
        self.share_paths(paths)
    def drop(self,widget,context,x,y,data,kind,stamp):
        if not self.session:
            info(self,'Önce aktarımı başlat.');return
        paths=[Gio.File.new_for_uri(uri).get_path() for uri in (data.get_uris() or [])]
        self.share_paths([p for p in paths if p])
    def share_paths(self,paths):
        if not self.session:return
        for p in paths:
            try:self.session.share(p)
            except Exception as e:info(self,str(e))
        self.tick()
    def open_folder(self,*_):self.launch(self.directory)
    def launch(self,p):
        p=Path(p)
        if p.is_file() and (p.suffix.lower() in ('.desktop','.sh','.py','.run','.appimage','.deb','.exe','.bat','.cmd','.jar','.msi') or os.access(p,os.X_OK)):
            info(self,'Bu dosya çalıştırılabilir bir dosya olabilir. Güvenliğin için Aktar bunu doğrudan açmaz. Gelen dosyalar klasöründen inceleyebilirsin.');return
        if p.is_file() and not yes(self,'Dosya açılsın mı?','Yalnızca kaynağına güvendiğin dosyaları aç.'):return
        try:Gio.AppInfo.launch_default_for_uri(Path(p).as_uri(),None)
        except GLib.Error as e:info(self,str(e))
    def decision(self,key,allow):
        if not self.session:return
        try:
            if allow:self.session.accept(key)
            else:self.session.reject(key)
        except (OSError,KeyError) as e:info(self,str(e))
        self.tick()
    def remove_share(self,key):
        if self.session:self.session.unshare(key)
        self.tick()
    def row(self,owner,name,actions):
        r=box(False,5,'row');w=label(name,'data');w.set_line_wrap(False);w.set_ellipsize(Pango.EllipsizeMode.MIDDLE);w.set_max_width_chars(32);w.set_tooltip_text(name);add(r,w,True)
        for title,fn in actions:add(r,button(title,fn,'primary' if title=='Kabul' else 'danger' if title=='Reddet' else None))
        add(owner,r)
    def tick(self):
        a=self.session
        if a and time.monotonic()>=a.expires:self.stop();return True
        if a:
            pending,outgoing,received,progress=a.snapshot()
            minutes=max(1,int((a.expires-time.monotonic()+59)//60))
            self.live.set_text(f'●  Oturum açık   ·   {minutes} dk')
            self.progress.set_visible(bool(progress))
            if progress:
                loaded=sum(v[1] for v in progress.values());total=sum(v[2] for v in progress.values())
                self.progress.set_fraction(loaded/max(1,total));self.progress.set_text('Alınıyor: '+size(loaded)+' / '+size(total))
            else:self.progress.set_fraction(0);self.progress.set_text('Aktarım bekleniyor')
        else:pending,outgoing,received=[],[],[]
        sig=(pending,outgoing,received)
        if self.sig!=sig:
            self.sig=sig
            for b in (self.incoming,self.outgoing,self.received):clear(b)
            if not pending:add(self.incoming,label('Telefonundan gönderdiğin dosyalar burada onaya sunulur.','empty'))
            for key,(name,n,_) in pending:self.row(self.incoming,name+'  ·  '+size(n),[('Kabul',lambda _,k=key:self.decision(k,True)),('Reddet',lambda _,k=key:self.decision(k,False))])
            if not outgoing:add(self.outgoing,label('Dosyaları buraya sürükle veya seç. Bağlanan herkes bu dosyaları indirebilir.','empty'))
            for key,(_,name,n,*rest) in outgoing:self.row(self.outgoing,name+'  ·  '+size(n),[('Kaldır',lambda _,k=key:self.remove_share(k))])
            if not received:add(self.received,label('Kabul ettiğin dosyalar Gelen Dosyalar klasörüne kaydedilir.','empty'))
            for path,n in received:self.row(self.received,path.name+'  ·  '+size(n),[('Aç',lambda _,p=path:self.launch(p))])
            for b in (self.incoming,self.outgoing,self.received):b.show_all()
        return True
    def end_session(self):
        if self.session:self.session.close();self.session=None
        self.wifi_data=None;self.show_wifi=False;self.qr.clear();self.url.set_text('');self.pin.set_text('');self.network_text.set_text('');self.sig=None
    def stop_hotspot(self):
        if self.hotspot:
            self.busy=True
            try:self.hotspot.stdin.close()
            except OSError:pass
    def confirm_close(self):
        if not self.session:return True
        if not (self.session.snapshot()[0] or self.session.inflight):return True
        return yes(self,'Oturum kapatılsın mı?','Henüz kabul etmediğin veya aktarımı süren dosyalar silinecek.')
    def stop_clicked(self,*_):
        if self.confirm_close():self.stop()
    def stop(self,*_):
        self.end_session();self.stop_hotspot();self.status.set_text('Oturum kapatıldı.' if not self.busy else 'Geçici ağ kapatılıyor, önceki bağlantı geri yükleniyor…')
        self.update_controls();self.tick()
    def on_close(self,*_):
        if not self.confirm_close():return True
        self.closing=True;self.stop()
        return True if self.hotspot else False

class App(Gtk.Application):
    def __init__(self):super().__init__(application_id='tr.mahsumakd.Aktar',flags=Gio.ApplicationFlags.FLAGS_NONE)
    def do_activate(self):
        if self.get_active_window():self.get_active_window().present();return
        provider=Gtk.CssProvider();provider.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Window(self).present()

if __name__=='__main__':
    GLib.set_prgname('aktar');GLib.set_application_name('Aktar')
    sys.exit(App().run(sys.argv))
