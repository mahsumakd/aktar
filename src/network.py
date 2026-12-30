"""NetworkManager hotspot lifecycle. Only the selected Wi-Fi interface is changed.
The child monitors its parent via stdin and rolls back on EOF, including GUI crashes.
"""
import ipaddress,json,os,re,secrets,select,signal,subprocess,sys,time,uuid
from transfer import local_ip

def run(*args,timeout=8):
    if args[0]=='ip' and os.path.isfile('/usr/sbin/ip'):
        args=('/usr/sbin/ip',*args[1:])
    env=dict(os.environ,LC_ALL='C',LANG='C',LANGUAGE='C',NO_COLOR='1')
    return subprocess.check_output(args,stderr=subprocess.PIPE,env=env,timeout=timeout,text=True).strip()

def addresses():
    try: rows=json.loads(run('ip','-j','-4','address','show','up'))
    except (OSError,subprocess.SubprocessError,ValueError):return []
    result=[]
    for row in rows:
        name=row.get('ifname','')
        if name=='lo':continue
        for a in row.get('addr_info',[]):
            ip=a.get('local','')
            try:
                if local_ip(ip):result.append((name,ip))
            except ValueError:pass
    return result

def valid_device(name):
    return bool(re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,14}',name))

def kernel_wifi():
    from pathlib import Path
    try:
        return {d.name for d in Path('/sys/class/net').iterdir()
                if valid_device(d.name) and ((d/'wireless').is_dir() or (d/'phy80211').exists())}
    except OSError:
        return set()

def nm_devices():
    # Use numeric NMDeviceState values so localized output cannot hide a device.
    from gi.repository import Gio, GLib
    bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    nm_name='org.freedesktop.NetworkManager'
    root='/org/freedesktop/NetworkManager'
    def call(path,iface,method,args=None):
        return bus.call_sync(nm_name,path,iface,method,args,None,Gio.DBusCallFlags.NONE,1500,None).unpack()[0]
    def props(path,iface):
        return call(path,'org.freedesktop.DBus.Properties','GetAll',GLib.Variant('(s)',(iface,)))
    radio=props(root,nm_name)
    devices=[]
    for path in call(root,nm_name,'GetDevices'):
        try:
            info=props(path,nm_name+'.Device')
            if info.get('DeviceType')!=2: continue
            dev=info.get('Interface','')
            if not valid_device(dev):continue
            try:
                caps=props(path,nm_name+'.Device.Wireless').get('WirelessCapabilities')
            except GLib.Error:caps=None
            ap=bool(caps & 0x40) if caps else None
            devices.append((dev,info.get('State',0),ap))
        except GLib.Error:continue
    return devices,radio.get('WirelessEnabled'),radio.get('WirelessHardwareEnabled')

def nmcli_devices():
    lines=run('nmcli','--colors','no','-t','-f','DEVICE,TYPE,STATE','device','status',timeout=3)
    devices=[]
    for line in lines.splitlines():
        fields=line.split(':',2)
        if len(fields)!=3:continue
        dev,typ,state=[s.strip() for s in fields]
        if typ.lower() not in ('wifi','802-11-wireless','wireless') or not valid_device(dev):continue
        state=state.lower()
        code={'unmanaged':10,'unavailable':20,'disconnected':30,'connected':100}.get(state,0)
        if state.startswith('connected ('):code=100
        caps=None
        try:
            details=run('nmcli','--colors','no','-t','-f','GENERAL.STATE,WIFI-PROPERTIES.AP','device','show',dev,timeout=2)
            for field in details.splitlines():
                name,_,value=field.partition(':')
                if name=='GENERAL.STATE' and re.match(r'^\s*\d+',value):
                    code=int(re.match(r'^\s*(\d+)',value).group(1))
                if name=='WIFI-PROPERTIES.AP' and value.strip().lower() in ('yes','no'):
                    caps=value.strip().lower()=='yes'
        except (OSError,subprocess.SubprocessError):pass
        devices.append((dev,code,caps))
    def radio(field):
        try:
            return {'enabled':True,'disabled':False}.get(run('nmcli','-t','-f',field,'general','status',timeout=2))
        except (OSError,subprocess.SubprocessError):return None
    return devices,radio('WIFI'),radio('WIFI-HW')

