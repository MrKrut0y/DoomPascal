from pathlib import Path
import ctypes, json, sys, tempfile
sys.path.insert(0, 'tools')
import rtstats

with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    queue=Path(tmp)/'build/channel-v3'
    queue.mkdir(parents=True)
    dest=Path(tmp)/'evidence/cpu-lab-3.json'
    with rtstats.session(queue) as s:
        f=ctypes.c_int64()
        assert ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(f))
        words=[3,5,0,0,1200,5,0,0]+[0]*12+[310,900,5,f.value//1000]
        rtstats.CPU.pack_into(s.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size,*words)
        s.progress(queue,0)
        s.progress(queue,4)
        d=json.loads(dest.read_text())
        assert d['phase']=='running' and d['mode']=='avx_fallback'
        assert d['emulated_fma3']==1200 and d['avoided_fma_exceptions']==900
        assert d['exception_calls']==310 and d['handler_samples']==5
        assert abs(d['mean_sampled_handler_us']-200)<1 and len(d['recent_samples'])==1
        s.progress(queue,11)
    d=json.loads(dest.read_text())
    assert d['phase']=='finished' and len(d['recent_samples'])==3
    assert d['min_available_ram_mb']==min(i['available_ram_mb'] for i in d['recent_samples'])
    print('PASS sampled timing, counter offsets, refresh, available RAM and final history')
