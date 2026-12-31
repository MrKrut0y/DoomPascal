"""Replay reported drivers and exercise the actual Steam install/restore on a disposable directory."""
import json,os,sys,tempfile,subprocess,shutil,zipfile
from pathlib import Path
from unittest.mock import patch
from PyInstaller.archive.readers import CArchiveReader
root=Path.cwd()
sys.path.insert(0,str(root/'tools'))
from launcher_config_test import fixture
from contextlib import ExitStack
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    import pascal as p, gpucheck as g, pipeline_trace, launcher_config as cfg
    p.ROOT=root/'build/payload'
    game=Path(tmp)/'Steam fixture'
    (game/p.CFG).parent.mkdir(parents=True)
    (game/p.CFG).write_bytes(fixture())
    for name in p.EXES:
        (game/name).write_bytes(name.encode())
        p.EXES[name]=p.digest(game/name)
    def state():return {f.relative_to(game):p.digest(f) for f in game.rglob('*') if f.is_file()}
    old=state()
    for driver,raw,expect in [('581.29',2437365760,58129),('582.78',2442362880,58278),('590.12',(590<<22)+(12<<14),58278),('581.29',0,58278)]:
        card=f'GPU 1 | NVIDIA GeForce GTX 1080 Ti | PCI 10de:1b06 | Vulkan 1.4.312 | driver {raw} ({driver})'
        lines=['GPU 0 | Other | PCI 1002:15e7 | Vulkan 1.3.260 | driver 7 | integrated','status=rt_off',card,'status=candidate','rt_off_available=1','fragment_shading_rate_ext=0']
        def probe(root,log):
            g.probe_output(('\n'.join(lines)+'\n').encode(),log)
            return 0
        def verify(fn,*args,**kwargs):
            assert b'rgl_minNvidiaDriverVersion '+str(expect).encode() in (game/p.CFG).read_bytes()
            assert p.digest(game/p.DLL)==p.digest(p.ROOT/('amd.dll' if off else 'proxy.dll'))
            return True
        with patch.object(g,'run_probe',probe),patch.object(g,'exports_ok',return_value=True),patch.object(p,'processes',return_value={'steam.exe'}),patch.object(p,'prepare'),patch.object(p,'serve',side_effect=verify):
            for off in [False,True]:
                try:assert p.run('play',selection=(game/'steam.exe',game),off=off,no_intro=True)=='restored'
                finally:os.chdir(root)
                assert state()==old and not p.STATE.exists()
        print('PASS Steam',driver,raw,expect,'both modes + restore')
    assert b'57200' in cfg.prepare(fixture().replace(b'59636',b'57200'),True,nvidia_version=58129)
    st=pipeline_trace.Startup()
    list(st.read(['device missing vkMissingXYZ\n','device missing bad/private\n','vrs device pci=10de:1b06 advertised=0 fixed=1\n','vrs lookup fixed=1\n','vrs call default=1\n']))
    data=st.finish()['device_commands']
    assert data['unresolved']=={'vkMissingXYZ':1} and data['fragment_shading_rate']['default_called']
    assert data['fragment_shading_rate']['fallback_returned']
    print('PASS diagnostic parser')
    with zipfile.ZipFile(root/'DoomPascal-0.6.3-beta.zip') as z:
        assert z.testzip() is None
        exe=root/'dist/DoomPascal/DoomPascal.exe'
        assert exe.read_bytes()==z.read('DoomPascal/DoomPascal.exe')
        a=CArchiveReader(str(exe))
        for name in ['proxy.dll','amd.dll','off-native.dll','native.dll','vkcheck.exe']:
            assert a.extract(name)==(p.ROOT/name).read_bytes()
    print('PASS archive and DLLs')