def inspect_wifi():
    # Fall back to the command-line API when the system bus is unavailable.
    source='D-Bus'
    try:
        devices,enabled,hw=nm_devices()
        if not devices and enabled is not False and hw is not False:
            raise LookupError()
    except Exception:
        source='nmcli'
        try:devices,enabled,hw=nmcli_devices()
        except (OSError,subprocess.SubprocessError,ValueError):
            devices,enabled,hw=[],None,None
            source='unavailable'
    kernel=kernel_wifi()
    names=kernel | {x[0] for x in devices}
    usable=[]
    reasons=[]
    for dev,state,ap in devices:
        if state==10:reasons.append(dev+' NetworkManager tarafından yönetilmiyor. Yöneticiye danış.')
        elif state==20:reasons.append(dev+' şu anda kullanılamıyor. Wi-Fi anahtarını ve sürücüyü kontrol et.')
        elif state not in (30,100):reasons.append(dev+' hazır değil. Bağlantı işlemi bitince yenile.')
        elif ap is False:reasons.append(dev+' ağ açma desteği bildirmiyor. Telefonun erişim noktasını kullan.')
        else:usable.append((dev,'connected' if state==100 else 'disconnected'))
    usable.sort(key=lambda item:item[1]!='disconnected')
    if hw is False:
        message='Wi-Fi donanım anahtarı kapalı. Uçak modunu ve fiziksel Wi-Fi tuşunu kontrol et.'
        usable=[]
    elif enabled is False:
        message='Wi-Fi kapalı. Wi-Fi’yi açıp kartı yeniden kontrol et.'
        usable=[]
    elif usable:
        message='Wi-Fi kartı bulundu. Telefonun okul ağına bağlanması gerekmez.'
    elif reasons:message=' '.join(reasons)
    elif source=='unavailable':message='NetworkManager’a erişilemiyor. Pardus ağ menüsünden bağlantıyı kontrol et.'
    elif kernel:message='Pardus Wi-Fi kartını görüyor ancak NetworkManager listelemiyor. Ağ yöneticisine danış.'
    else:message='Wi-Fi kartı algılanmadı. Kablosuz adaptörü ve sürücüyü kontrol et.'
    detail=['Aktar • Wi-Fi denetimi','Kaynak: '+source,'Wi-Fi: '+str(enabled),'Donanım: '+str(hw)]
    for dev,state,ap in devices:detail.append(f'{dev} | durum {state} | AP {ap}')
    if kernel:detail.append('Pardus: '+', '.join(sorted(kernel)))
    return dict(cards=usable,names=names,message=message,detail='\n'.join(detail),
                can_enable=enabled is False and hw is not False,hardware_off=hw is False)

def wifi_cards():
    return inspect_wifi()['cards']

def phone_addresses(rows,names):
    # Ignore Ethernet, bridges, loopback and VPNs in the phone-hotspot flow.
    return [(dev,addr) for dev,addr in rows
            if (dev in names or dev.startswith(('wlan','wlp','wlx','wlo','wls')))
            and not addr.startswith(('127.','169.254.'))]

def enable_wifi():
    nm('radio','wifi','on',wait=5)

def error_text(exc):
    if isinstance(exc,HotspotError):return str(exc)
    if isinstance(exc,FileNotFoundError):return 'Ağ aracı eksik. NetworkManager ve iproute2 kurulumunu denetle.'
    if isinstance(exc,subprocess.TimeoutExpired):return 'Geçici ağ zamanında açılamadı. Telefonun erişim noktasını deneyebilirsin.'
    detail=getattr(exc,'stderr','') or ''
    if isinstance(detail,bytes):detail=detail.decode(errors='replace')
    detail=detail.lower()
    if any(s in detail for s in ('permission','not authorized','not authorised','privilege','authoriz','denied')):
        return 'Bu hesapla Wi-Fi paylaşımına izin verilmedi. Ağ yöneticisine danış veya telefonun erişim noktasını kullan.'
    if 'dnsmasq' in detail or 'ip configuration' in detail or 'ip config' in detail:
        return 'Geçici ağ IP adresi dağıtamadı. dnsmasq-base kurulumunu kontrol ettir veya telefonun erişim noktasını kullan.'
    if 'unavailable' in detail or 'not available' in detail or 'not supported' in detail:
        return 'Kart bu bağlantı için hazır değil. Telefonun erişim noktasını deneyebilirsin.'
    return 'Geçici ağ başlatılamadı. Wi-Fi denetimine bak veya telefonun erişim noktasını seç.'

