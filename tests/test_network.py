import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import network

class NetworkTests(unittest.TestCase):
    def test_connected_wifi_only(self):
        rows='eth0:ethernet:connected\nwlan0:wifi:connected\nwlan1:wifi:disconnected\np2p0:wifi-p2p:disconnected'
        with patch('network.nm_devices',side_effect=OSError()),patch('network.run',return_value=rows):
            self.assertEqual(network.wifi_cards(),[('wlan1','disconnected'),('wlan0','connected')])
    def test_uuid(self):
        u='83f88d86-96a8-4310-88d5-677668d7f1a0'
        with patch('network.run',return_value=u+':wlan0'):
            self.assertEqual(network.active_uuid('wlan0'),u)
    def test_addresses(self):
        result=[{'ifname':'eth0','addr_info':[{'local':'192.168.5.4'},{'local':'8.8.8.8'}]},{'ifname':'lo','addr_info':[{'local':'127.0.0.1'}]}]
        with patch('network.run',return_value=json.dumps(result)):
            self.assertEqual(network.addresses(),[('eth0','192.168.5.4')])
    def test_failed_start_rolls_back(self):
        u='83f88d86-96a8-4310-88d5-677668d7f1a0'
        calls=[]
        def nm(*a,**kw):
            calls.append(a)
            if a[:2]==('connection','up') and u not in a:raise OSError('simulated failure')
        with patch('network.wifi_cards',return_value=[('wlan0','connected')]),patch('network.active_uuid',side_effect=[u,None]),patch('network.addresses',return_value=[]),patch('network.run',return_value='[]'),patch('network.nm',side_effect=nm),patch('network.select.select',return_value=([],[],[])),patch('network.signal.signal'),patch('network.say'):
            with self.assertRaises(OSError):network.hotspot('wlan0')
        self.assertTrue(any(c[:2]==('connection','delete') for c in calls))
        self.assertIn(('connection','up','uuid',u,'ifname','wlan0'),calls)
        self.assertFalse(any('eth0' in c for c in calls))
