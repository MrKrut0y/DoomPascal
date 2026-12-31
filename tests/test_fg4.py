from pathlib import Path
import tempfile, os, sys, json, shutil, subprocess as sp, ctypes as ct, struct, _ctypes
from unittest.mock import patch
sys.path.insert(0,'tools')
root=Path.cwd()
sp.run(['g++','-std=c++17','-static','tests/fg_gate.cpp','-o','build/fg-test.exe'],check=True)
sp.run(['build/fg-test.exe'],check=True)
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    import pascal as p,freeze,fg4,rtstats,launcher
    with patch.object(fg4,'processes',return_value={'losslessscaling.exe'}):
        assert fg4.external() is True
    with patch.object(fg4,'processes',return_value={'steam.exe'}):
        assert fg4.external() is False
    with patch.object(fg4,'processes',side_effect=OSError()):
        assert fg4.external() is None
    p.ROOT=root/'build/payload'
    q=p.HOME/'build/channel-v3'
    q.mkdir(parents=True)
    (p.HOME/'evidence').mkdir()
    game=Path(tmp)/'Test'
    game.mkdir()
    for name in p.EXES:
        (game/name).write_bytes(name.encode())
        p.EXES[name]=p.digest(game/name)
    sp.run(['g++','-std=c++17','-shared','-static','tests/fg_provider.cpp','-o',game/fg4.LOADER],check=True)
    (game/fg4.PROVIDER).write_bytes(b'test-only')
    def snap():return {s.name:p.digest(s) for s in game.iterdir()}
    p.busy=lambda:False
    def install():p.install(game,verified=p.digest(p.SYSTEM/p.DLL),profile='rt_off',fg_guard=True)
    def reject():
        start=snap()
        try:install()
        except RuntimeError as e:assert 'FidelityFX' in str(e) or 'FSR backup' in str(e),e
        else:raise AssertionError('unexpected install')
        assert snap()==start and not p.STATE.exists()
    reject()
    fg4.KNOWN_LOADER=p.digest(game/fg4.LOADER)
    reject()
    fg4.KNOWN_PROVIDER=p.digest(game/fg4.PROVIDER)
    (game/fg4.ORIGINAL).write_bytes(b'other')
    reject()
    (game/fg4.ORIGINAL).unlink()
    initial=snap()
    print('PASS unknown loaders, providers and existing backups preserved')
    real=p.atomic
    def stop_after_copy(path,blob):
        if path==game/fg4.LOADER:raise OSError('interrupted')
        real(path,blob)
    with patch.object(p,'atomic',stop_after_copy):
        try:install()
        except OSError as e:assert str(e)=='interrupted'
    assert p.STATE.exists() and (game/fg4.ORIGINAL).exists()
    p.restore(game)
    assert snap()==initial
    install()
    assert p.digest(game/fg4.LOADER)==p.digest(p.ROOT/'fg4.dll')
    assert p.digest(game/fg4.ORIGINAL)==initial[fg4.LOADER]
    with rtstats.options('rt_off','fsr_guard',True,True,True),rtstats.session(q) as stats:
        lib=ct.CDLL(str(game/fg4.LOADER))
        try:
            assert [getattr(lib,k)() for k in ('ffxQuery','ffxCreateContext','ffxDispatch','ffxDestroyContext')]==[7,8,9,10]
            cfg=lib.ffxConfigure
            cfg.argtypes=[ct.c_void_p,ct.c_void_p];cfg.restype=ct.c_uint32
            buf=ct.create_string_buffer(144)
            assert cfg(1,None)==909 and cfg(1,buf)==999
            struct.pack_into('<Q8xQ',buf,0,0x20002,9999)
            struct.pack_into('<Q',buf,136,44)
            buf[56]=buf[57]=1
            original=buf.raw
            assert cfg(1,buf)==0 and original==buf.raw
            buf[56]=0
            assert cfg(1,buf)==0
            buf[56]=buf[116]=1
            assert cfg(1,buf)==888
        finally:_ctypes.FreeLibrary(lib._handle)
    path=next((p.HOME/'evidence').glob('freeze-063.json'))
    report=json.loads(path.read_bytes())
    status=report['frame_generation']
    assert status['held']==1 and status['native_pauses']==1 and status['bypassed']==1 and status['config_calls']==3,status
    assert status['forwarded']==status['returned']==2 and status['guard_requested'] and not status['errors']
    assert report['monitor_errors']==0
    assert 'lossless_scaling_process' in report and len(report['lossless_scaling_process'])>=1
    p.restore(game)
    assert snap()==initial and not p.STATE.exists()
    print('PASS DLL forwarding, caller descriptor preserved, report and interrupted/normal recovery')