class HotspotError(Exception):
    pass

def active_uuid(dev):
    for line in run('nmcli','-t','-f','UUID,DEVICE','connection','show','--active').splitlines():
        u,_,d=line.partition(':')
        if d==dev:
            return str(uuid.UUID(u))
    return None

def nm(*args,wait=8):
    return run('nmcli','--wait',str(wait),*args,timeout=wait+5)

def say(kind,**data):
    try:print(json.dumps({'kind':kind,**data},ensure_ascii=False),flush=True)
    except BrokenPipeError:pass

def hotspot(dev):
    cards=dict(wifi_cards())
    if dev not in cards:raise HotspotError(inspect_wifi()['message'])
    old=active_uuid(dev)
    if cards[dev]=='connected' and not old:raise HotspotError('Önceki Wi-Fi bağlantısının kimliği alınamadı.')
    current=str(uuid.uuid4())
    ssid='Aktar-'+str(secrets.randbelow(9000)+1000)
    password=secrets.token_urlsafe(12)
    # NetworkManager shared mode provides DHCP and may share Ethernet internet.
    # The desktop UI explicitly warns and requests consent before starting.
    used=[ipaddress.IPv4Network(ip+'/32') for _,ip in addresses()]
    for route in json.loads(run('ip','-j','-4','route','show')):
        dst=route.get('dst','default')
        if dst!='default':
            try:used.append(ipaddress.IPv4Network(dst,strict=False))
            except ValueError:pass
    options=[ipaddress.IPv4Network(f'{prefix}.{n}.0/24') for prefix in ('10.42','192.168','172.30') for n in range(20,240)]
    nets=[net for net in options if not any(net.overlaps(u) for u in used)]
    if not nets:raise HotspotError('Geçici ağ için adres bulunamadı.')
    ip=str(secrets.choice(nets).network_address+1)
    stop=False
    def stopped(*_):
        nonlocal stop
        stop=True
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,stopped)
    attempted=False
    try:
        attempted=True
        nm('connection','add','save','no','type','wifi','ifname',dev,'con-name',ssid,
          'connection.uuid',current,'connection.autoconnect','no','ssid',ssid,
          '802-11-wireless.mode','ap','802-11-wireless.band','bg',
          '802-11-wireless-security.key-mgmt','wpa-psk','802-11-wireless-security.psk',password,
          'ipv4.method','shared','ipv4.addresses',ip+'/24','ipv4.never-default','yes',
          'ipv6.method','disabled')
        if stop or select.select([sys.stdin],[],[],0)[0]:return
        nm('connection','up','uuid',current,'ifname',dev,wait=35)
        for _ in range(12):
            if stop or select.select([sys.stdin],[],[],0)[0]:return
            if (dev,ip) in addresses():break
            time.sleep(0.25)
        else:raise HotspotError('Tahta IP adresi alamadı. Telefonun erişim noktasını deneyebilirsin.')
        say('ready',ssid=ssid,password=password,ip=ip)
        while not stop:
            if select.select([sys.stdin],[],[],1)[0]:break
            try:
                if active_uuid(dev)!=current:break
            except (OSError,subprocess.SubprocessError,ValueError):break
    finally:
        restored=True
        if attempted:
            try:nm('connection','delete','uuid',current,wait=8)
            except (OSError,subprocess.SubprocessError):
                try:
                    if active_uuid(dev)==current:
                        nm('connection','down','uuid',current,wait=8)
                except (OSError,subprocess.SubprocessError,ValueError):restored=False
            try:
                if old and active_uuid(dev) in (None,current):nm('connection','up','uuid',old,'ifname',dev,wait=30)

            except (OSError,subprocess.SubprocessError,ValueError):restored=False
        say('closed',restored=restored)

if __name__=='__main__':
    try:
        if len(sys.argv)!=3 or sys.argv[1]!='hotspot':raise ValueError('Geçersiz işlem.')
        hotspot(sys.argv[2])
    except Exception as e:
        # Do not disclose the nmcli command or Wi-Fi password in error messages.
        say('error',message=error_text(e))
        sys.exit(1)
