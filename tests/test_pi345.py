import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'install'))
from platform_sg1 import platform, profile
from wifi_profile import render
import gate_data as g


class Hardware(unittest.TestCase):
    def test_matrix(self):
        for board in ['3 Model A Plus', '3 Model B','3 Model B Plus','4 Model B','5 Model B']:
            for arch in ['armhf','arm64']:
                if board.startswith('5') and arch == 'armhf':
                    continue
                model = 'Raspberry Pi ' + board + ' Rev 1.2\0'
                self.assertEqual(platform(model, arch), (board[0], arch))
        for bad in [('Raspberry Pi 2 Model B','armhf'),('Raspberry Pi 5 Model B','armhf'),
                    ('Raspberry Pi 4 Model B','amd64'), ('Raspberry Pi 50','arm64')]:
            self.assertRaises(ValueError, platform, *bad)

    def test_bus(self):
        self.assertEqual(profile({96,97,98,112}), "original")
        self.assertEqual(profile({64,96}), "servo_motorhat")
        for devices in [set(),{64},{96,97},{64,96,97,98}]:
            self.assertRaises(ValueError, profile, devices)

    def test_leds(self):
        for name in ['original','servo_motorhat','servo_tmc2209']:
            deps = (ROOT / ('requirements/pi34_'+name+'.txt')).read_text()
            self.assertNotIn('Pi5-Neopixel', deps)
            self.assertIn('rpi_ws281x', deps)
            self.assertIn('Pi5-Neopixel',(ROOT / ('requirements/pi5_64_'+name+'.txt')).read_text())

    def test_wifi(self):
        self.assertRaises(ValueError,render,b'x','short','id')
        self.assertRaises(ValueError,render,b'x','pass\nword','id')
        data=render(b'A;B', 'long test', 'id')
        self.assertIn('ssid=65;59;66;',data)
        self.assertIn('psk=long\\stest',data)
        self.assertNotIn('psk=',render(b'test','','id'))


class Backup(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name).resolve()
        self.app,self.state,self.copy=root/'app',root/'var',root/'copy'
        (self.app/'config').mkdir(parents=True)
        self.state.mkdir()
        (self.app/'config/milkyway-config.json').write_text('{"name":{"value":"Lab"}}')
        self.address=self.app/'config/milkyway-addresses.json'
        self.address.write_text('{"local_stargate_address":{"value":[1,2,3,4,5,6]}}')
        for name in g.FILES:
            f=g.location(self.app,self.state,name)
            if name.endswith('sqlite3'):
                f.parent.mkdir(exist_ok=True)
                db=sqlite3.connect(f)
                self.addCleanup(db.close)
                db.execute('pragma journal_mode=wal')
                db.execute('create table messages(id integer, body text, heard integer)')
                db.execute("insert into messages values(1,'čść',1)")
                db.commit()
            elif name.endswith('dialing_history.json'):
                f.write_text('[{"id":1}]')
        self.items=g.backup(self.copy,self.app,self.state)
        self.dest=root/'target'
        self.other=root/'newvar'
        (self.dest/'config').mkdir(parents=True)
        self.other.mkdir()
        self.current=self.dest/'config/milkyway-config.json'
        self.current.write_text('{"extra":true}')

    def restore(self):
        with patch.object(g.pwd,'getpwnam',return_value=SimpleNamespace(pw_uid=os.getuid(),pw_gid=os.getgid())):
            g.restore(self.copy,self.dest,self.other)

    def test_roundtrip(self):
        self.restore()
        for name in self.items:
            path=g.location(self.dest,self.other,name)
            if name.endswith('sqlite3'):
                db=sqlite3.connect(path)
                self.assertEqual(db.execute('select * from messages').fetchall(),[(1,'čść',1)])
                db.close()
            elif path != self.current:
                self.assertEqual(path.read_bytes(),(self.copy/name).read_bytes())
        self.assertEqual(json.loads(self.current.read_text()),{'name':{'value':'Lab'},'extra':True})

    def test_bad_checksum(self):
        (self.copy/'config/milkyway-addresses.json').write_text('{}')
        self.assertRaises(ValueError,self.restore)
        self.assertEqual(self.current.read_text(),'{"extra":true}')

    def test_path(self):
        (self.copy/'manifest.json').write_text('{"format":1,"files":{"../bad":"x"}}')
        self.assertRaises(ValueError,self.restore)

    def test_symlink(self):
        self.current.unlink()
        self.current.symlink_to(self.address)
        self.assertRaises(ValueError,self.restore)

    def test_bad_db(self):
        path=self.copy/'.spoken-messages-inbox/inbox.sqlite3'
        path.write_bytes(b'bad database')
        self.assertRaises(sqlite3.DatabaseError,g.validate,path,str(path))

    def test_rollback(self):
        original=Path.replace
        def fail(src,dst):
            if dst==self.current and src.suffix!='.old':
                raise OSError("simulated write failure")
            return original(src,dst)
        with patch.object(Path,'replace',fail):
            self.assertRaises(OSError,self.restore)
        self.assertEqual(self.current.read_text(),'{"extra":true}')
        self.assertFalse((self.dest/'config/milkyway-addresses.json').exists())

if __name__=='__main__':
    unittest.main(verbosity=2)
