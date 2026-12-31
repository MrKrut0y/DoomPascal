"""Replay verified shader pairs from the local cache in a disposable test folder."""
import threading,os,sys,subprocess,tempfile,shutil,time,json
from pathlib import Path
root=Path.cwd()
sys.path.insert(0,str(root/'tools'))
data=Path(os.environ['LOCALAPPDATA'])/'DoomPascalAlpha1'
with tempfile.TemporaryDirectory(dir=root/'build') as sandbox:
    os.environ['LOCALAPPDATA']=sandbox
    import pascal as p
    p.HOME.mkdir()
    p.ROOT=root/'build/payload'
    os.chdir(p.HOME)
    Path('evidence').mkdir()
    shutil.copyfile(data/'evidence/local.jsonl',Path('evidence/local.jsonl'))
    p.prepare()
    assert p.tr.known
    pairs=[]
    for sha in sorted(p.tr.known):
        src=p.tr.cache/f'module-{sha}.spv'
        dst=p.tr.target/src.name
        if not (data/src).exists() or not (data/dst).exists():
            continue
        for f in (src,dst):
            shutil.copyfile(data/f,f)
        pairs.append((str(src),str(dst)))
    assert len(pairs)>0
    exe=root/'build/portable-channel-test.exe'
    for fast in (False,True):
        p.prepare()
        timing=[]
        def run_batches():
            started=time.perf_counter()
            for i in range(0,len(pairs),100):
                args=[x for pair in pairs[i:i+100] for x in pair]
                subprocess.run([exe,*args],check=True)
            timing.append(time.perf_counter()-started)
        thread=threading.Thread(target=run_batches)
        first=[True]
        def busy():
            if first[0]:
                first[0]=False
                return True
            return thread.is_alive()
        p.busy=busy
        p.serve(thread.start,fast=fast,prepared=True)
        thread.join()
        assert timing
        print('local replay seconds',round(timing[0],3))
        metrics=json.loads(Path('evidence/last-session-lab10.json').read_text())
        print(metrics,flush=True)
        assert metrics['processed']==len(pairs)
        assert metrics['memory_hits' if fast else 'file_hits']==len(pairs)
    os.chdir(root)
