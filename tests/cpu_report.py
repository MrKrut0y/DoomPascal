from pathlib import Path
import ctypes, json, os, sys, tempfile
sys.path.insert(0, 'tools')
import rtstats, io, zipfile, issue_report

if hasattr(rtstats.kernel,'SetThreadDescription'):
    import threading
    found=[]
    def label_test():
        k=rtstats.kernel
        if k.SetThreadDescription(ctypes.c_void_p(-2),'WwiseAudio demo')>=0:
            found.append(rtstats.thread_hint(os.getpid(),k.GetCurrentThreadId()))
    t=threading.Thread(target=label_test)
    t.start()
    t.join()
    assert found==['audio_name_match'],found

with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    queue=Path(tmp)/'build/channel-v3'
    queue.mkdir(parents=True)
    dest=Path(tmp)/'evidence/cpu-064.json'
    report=issue_report.Run(Path(tmp),'0.6.4-beta','gpu-check.txt','Direct',False,True)
    with rtstats.options("rt_off","auto",True,True,True), rtstats.session(queue) as s:
        f=ctypes.c_int64()
        assert ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(f))
        words=[3,5,0,0,1200,5,0,0]+[0]*12+[310,900,5,f.value//1000]
        assert len({rtstats.fma_name(i) for i in range(240)})==240
        words+=[300,f.value//2000,f.value//10000,f.value//5000,4,f.value//10000,
                f.value//2500,2,37,11]+[0]*240+[17,3]+[2,1,0,1,0,3,1,2,15,os.getpid(),53]+[0]*7
        words+=[33,7,5,121,22,3,1210,2130]
        words[34+12*8+2]=42
        words[34+29*8+4]=12
        rtstats.CPU.pack_into(s.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size,*words)
        rtstats.THREAD.pack_into(s.view,rtstats.THREAD_OFFSET,387654,5,21,f.value//1000,f.value//2500,2,7,3)
        from unittest.mock import patch
        with patch.object(rtstats,'thread_hint',return_value='audio_name_match'):
            s.progress(queue,0)
        s.progress(queue,4)
        d=json.loads(dest.read_text())
        assert d['phase']=='running' and d['mode']=='avx_fallback'
        assert d['sampled_block_fma']==121 and d['sampled_saved_reads']==22 and d['sampled_new_fma_links']==3
        assert d['emulated_vcvtps2ph']==1210 and d['emulated_vcvtph2ps']==2130
        assert d['emulated_fma3']==1200 and d['avoided_fma_exceptions']==900
        assert d["fma_links_across_sse"]==53
        assert d['exception_calls']==310 and d['handler_samples']==5
        assert abs(d['mean_sampled_handler_us']-200)<1 and len(d['recent_samples'])==1
        assert d['decode_cache']['hits']==300 and d['decode_cache']['hit_percent']==96.77
        assert d['decode_cache']['split_hits']==15 and d['decode_cache']['fill_results']['full']==3
        assert rtstats.game_activity(0)==(None,None)
        assert abs(d['decode_cache']['mean_hit_lookup_us']-25)<1
        assert d['sampled_packed_fma']==37 and d['sampled_fma_after_register_gap']==8
        assert d['sampled_fma_after_memory_gap']==3 and d['avoided_avx2_exceptions']==17
        assert d['sampled_fma_total']==54 and 'rechecks' not in d['decode_cache']
        assert abs(d['decode_cache']['mean_miss_lookup_us']-400)<1
        assert abs(d['mean_stage_us']['lookup']-100)<1
        assert abs(d['mean_stage_us']['fma_math']-40)<1
        assert abs(d['peak_handler_us']-400)<1 and d['samples_over_100us']==2
        assert d['top_sampled_fma_forms']=={'VFMADD213PS xmm mem':42,'VFNMSUB231SD xmm reg':12}
        import struct
        for i in range(15):
            struct.pack_into('<Q',s.view,8,100+i*i)
            struct.pack_into('<Q',s.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size+281*8,3+i)
            struct.pack_into("<Q",s.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size+286*8,53+7*i)
            s.track_window(10+i)
        assert s.intervals[-1]["fma_links_across_sse"]==7
        assert s.intervals[-1]['cache_fills']=={'full':1}
        assert s.intervals[-1]['game_cpu_cores'] is not None
        s.track_window(25)
        assert len(s.slow)==12 and s.slow[0]['presents']==0 and s.slow[1]['presents']==1
        s.progress(queue,26)
    d=json.loads(dest.read_text())
    assert d['phase']=='finished' and len(d['recent_samples'])==3
    assert len(d['slow_present_windows'])==12
    assert d['recent_windows'][-1]['presents']==0
    assert 'pid' not in json.dumps(d)
    assert d['min_available_ram_mb']==min(i['available_ram_mb'] for i in d['recent_samples']+d['recent_windows'])
    assert d['extended_fma_links']==33 and d['chains_over_16']==7 and d['chains_at_32']==5
    info=report.collect('restored')
    info['cpu_test']='13/13 PASS'
    with zipfile.ZipFile(io.BytesIO(issue_report.archive(info))) as z:
        counts=json.loads(z.read('cpu.json'))
        row=counts['sampled_threads']['threads'][0]
        assert row['hint']=='audio_name_match' and row['fast_reads']==7 and row['checked_reads']==3
        assert row['samples']==5 and row['mean_us']==200 and row['peak_us']==400
        assert '387654' not in json.dumps(counts)
        assert counts['emulated_vcvtps2ph']==1210 and counts['emulated_vcvtph2ps']==2130
        assert b'CPU test 13/13 PASS' in z.read('system.txt')
    print('PASS integrated CPU counters and test status in report ZIP')
    print('PASS sampled timing, counter offsets, refresh, available RAM and final history')
