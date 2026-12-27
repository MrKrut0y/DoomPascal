"""Check console modes and RT counters in a scratch directory, without Steam."""
import contextlib
import io
import os
from pathlib import Path
import struct
import sys
import tempfile
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'tools'))
os.chdir(root)
import launcher
import pascal
import rtstats


def choose(key, *options):
    with patch.object(sys, 'argv', ['DoomPascal.exe', *options]), \
         patch.object(sys.stdin, 'isatty', return_value=True), \
         patch('builtins.input', side_effect=[key, '0']), \
         patch.object(pascal, 'run', return_value='restored') as run, \
         patch('time.sleep'), contextlib.redirect_stdout(io.StringIO()):
        assert launcher.main() == 0
        return run.call_args


for russian in (False, True):
    with patch.object(launcher,'RU',russian):
        for key in ('0','3','4','5','6','x'):
            assert choose(key) is None
        assert choose('').kwargs==choose('1').kwargs==dict(no_intro=False)
        assert choose('2').kwargs==choose(None,'--no-intro').kwargs==dict(no_intro=True)
        assert choose('1').args[0]==choose('2').args[0]=='play'
        assert choose(None,'--check').args[0]=='check'
        assert choose(None,'--restore').args[0]=='restore'
        assert choose(None,'--no-intro','--check').kwargs['no_intro']
        for flags in (('--hot',),('--limit','75'),('--combined',),('--profile',),('--opt',),
                      ('--gpu-profile',),('--sync','submit'),('--restore','--no-intro'),
                      ('--check','--restore'),('--rt-miss',),('--no-preload',),('--prepare',)):
            with contextlib.redirect_stderr(io.StringIO()):
                try:
                    choose(None,*flags)
                except SystemExit as exc:
                    assert exc.code==2
                else:
                    raise AssertionError(flags)
assert pascal.launch_flags()==pascal.FLAGS+['+r_skipImageDiscards','1']
assert pascal.launch_flags(True)==pascal.launch_flags()+['+com_skipIntroVideo','1']
with tempfile.TemporaryDirectory() as tmp:
    queue=Path(tmp)
    with rtstats.session(queue) as stats:
        assert (queue/'profile-v12').is_file()
        assert struct.unpack_from('<4Q',stats.view,rtstats.COUNTERS.size)==(1,0,0,0)
        assert stats.finish()['fps_limit']==0
    assert not list(queue.iterdir())
print('PASS two launch modes, CLI, FIFO, no cap or profiling, cleanup')
