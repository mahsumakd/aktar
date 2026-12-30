import sys, subprocess, unittest
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import network

class TestHotspot(unittest.TestCase):
    def check(self,rows,enabled=True,hard=True):
        with patch.object(network,'nm_devices',return_value=(rows,enabled,hard)),patch.object(network,'kernel_wifi',return_value=set()):
            return network.inspect_wifi()

    def test_numeric(self):
        r=self.check([('wlp3s0',100,True),('wlan1',30,True),('wlan2',20,False)])
        self.assertEqual(r['cards'],[('wlan1','disconnected'),('wlp3s0','connected')])

    def test_no_ap(self):
        r=self.check([('wlan0',100,False)])
        self.assertEqual(r['cards'],[])
        self.assertIn('Telefonun erişim',r['message'])
        self.assertIn('wlan0',r['names'])

    def test_wifi_off(self):
        self.assertTrue(self.check([],False)['can_enable'])
        hard=self.check([],False,False)
        self.assertFalse(hard['can_enable'])
        self.assertIn('donanım',hard['message'])

    def test_unmanaged(self):
        r=self.check([('wlan0',10,None)])
        self.assertFalse(r['cards'])
        self.assertIn('yönetilmiyor',r['message'])

    def test_fallback_localization(self):
        def cli(*args,**kw):
            if 'DEVICE,TYPE,STATE' in args:
                return 'eth0:ethernet:connected\nwlan0:wifi:bağlı\nwlan1:wifi:connected (externally)\np2p0:wifi-p2p:disconnected'
            if 'show' in args and args[-1]=='wlan0':
                return 'GENERAL.STATE:100 (bağlı)\nWIFI-PROPERTIES.AP:yes'
            return ''
        with patch.object(network,'nm_devices',side_effect=OSError()),patch.object(network,'run',side_effect=cli):
            self.assertEqual(network.wifi_cards(),[('wlan0','connected'),('wlan1','connected')])

    def test_phone_ignores_ethernet_and_vpn(self):
        results=network.phone_addresses([('eth0','192.168.0.2'),('tun0','10.0.0.5'),('wlx001','169.254.0.12'),('wlan1','192.168.43.5')],set())
        self.assertEqual(results,[('wlan1','192.168.43.5')])

    def test_permission_message(self):
        err=subprocess.CalledProcessError(1,['nmcli','password','sensitive'],stderr='not authorized')
        answer=network.error_text(err)
        self.assertIn('izin',answer)
        self.assertNotIn('sensitive',answer)

    def test_no_driver_or_service(self):
        with patch.object(network,'nm_devices',side_effect=OSError()),patch.object(network,'run',side_effect=OSError()),patch.object(network,'kernel_wifi',return_value=set()):
            r=network.inspect_wifi()
            self.assertEqual(r['cards'],[])
            self.assertIn('NetworkManager',r['message'])

    def test_successful_session_and_cleanup(self):
        calls=[]
        def nm(*args,**kw): calls.append(args)
        def addresses():
            if not calls:return []
            a=calls[0]
            return [('wlan0',a[a.index('ipv4.addresses')+1].split('/')[0])]
        old='83f88d86-96a8-4310-88d5-677668d7f1a0'
        with patch.object(network,'wifi_cards',return_value=[('wlan0','connected')]),patch.object(network,'nm',side_effect=nm),patch.object(network,'active_uuid',side_effect=[old,None]),patch.object(network,'addresses',side_effect=addresses),patch.object(network,'run',return_value='[]'),patch.object(network.select,'select',side_effect=[([],[],[]),([],[],[]),([1],[],[])]),patch.object(network.signal,'signal'),patch.object(network,'say') as emit:
            network.hotspot('wlan0')
            self.assertEqual([c.args[0] for c in emit.call_args_list],['ready','closed'])
        self.assertEqual(calls[0][:4],('connection','add','save','no'))
        self.assertIn('shared',calls[0])
        self.assertIn('wpa-psk',calls[0])
        self.assertEqual(calls[2][3],calls[0][calls[0].index('connection.uuid')+1])
        self.assertEqual(calls[3],('connection','up','uuid',old,'ifname','wlan0'))
