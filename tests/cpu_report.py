from pathlib import Path
import ctypes, json, sys, tempfile
sys.path.insert(0, 'tools')
import rtstats

with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    queue=Path(tmp)/'build/channel-v3'
    queue.mkdir(parents=True)
    dest=Path(tmp)/'evidence/cpu-lab-4.json'
    with rtstats.session(queue) as s:
        f=ctypes.c_int64()
        assert ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(f))
        words=[3,5,0,0,1200,5,0,0]+[0]*12+[310,900,5,f.value//1000]
        assert len({rtstats.fma_name(i) for i in range(240)})==240
        words+=[300,f.value//2000,f.value//10000,f.value//5000,4,f.value//10000,
                f.value//2500,2,1,f.value//2500]+[0]*240
        words[34+12*8+2]=42
        words[34+29*8+4]=12
        rtstats.CPU.pack_into(s.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size,*words)
        s.progress(queue,0)
        s.progress(queue,4)
        d=json.loads(dest.read_text())
        assert d['phase']=='running' and d['mode']=='avx_fallback'
        assert d['emulated_fma3']==1200 and d['avoided_fma_exceptions']==900
        assert d['exception_calls']==310 and d['handler_samples']==5
        assert abs(d['mean_sampled_handler_us']-200)<1 and len(d['recent_samples'])==1
        assert d['decode_cache']['hits']==300 and d['decode_cache']['hit_percent']==96.77
        assert abs(d['decode_cache']['mean_hit_lookup_us']-25)<1
        assert abs(d['mean_stage_us']['lookup']-100)<1
        assert abs(d['mean_stage_us']['fma_math']-40)<1
        assert abs(d['peak_handler_us']-400)<1 and d['samples_over_100us']==2
        assert d['top_sampled_fma_forms']=={'VFMADD213PS xmm mem':42,'VFNMSUB231SD xmm reg':12}
        s.progress(queue,11)
    d=json.loads(dest.read_text())
    assert d['phase']=='finished' and len(d['recent_samples'])==3
    assert d['min_available_ram_mb']==min(i['available_ram_mb'] for i in d['recent_samples'])
    print('PASS sampled timing, counter offsets, refresh, available RAM and final history')
