"""Windows integration checks against disposable Steam folders, including the packaged --restore."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from launcher_config_test import fixture
import launcher_config as cfg
import pascal as p

# Never use the caller's game, backups or profile.
with tempfile.TemporaryDirectory(dir=root/'build') as name:
    work = Path(name)
    p.HOME = work/'DoomPascalAlpha1'
    p.HOME.mkdir()
    p.ROOT = root/'build/payload'
    p.STATE = p.HOME/'session.json'
    game = work/'Steam fixture'
    config = game/p.CFG
    config.parent.mkdir(parents=True)
    for exe in p.EXES:
        (game/exe).write_bytes(exe.encode())
        p.EXES[exe] = p.digest(game/exe)
    p.processes = lambda: {'steam.exe'}
    original = fixture().replace(b'\n',b'\r\n') + b'\r\nrgl_validateLayers 1\r\n'
    note = b'// external\r\n'
    backup = p.HOME/config.name
    snapshot = p.HOME/'launcher.cfg.applied'
    def setup(profile='pascal',driver=58278):
        config.write_bytes(original)
        p.install(game,profile=profile,nvidia=True,nvidia_version=driver)
        assert backup.read_bytes()==original and snapshot.read_bytes()==config.read_bytes()
        assert p.STATE.exists() and (game/p.DLL).exists() and (game/p.REAL).exists()
        return config.read_bytes()

    def check(expected):
        assert config.read_bytes()==expected and backup.read_bytes()==original
        assert not p.STATE.exists() and not (game/p.DLL).exists() and not (game/p.REAL).exists()
        p.restore(game)
        assert config.read_bytes()==expected

    for profile in ('pascal','rt_off'):
        active=setup(profile)
        config.write_bytes(active.replace(b'Layers 1',b'Layers 0')+note)
        p.restore(game)
        check(original.replace(b'Layers 1',b'Layers 0')+note)
        active=setup(profile,58129)
        config.write_bytes(active.replace(b'58129',b'57000'))
        p.restore(game)
        check(original.replace(b'59636',b'57000'))
    print('PASS Pascal and RT Off, external flag, comments and competing driver edit')

    # Simulate the game's launch failing after an unrelated mod has edited the config.
    def probe(*args,details,**kw):
        details['nvidia_version']=58278
        return p.digest(p.SYSTEM/p.DLL),'pascal',True
    def crash(*args,**kwargs):
        config.write_bytes(config.read_bytes()+note)
        raise RuntimeError('simulated game exit')
    config.write_bytes(original)
    with patch.object(p.gpucheck,'check',probe),patch.object(p,'prepare'),patch.object(p,'serve',crash):
        try:
            p.run('play',selection=(game/'steam.exe',game))
        except RuntimeError as err:
            assert str(err)=='simulated game exit',err
        else:raise AssertionError('missing simulated failure')
        finally:os.chdir(root)
    check(original+note)
    print('PASS exit during play unwinds temporary install')

    active=setup()
    invalid=active+cfg.HAGS+b' 1\n'
    config.write_bytes(invalid)
    try:p.restore(game)
    except cfg.ConfigError:pass
    else:raise AssertionError('duplicate accepted')
    assert config.read_bytes()==invalid and p.STATE.exists() and backup.read_bytes()==original
    assert not (game/p.DLL).exists() and not (game/p.REAL).exists()
    config.write_bytes(active+note)
    backup.write_bytes(b'wrong backup')
    try:p.restore(game)
    except RuntimeError as e:assert 'Backup mismatch' in str(e)
    else:raise AssertionError('invalid backup accepted')
    assert config.read_bytes()==active+note and p.STATE.exists()
    backup.write_bytes(original)
    p.restore(game)
    check(original+note)
    print('PASS conflict and corrupt backup keep session, no orphaned DLLs, retry succeeds')

    active=setup()
    config.write_bytes(active+note)
    merged=cfg.merge
    def race(*args,**kw):
        result=merged(*args,**kw)
        config.write_bytes(active+note+note)
        return result
    with patch.object(cfg,'merge',race):
        try:p.restore(game)
        except RuntimeError as e:assert 'changed during recovery' in str(e)
        else:raise AssertionError('late edit overwritten')
    assert config.read_bytes()==active+note+note and p.STATE.exists()
    p.restore(game)
    check(original+note+note)
    print('PASS edit during merge and retry')

    active=setup()
    (game/p.DLL).write_bytes(b'external')
    try:p.restore(game)
    except RuntimeError as e:assert 'External changes detected' in str(e)
    else:raise AssertionError('external DLL modified')
    assert (game/p.DLL).read_bytes()==b'external' and p.STATE.exists()
    (game/p.DLL).write_bytes((p.ROOT/'proxy.dll').read_bytes())
    p.restore(game)
    check(original)
    print('PASS DLL guards unchanged')

    # Recreate an older session interrupted between restoring the proxy and the real DLL.
    active=setup('rt_off')
    snapshot.unlink()
    (game/p.DLL).unlink()
    config.write_bytes(active+note)
    archive=root/'DoomPascal-0.6.4-beta.zip'
    with zipfile.ZipFile(archive) as z:
        assert not z.testzip()
        app=z.extract('DoomPascal/DoomPascal.exe',work)
    env=dict(os.environ,LOCALAPPDATA=str(work),TEMP=str(work),TMP=str(work))
    for _ in range(2):
        run=subprocess.run([app,'--restore'],env=env,cwd=work,capture_output=True,timeout=60)
        assert run.returncode==0,(run.stdout,run.stderr)
        check(original+note)
    print('PASS packaged --restore and repeat on pre-preview session without a patch snapshot')

    # #30: a previous launcher stopped after removing just the proxy.
    original=fixture().replace(b'\n',b'\r\n')+b'\r\n'
    def external_changes(data):
        for vendor in (b'AMD',b'Intel',b'Nvidia'):
            key=b'rgl_show'+vendor+b'StartupWarning '
            data=data.replace(key+b'0',key+b'1')
        return data+b'rgl_validateLayers 1\r\n'
    active=setup('pascal')
    snapshot.unlink()
    (game/p.DLL).unlink()
    config.write_bytes(external_changes(active))
    subprocess.run([app,'--restore'],env=env,cwd=work,capture_output=True,timeout=60,check=True)
    check(external_changes(original))
    print('PASS #30 restored driver and HAGS, retained all four external changes')
