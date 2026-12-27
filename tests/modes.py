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
         patch('builtins.input', side_effect=[key, '0']) as prompt, \
         patch.object(pascal, 'run', return_value='restored') as run, \
         patch('time.sleep'), contextlib.redirect_stdout(io.StringIO()) as output:
        assert launcher.main() == 0
        if not options:
            rows=output.getvalue().splitlines()[1:5]
            if key in ('','1','2','3','0'):assert prompt.call_count==1
            assert [line.split()[0] for line in rows]==['1','2','3','0'],rows
            assert rows[2] == ('3  RT Off без заставок' if launcher.RU else '3  RT Off without intros')
            assert 'D  ' not in output.getvalue() and ', D ' not in output.getvalue()
        return run.call_args


for russian in (False, True):
    with patch.object(launcher,'RU',russian):
        for key in ('0','4','5','6','x'):
            assert choose(key) is None
        assert choose('').kwargs==choose('1').kwargs==dict(no_intro=False,baseline=False,off=False)
        assert choose('2').kwargs==choose(None,'--no-intro').kwargs==dict(no_intro=True,baseline=False,off=False)
        assert choose('3').kwargs==choose(None,'--rt-off','--no-intro').kwargs==dict(no_intro=True,baseline=False,off=True)
        assert choose('1').args[0]==choose('2').args[0]=='play'
        for key in ('D','d','в','В'):
            assert choose(key) is None
        assert choose(None,'--diagnose').args[0]=='diagnose'
        assert choose(None,'--no-intro','--rt-baseline').kwargs==dict(no_intro=True,baseline=True,off=False)
        assert choose(None,'--check').args[0]=='check'
        assert choose(None,'--restore').args[0]=='restore'
        assert choose(None,'--no-intro','--check').kwargs['no_intro']
        for flags in (('--rt-baseline','--diagnose'),('--rt-baseline','--restore'),('--diagnose','--no-intro'),('--diagnose','--restore'),('--hot',),('--limit','75'),('--combined',),('--profile',),('--opt',),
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
print('PASS single menu 1/2/3/0, CLI, FIFO, no cap or profiling, cleanup')
