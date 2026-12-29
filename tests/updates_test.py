"""Windows update checks with a simulated transport, console and browser."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import launcher
import updates as u


def release(tag,**fields):
    return dict(dict(tag_name=tag,draft=False,prerelease=True,published_at='2026-12-01',
                     html_url='https://invalid.example/download'),**fields)


class TestUpdates(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)

    def test_versions(self):
        tags=['v0.5.0','v0.5.1-alpha.2','v0.5.1-alpha.10','v0.5.1-beta','v0.5.1',
              'v0.5.10','v0.10.0','v1.0.0']
        self.assertEqual(sorted(reversed(tags),key=u.version),tags)
        self.assertEqual(u.latest([release('v0.9.9'),release('v0.10.0'),release('v2.0.0',draft=True),
                                   release('v6.0.0',published_at=None),release('v3.0.0/../'),None]),'v0.10.0')
        for tag in ('v1.0.0 & cmd','file:///x','v9.9.9/evil','v1.2.3\n',True,'v3.4','v01.2.3'):
            self.assertRaises(ValueError,u.release_page,tag)

    def test_http(self):
        with patch('http.client.HTTPSConnection') as client:
            conn=client.return_value
            response=conn.getresponse.return_value.__enter__.return_value
            response.status=200
            response.read.return_value=json.dumps([release('v0.6.0')]).encode()
            self.assertEqual(u.fetch(),'v0.6.0')
            client.assert_called_once_with('api.github.com',timeout=4)
            self.assertEqual(conn.request.call_args.args,('GET','/repos/MrKrut0y/DoomPascal/releases?per_page=30'))
            for code in (302,403,429,500):
                response.status=code
                self.assertRaises(OSError,u.fetch)
            response.status=200
            for data in (b'{}',b'not json',b' '*(u.LIMIT+1)):
                response.read.return_value=data
                self.assertRaises(ValueError,u.fetch)

    def test_every_launch(self):
        # Even a fresh cache from an earlier test build must be ignored.
        old=self.home/'update-check.json'
        old.write_text(json.dumps(dict(checked=int(time.time()),tag='v9.0.0')))
        with patch.object(u,'fetch',side_effect=['v0.5.1','v0.5.2','v0.5.0']) as fetch:
            for expected in (None,'v0.5.2',None):
                self.assertEqual(u.check(self.home,'0.5.1'),expected)
            self.assertEqual(fetch.call_count,3)
        self.assertEqual(list(self.home.iterdir()),[old])
        self.assertEqual(json.loads(old.read_text())['tag'],'v9.0.0')

    def test_once_per_menu_session(self):
        with patch.object(launcher.pascal,'HOME',self.home),patch.object(sys,'argv',['dp']), \
             patch.object(sys.stdin,'isatty',return_value=True),patch.object(launcher.msvcrt,'kbhit',return_value=False), \
             patch.object(launcher.pascal,'locate',return_value=('steam','game')), \
             patch.object(launcher,'choose_folder',return_value=None), \
             patch.object(launcher.pascal.gpucheck,'VERSION','0.5.9'), \
             patch.object(u,'fetch',side_effect=['v0.5.0','v0.6.0']) as fetch, \
             patch('builtins.input',side_effect=['4','0','0']),redirect_stdout(StringIO()) as out:
            self.assertEqual(launcher.main(),0)
            self.assertEqual(fetch.call_count,1)
            self.assertNotIn('0.6.0',out.getvalue())
            self.assertEqual(launcher.main(),0)
            self.assertEqual(fetch.call_count,2)
            self.assertIn('0.6.0',out.getvalue())
        self.assertEqual(list(self.home.iterdir()),[])

    def test_retry_next_launch(self):
        with patch.object(u,'fetch',side_effect=[TimeoutError,OSError('HTTP 429'),'v0.6.0']) as fetch:
            for tag in (None,None,'v0.6.0'):
                check=u.Check(self.home,'0.5.1')
                check.start()
                check.join(2)
                self.assertFalse(check.is_alive())
                self.assertEqual(check.tag,tag)
            self.assertEqual(fetch.call_count,3)

    def test_settings(self):
        with patch.object(launcher.pascal,'HOME',self.home),patch.object(u,'fetch',return_value=None) as fetch, \
             patch.object(launcher.pascal,'run') as run,redirect_stdout(StringIO()):
            for key in ('--disable-updates','--enable-updates'):
                with patch.object(sys,'argv',['dp',key]):
                    self.assertEqual(launcher.main(),0)
                u.check(self.home,'0.5.1')
                self.assertEqual(fetch.called,key=='--enable-updates')
            run.assert_not_called()

    def test_slow_network(self):
        slow,finish=threading.Event(),threading.Event()
        def fetch():
            slow.set()
            finish.wait(4)
            return 'v0.6.0'
        with patch.object(u,'fetch',side_effect=fetch) as mock:
            check=u.Check(self.home,'0.5.1')
            check.start()
            try:
                self.assertTrue(slow.wait(2))
                mock.assert_called_once()
                with patch.object(launcher.msvcrt,'kbhit',return_value=True),patch('builtins.input',return_value='2'), \
                     redirect_stdout(StringIO()):
                    self.assertEqual(launcher.menu_key(check),'2')
                self.assertTrue(check.is_alive())
            finally:
                finish.set()
                check.join(2)
            self.assertEqual(check.tag,'v0.6.0')

    def test_menu(self):
        check=u.Check(self.home,'0.5.1')
        for ru,key in ((True,'г'),(False,'U')):
            with patch.object(launcher,'RU',ru),patch.object(launcher.os,'startfile') as browser, \
                 patch.object(launcher.pascal,'locate',return_value=('steam','game')),redirect_stdout(StringIO()) as out:
                check.tag=None
                with patch('builtins.input',side_effect=[key,'0']):
                    self.assertIsNone(launcher.menu(SimpleNamespace(),check))
                self.assertNotIn(' U',out.getvalue())
                browser.assert_not_called()
                check.tag='v0.6.0-beta.2'
                with patch('builtins.input',side_effect=['4','0']),patch.object(launcher,'choose_folder',return_value=None):
                    launcher.menu(SimpleNamespace(),check)
                browser.assert_not_called()
                self.assertIn('0.6.0-beta.2',out.getvalue())
                with patch('builtins.input',side_effect=[key,'2']):
                    args=SimpleNamespace()
                    self.assertEqual(launcher.menu(args,check),('steam','game'))
                    self.assertTrue(args.no_intro)
                browser.assert_called_once_with('https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.0-beta.2')

    def test_async_notice(self):
        check=u.Check(self.home,'0.5.1')
        with patch.object(check,'is_alive',side_effect=[True,True,False]), \
             patch.object(check,'join',side_effect=lambda t:setattr(check,'tag','v0.5.2')), \
             patch.object(launcher.msvcrt,'kbhit',return_value=False),patch('builtins.input',return_value='U'), \
             redirect_stdout(StringIO()) as out:
            self.assertEqual(launcher.menu_key(check),'u')
            self.assertIn('0.5.2',out.getvalue())
            self.assertTrue(out.getvalue().startswith('> \r'))


if __name__=='__main__':
    unittest.main()
