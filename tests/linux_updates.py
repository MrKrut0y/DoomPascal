"""Run under Linux against source or the unpacked linux directory. No desktop or network access."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

root=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'linux'
sys.path.insert(0,str(root))
import doompascal as dp
import notice as n


class TestLinuxUpdates(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        env=patch.dict(os.environ,dict(XDG_CONFIG_HOME=tmp.name,LANG='C.UTF-8'),clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.url='https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.1'

    def test_no_checks_for_probes(self):
        with patch.object(n,'start') as start,patch.object(dp,'scan',return_value=[]), \
             patch.object(dp,'probe',return_value=[]),contextlib.redirect_stdout(io.StringIO()):
            for args in (['--scan'],['--compile'],['--diagnose'],[]):
                dp.run(args)
            self.assertRaises(RuntimeError,dp.run,['--','proton'])
            start.assert_not_called()

    def test_launch_and_settings(self):
        with patch.object(n.subprocess,'Popen') as proc,contextlib.redirect_stdout(io.StringIO()):
            dp.run(['--disable-updates'])
            self.assertTrue((self.path/'doompascal/updates.disabled').exists())
            n.start(dp.VERSION)
            proc.assert_not_called()
            dp.run(['--enable-updates'])
            n.start(dp.VERSION)
            n.start(dp.VERSION)
            self.assertEqual(proc.call_count,2)
            self.assertEqual(proc.call_args.args[0],[sys.executable,'-I',str(root/'notice.py'),dp.VERSION])
            proc.side_effect=OSError('mock failure')
            n.start(dp.VERSION)

    def test_manual(self):
        with patch.object(n.updates,'fetch',side_effect=['v0.6.1','v0.5.0',TimeoutError]), \
             patch.object(n.subprocess,'run') as run,contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dp.run(['--check-updates']),0)
            self.assertIn(self.url,out.getvalue())
            self.assertEqual(dp.run(['--check-updates']),0)
            self.assertIn('No newer',out.getvalue())
            self.assertEqual(dp.run(['--check-updates']),1)
            run.assert_not_called()

    def test_desktop(self):
        for result in ('open\n','','dismiss','open extra','https://invalid.example'):
            with self.subTest(result=result),patch.object(n.shutil,'which',return_value='/bin/notify-send'), \
                 patch.object(n.subprocess,'run') as run,contextlib.redirect_stderr(io.StringIO()):
                run.return_value=subprocess.CompletedProcess([],0,stdout=result)
                n.notify('v0.6.1')
                self.assertIn('--action=open=Open release',run.call_args_list[0].args[0])
                if result=='open\n':
                    self.assertEqual(run.call_args.args[0],['xdg-open',self.url])
                else:
                    self.assertEqual(run.call_count,1)
            self.assertRaises(ValueError,n.notify,'v0.6.1/anything')

    def test_no_notifications(self):
        with patch.object(n.shutil,'which',return_value=None),patch.object(n.subprocess,'run') as run, \
             contextlib.redirect_stderr(io.StringIO()) as out:
            n.notify('v0.6.1')
            self.assertIn(self.url,out.getvalue())
            run.assert_not_called()
        with patch.object(n.shutil,'which',return_value='/bin/notify-send'), \
             patch.object(n.subprocess,'run') as run,contextlib.redirect_stderr(io.StringIO()):
            run.return_value=subprocess.CompletedProcess([],1,stdout='')
            n.notify('v0.6.1')
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args.args[0][0],'/bin/notify-send')
            self.assertNotIn('--action',str(run.call_args.args[0]))

    def test_isolated_helper(self):
        # Explicitly disable networking in the real helper via the persisted preference.
        n.updates.set_enabled(n.home(),False)
        result=subprocess.run([sys.executable,'-I',str(root/'notice.py'),dp.VERSION],
                              capture_output=True,timeout=5)
        self.assertEqual((result.returncode,result.stdout,result.stderr),(0,b'',b''))


if __name__=='__main__':
    unittest.main()
