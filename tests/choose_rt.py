"""Test the actual menu, profile and loader selection with simulated GPU records."""
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
import io,os,subprocess,sys,tempfile
sys.path.insert(0,str(Path('tools').resolve()))
import launcher,gpucheck as g,pascal as p

for answer,want in [([''],False),(['1'],False),(['bad','2'],True),(['0'],None)]:
    with patch('builtins.input',side_effect=answer),redirect_stdout(io.StringIO()):
        assert launcher.choose_rt() is want

with tempfile.TemporaryDirectory() as folder,redirect_stdout(io.StringIO()):
    root=Path(folder)
    def trial(vendor,mode,choose=None,off=False,supported=True,blocked=False):
        line='GPU 0 | test | PCI '+vendor+':1234 | test\nstatus=rt_performance\n'
        if supported:line+='rt_off_available=1\n'
        proc=subprocess.CompletedProcess([],0,stdout=line.encode())
        with patch.object(g,'system_dir',return_value=root),patch.object(g,'verify',return_value='loader'),patch.object(g.subprocess,'run',return_value=proc),patch.object(g,'exports_ok',return_value=True) as checked:
            try:result=g.check(root,root,off=off,choose=choose)
            except RuntimeError:
                assert blocked
                return
            assert not blocked
            if mode is None:assert not checked.called and result[1] is None
            else:
                assert result==('loader',mode,vendor=='10de')
                assert checked.call_args.args[-1]==mode
                assert 'profile='+mode+'\n' in (root/'evidence'/g.REPORT).read_text()
    for vendor in ['10de','1002']:
        trial(vendor,'native_rt')
        trial(vendor,'native_rt',lambda:False)
        trial(vendor,'rt_off_native',lambda:True)
        trial(vendor,'rt_off_native',off=True)
        trial(vendor,None,lambda:None)
        trial(vendor,'native_rt',lambda:True,supported=False)
        trial(vendor,None,off=True,supported=False,blocked=True)
    with patch.object(p,'run',return_value='restored') as run,patch('time.sleep'):
        with patch.object(sys,'argv',['DoomPascal.exe','--rt-off','--no-intro']):
            assert launcher.main()==0
            assert run.call_args.kwargs['off'] and run.call_args.kwargs['no_intro']
            assert run.call_args.kwargs['choose'] is None
        with patch.object(sys,'argv',['DoomPascal.exe','--rt-off','--rt-baseline']),redirect_stdout(io.StringIO()),patch.object(sys,'stderr',io.StringIO()):
            try:launcher.main()
            except SystemExit as ex:assert ex.code==2
            else:raise AssertionError('Conflicting flags accepted')
    p.tr.select('rt_off_native')
    assert p.tr.keep_fp16 and p.tr.raster and p.tr.target==Path('build/off-native')
    v=p.tr.version
    p.tr.select('rt_off')
    assert not p.tr.keep_fp16 and p.tr.raster and p.tr.version!=v
    p.tr.select('pascal')
    assert not p.tr.keep_fp16 and not p.tr.raster
print('PASS RTX/Radeon selection, cancellation, CLI options, Vulkan 1.2 guard and FP16 cache isolation')
