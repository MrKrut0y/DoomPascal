"""Isolated Windows transaction and live channel checks. Supply the research workspace as argv[1]."""
from pathlib import Path
import os, shutil, sys, tempfile, subprocess, time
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
