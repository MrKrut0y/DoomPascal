"""Run in Linux with spirv-tools. Use a recording runner, no real game or network."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

root = Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'linux'
sys.path.insert(0, str(root))
import doompascal as dp
import game_folder as gf
import notice


class FolderTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.game = tmp/'Тест & DOOM $HOME'
        self.exe = self.game/gf.EXE
        (self.game/'base').mkdir(parents=True)
        for name in ('common.resources', 'core.resources'):
            (self.game/'base'/name).touch()
        self.exe.write_bytes(b'MZ'+bytes(58)+b'\x40\0\0\0PE\0\0\x64\x86'+bytes(16)+b'\x02\0\x0b\x02')
        self.log = tmp/'args.json'
        self.prefix = tmp/'Test prefix'
        self.prefix.mkdir()
        for runner in ['wine', 'umu-run']:
            script = tmp/runner
            script.write_text("""#!/usr/bin/python3
import json, os, sys
from pathlib import Path
worker = os.getenv('DOOMPASCAL_WORKER')
if worker: assert Path(worker).is_socket()
Path(os.environ['LOG']).write_text(json.dumps([sys.argv,os.getcwd(),os.getenv('WINEPREFIX'),os.getenv('DOOMPASCAL_PROFILE'),worker]))
sys.exit(17)
""")
            script.chmod(0o700)
        stack.enter_context(patch.dict(os.environ, dict(HOME=str(tmp),PATH=str(tmp)+':'+os.environ['PATH'],
                                                        LOG=str(self.log),WINEPREFIX='/original'), clear=True))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.updates = stack.enter_context(patch.object(notice, 'start'))
        card = dict(api='1.3.0', features=dict(dict.fromkeys(dp.REQUIRED,True),query=True,fp16=True),
                    name='fixture', discrete=True, pci='10de:2d04', radv=False, compiled=True)
        self.probe = stack.enter_context(patch.object(dp, 'probe',return_value=[card]))
        if not (root/'layer').exists():
            stack.enter_context(patch.object(dp,'ROOT',root.parent/'build/linux'))

    def test_terminal_direct(self):
        with patch.object(sys.stdin,'isatty',return_value=True), patch('builtins.input',return_value='"'+str(self.game)+'"'):
            self.assertEqual(dp.run(['--choose-folder','--no-intro']),17)
        cmd,cwd,prefix,profile,sock=json.loads(self.log.read_text())
        self.assertEqual(cmd,[str(self.game.parent/'wine'),str(self.exe),'+com_skipIntroVideo','1'])
        self.assertEqual((cwd,prefix,profile,sock),(str(self.game),'/original','native_rt',None))
        self.updates.assert_called_once_with(dp.VERSION)

    def test_worker(self):
        before=Path.cwd()
        args=['--game-dir',str(self.game),'--rt-off','--runner','umu-run','--prefix',str(self.prefix)]
        self.assertEqual(dp.run(args),17)
        cmd,cwd,prefix,profile,sock=json.loads(self.log.read_text())
        self.assertEqual(cmd[:2],[str(self.game.parent/'umu-run'),str(self.exe)])
        self.assertIn('+r_skipImageDiscards',cmd)
        self.assertEqual((cwd,prefix,profile),(str(self.game),str(self.prefix),'rt_off_native'))
        self.assertFalse(Path(sock).exists())
        self.assertEqual(Path.cwd(),before)
        self.assertEqual(os.environ['WINEPREFIX'],'/original')

    def test_picker(self):
        with patch.dict(os.environ,{'DISPLAY':':1'}), patch('shutil.which',side_effect=[None,'/test/kdialog']), \
             patch('subprocess.run',return_value=subprocess.CompletedProcess([],0,str(self.game)+'\n')) as picker:
            self.assertEqual(gf.choose(),str(self.game))
            self.assertIn('--getexistingdirectory',picker.call_args.args[0])
        with patch.dict(os.environ,{'DISPLAY':':1'}), patch('shutil.which',return_value='/test/zenity'), \
             patch('subprocess.run',return_value=subprocess.CompletedProcess([],1,'')):
            self.assertEqual(dp.run(['--choose-folder']),0)
        self.probe.assert_not_called()
        self.updates.assert_not_called()

    def test_invalid(self):
        args=['--game-dir',str(self.game)]
        for flags in [args+['--','anything'],['--runner','wine'],['--','anything'],args+['--prefix','']]:
            with self.assertRaises(RuntimeError):dp.run(flags)
        with patch('shutil.which',return_value=None),self.assertRaises(RuntimeError):dp.run(args)
        self.exe.write_bytes(b'MZ')
        with self.assertRaises(RuntimeError):dp.run(args)
        self.exe.unlink()
        self.exe.symlink_to('/bin/sh')
        with self.assertRaises(RuntimeError):dp.run(args)
        self.probe.assert_not_called()
        self.updates.assert_not_called()

    def test_diagnose(self):
        self.game.rename(self.game.parent/'Content')
        self.assertEqual(dp.run(['--game-dir',str(self.game.parent),'--diagnose']),0)
        self.assertFalse(self.log.exists())
        self.updates.assert_not_called()

    def test_steam_arguments_unchanged(self):
        cmd=['proton','run','app.exe','--choose-folder','--runner','wine','--game-dir','a b']
        with patch.dict(os.environ,{'SteamAppId':'3017860'}),patch.object(os,'execvpe') as call:
            dp.run(['--',*cmd])
        self.assertEqual(call.call_args.args[1],cmd)


if __name__=='__main__':
    unittest.main()
