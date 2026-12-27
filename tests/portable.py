"""Isolated Windows transaction and live channel checks. Supply the research workspace as argv[1]."""
from pathlib import Path
import json, os, shutil, sys, tempfile, subprocess, time
root=Path.cwd()
research=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'tools'))
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    work=Path(tmp).resolve()
    os.environ['LOCALAPPDATA']=str(work)
    import pascal as p
    p.ROOT=root/'build/payload'
    p.HOME.mkdir()
    os.chdir(p.HOME)
    game=work/'Fake install'
    (game/p.CFG).parent.mkdir(parents=True)
    for name in p.EXES:
        shutil.copyfile(research/'originals'/name,game/name)
    shutil.copyfile(research/'originals/launcher.cfg',game/p.CFG)
    p.busy=lambda: False
    for wrapper in (False,True):
        if wrapper:
            for name in [p.DLL,p.REAL]:
                shutil.copyfile(research/'originals'/name,game/name)
        old=[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
        p.install(game)
        assert p.digest(game/p.DLL)==p.digest(p.ROOT/'proxy.dll')
        assert p.digest(game/p.CFG)!=p.ORIGINAL
        p.restore(game)
        assert old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    p.install(game,profile='rt_off',nvidia=True)
    assert p.digest(game/p.CFG)!=p.ORIGINAL
    p.restore(game)
    assert old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    p.install(game,profile='rt_off')
    assert p.digest(game/p.CFG)==p.ORIGINAL
    assert p.digest(game/p.DLL)==p.digest(p.ROOT/'amd.dll')
    p.restore(game)
    assert old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    print("PASS RT Off DLL, original config and rollback")
    for nvidia in (True,False):
        p.install(game,profile='rt_off_native',nvidia=nvidia)
        assert p.digest(game/p.CFG)==p.ORIGINAL
        assert p.digest(game/p.DLL)==p.digest(p.ROOT/'off-native.dll')
        p.restore(game)
        assert old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    print("PASS native RT Off install and rollback on RTX and Radeon")
    p.install(game,profile='native_rt')
    assert p.digest(game/p.CFG)==p.ORIGINAL
    assert p.digest(game/p.DLL)==p.digest(p.ROOT/'native.dll')
    p.restore(game)
    assert old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    print("PASS native DLL, original launcher config and rollback")
    cfg=game/p.CFG
    clean=cfg.read_bytes()
    # Issue #3: preserve the optional flag across both legacy NVIDIA launch modes.
    for value in (b'1',b'0'):
        setting=b'rgl_validateLayers '+value
        custom=clean.rstrip(b'\r\n')+b'\r\n'+setting+b'\r\n'
        assert custom.splitlines()[17]==setting
        cfg.write_bytes(custom)
        for profile in ('pascal','rt_off'):
            p.install(game,profile=profile,nvidia=True)
            active=cfg.read_bytes()
            assert active.splitlines()[17]==setting and active.count(b'rgl_validateLayers')==1
            assert b'rgl_minNvidiaDriverVersion 58278' in active
            p.restore(game)
            assert cfg.read_bytes()==custom and not p.STATE.exists()
    print('PASS rgl_validateLayers 0 and 1 preserved in Pascal and NVIDIA RT Off')
    # Profiles that leave the config alone must also tolerate unknown settings.
    extra=clean.rstrip(b'\r\n')+b'\nrgl_unknown 1\n'
    assert len(extra.splitlines())==18
    backup=p.HOME/cfg.name
    saved_backup=backup.read_bytes()
    for profile,nvidia in [('native_rt',True),('native_rt',False),
                           ('rt_off_native',True),('rt_off_native',False),('rt_off',False)]:
        for data in (extra,None):
            if data is None:
                cfg.unlink()
            else:
                cfg.write_bytes(data)
            assert p.inspect(game,profile=profile,nvidia=nvidia) is None
            p.install(game,profile=profile,nvidia=nvidia)
            assert set(json.loads(p.STATE.read_text())[1])=={p.DLL,p.REAL}
            assert backup.read_bytes()==saved_backup
            if data is None:
                assert not cfg.exists()
            else:
                assert cfg.read_bytes()==extra
            cfg.write_bytes(b'// external edit')
            p.restore(game)
            assert cfg.read_bytes()==b'// external edit' and not p.STATE.exists()
            assert old[:2]==[p.digest(game/n) for n in (p.DLL,p.REAL)]
    cfg.write_bytes(extra)
    for profile in ('pascal','rt_off'):
        try:
            p.install(game,profile=profile,nvidia=True)
        except p.launcher_config.ConfigError as exc:
            assert 'line 18' in str(exc) and not p.STATE.exists()
        else:
            raise AssertionError('accepted invalid config for NVIDIA patch')
    # The previous launcher recorded an unchanged config even on native RT.
    p.install(game,profile='native_rt')
    saved,plans=json.loads(p.STATE.read_text())
    plans[p.CFG]=[p.digest(cfg)]*2
    p.STATE.write_text(json.dumps([saved,plans]))
    cfg.write_bytes(clean)
    p.restore(game)
    assert not p.STATE.exists() and old==[p.digest(game/n) for n in (p.DLL,p.REAL,p.CFG)]
    print('PASS line 18, missing config, external edits, legacy session and NVIDIA guards')
    local=b'\xef\xbb\xbf// local settings\n'+clean.replace(b'\r\n',b'\n').replace(
        b'rgl_minNvidiaDriverVersion 59636', b'  rgl_minNvidiaDriverVersion\t"59636"  // local')
    local+=b'\nrgl_showHAGSStartupWarning 1\n'
    patched=local.replace(b'"59636"',b'"58278"').replace(b'HAGSStartupWarning 1',b'HAGSStartupWarning 0')
    assert patched!=local and b'"58278"' in patched
    cfg.write_bytes(local)
    for profile,nvidia,expected in [('pascal',True,patched),('rt_off',True,patched),
                                    ('rt_off',False,local),('native_rt',True,local),
                                    ('rt_off_native',False,local)]:
        p.install(game,profile=profile,nvidia=nvidia)
        assert cfg.read_bytes()==expected
        p.restore(game)
        assert cfg.read_bytes()==local and not p.STATE.exists()
    p.install(game)
    cfg.write_bytes(local+b'// external change')
    try:
        p.restore(game)
    except RuntimeError as exc:
        assert 'External changes' in str(exc) and cfg.read_bytes()==local+b'// external change'
    else:
        raise AssertionError('overwrote an external edit')
    cfg.write_bytes(patched)
    p.restore(game)
    assert cfg.read_bytes()==local
    for bad in (local+b'rgl_showHAGSStartupWarning 0',local+b'rgl_unknown 1'):
        cfg.write_bytes(bad)
        try:
            p.install(game)
        except p.launcher_config.ConfigError:
            assert cfg.read_bytes()==bad and not p.STATE.exists()
            assert old[:2]==[p.digest(game/n) for n in (p.DLL,p.REAL)]
        else:
            raise AssertionError('accepted invalid settings')
    cfg.write_bytes(clean)
    print('PASS local settings, byte-exact restore, external changes and invalid configs')
    (game/p.DLL).write_bytes(b'unknown')
    try:
        p.install(game)
    except RuntimeError:
        assert (game/p.DLL).read_bytes()==b'unknown' and not p.STATE.exists()
    else:
        raise AssertionError('accepted unknown DLL')
    print('PASS clean install, third-party rollback, unknown DLL refusal')
    test=root/'build/portable-channel-test.exe'
    source=next((research/'logs/batch').glob('*-aabfab81.spv'))
    output=research/'build/batch'/source.name
    for attempt in range(3):
        proc=[]
        def start():
            proc.append(subprocess.Popen([test,source,output]))
        p.busy=lambda: len(events)<3 or proc[0].poll() is None
        events=[]
        p.serve(start,lambda *args:events.append(args),fast=attempt!=2)
        assert ("running",1,int(attempt!=0),0) in events, events
        assert ("summary",int(attempt==1),int(attempt==2),int(attempt==0),0) in events, events
        assert not list(p.tr.queue.iterdir())
        assert proc[0].wait()==0
    assert len(Path("evidence/local.jsonl").read_text().splitlines())==1
    p.prepare()
    cached=next(p.tr.target.glob("*.spv"))
    cached.write_bytes(bytes(cached.stat().st_size))
    p.prepare()
    with p.preload.session(p.tr) as (n,hits):
        assert n==hits()==0
    print("PASS cold, memory, disk, cleanup, corrupted cache rejected")
    p.prepare('rt_off')
    assert not p.tr.known and p.tr.raster
    assert p.tr.target==Path('build/amd2')
    assert p.tr.logfile==Path('evidence/amd2.jsonl')
    p.prepare('pascal')
    assert p.tr.known and not p.tr.raster
    print("PASS isolated profile caches after cwd change")
    os.chdir(root)
