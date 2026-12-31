import os,sys,time,json
from pathlib import Path
sys.path.insert(0,'tools')
import memory_watch as m,rtstats

def real():
    reads=m.PageReads()
    reads.start()
    try:
        before=rtstats.game_activity(os.getpid())[0]
        t=time.monotonic()
        block=bytearray(32*m.MiB)
        for i in range(0,len(block),4096):block[i]=1
        for _ in range(35):
            if reads.snapshot():break
            time.sleep(.1)
        after=rtstats.game_activity(os.getpid())[0]
        data=m.sample(after,before,time.monotonic()-t,reads)
        assert data['game_faults_s']>0 and data['game_private_mb']>=32
        assert data['total_ram_mb']>0 and data['commit_headroom_mb']>=0
        print('PASS 32 MiB process sample',data)
    finally:reads.stop.set()

def simulated():
    reads=m.PageReads()
    reads.last=(time.monotonic()-3,dict(pages_in_s=44))
    assert not reads.snapshot()
    assert not m.sample((7,1,(23,46,15)),(2,1,(10,20,99)),1,reads).get('game_faults_s')
    groups=m.Groups()
    for i,free in enumerate([400,511,512,1023,1024,1200,None]):
        groups.add(dict(available_ram_mb=free,seconds=1,presents=i,exceptions=335000,
                        exceptions_per_second=335000,present_gaps_ms=dict(ge100=1)))
    g=groups.report()
    assert g['lt512_ge300k']['presents_per_second']==.5
    assert g['512_1023']['seconds']==2 and g['ge1024']['seconds']==2
    assert g['all']['seconds']==7 and g['all']['pages_in_s'] is None
    print('PASS boundaries, process changes, missing and stale PDH')

def replay(path):
    rows=json.loads(Path(path).read_text('utf-8-sig'))['recent_windows']
    groups=m.Groups()
    for a,b in zip(rows,rows[1:]):
        if a['foreground'] is True and b['foreground'] is True:groups.add(b)
    for key,v in groups.report().items():
        if key.endswith('ge300k'):print(Path(path).name,key,v)

real()
simulated()
for path in sys.argv[1:]:replay(path)
