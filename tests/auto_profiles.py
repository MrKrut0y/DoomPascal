"""Dry run with Windows adapter reports. No real game or driver needed."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import os,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import pascal as p
import batch,amd_batch
orig=Path.cwd()
with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
    home=Path(folder)
    def mock(obj,key,**kwargs):
        return stack.enter_context(patch.object(obj,key,**kwargs))
    mock(p,'HOME',new=home)
    mock(p,'STATE',new=home/'session.json')
    mock(p,'locate',return_value=(home/'steam.exe',home))
    mock(p,'busy',return_value=False)
    mock(p,'processes',return_value={'steam.exe'})
    mock(p,'inspect')
    mock(p,'restore')
    check=mock(p.gpucheck,'check')
    install=mock(p,'install')
    proc=mock(p.subprocess,'Popen')
    mock(p,'serve',side_effect=lambda fn,*args,**kw:fn())
    mock(p,'native_session',side_effect=lambda fn,*args:fn())
    mock(p,'prepare',side_effect=p.tr.select)
    try:
        for profile in ('rt_off','native_rt','pascal','rt_off','pascal'):
            check.return_value=('trusted',profile,profile=='pascal')
            assert p.run('play',no_intro=True)=='restored'
            install.assert_called_with(home,'trusted',profile,profile=='pascal',fg_guard=False)
            args=proc.call_args.args[0]
            assert args[1:]==p.launch_flags(True,profile=='native_rt')
            if profile=='native_rt':continue
            amd=profile=='rt_off'
            assert p.tr.analyze is (amd_batch.analyze if amd else batch.analyze)
            assert p.tr.target==Path('build/amd2' if amd else 'build/batch')
            assert p.tr.logfile.name==('amd2.jsonl' if amd else 'local.jsonl')
            assert (p.tr.version==p.tr.pascal_version)==(not amd)
            assert p.promote.env==('vulkan1.3' if amd else 'vulkan1.4')
            assert not p.tr.known
            p.tr.known['dummy']={}
        for nv in (False,True):
            check.return_value=('trusted','rt_off_native',nv)
            assert p.run('play',no_intro=True,off=True)=='restored'
            install.assert_called_with(home,'trusted','rt_off_native',nv,fg_guard=False)
            assert proc.call_args.args[0][1:]==p.launch_flags(True,False)
            assert p.tr.keep_fp16
        check.return_value=('trusted','rt_off',True)
        assert p.run('play',no_intro=True,off=True)=='restored'
        install.assert_called_with(home,'trusted','rt_off',True,fg_guard=False)
        assert not p.tr.keep_fp16 and p.tr.raster
        assert proc.call_args.args[0][1:]==p.launch_flags(True,False)
        assert install.call_count==8
    finally:
        os.chdir(orig)
print('PASS automatic profile routing, flags and cache isolation')
