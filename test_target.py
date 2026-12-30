import os, tempfile, shutil, sys, subprocess, time
from pathlib import Path
sys.path.insert(0,'tools')
from fault_event import decode,lookup
xml="""<Event xmlns="test"><System><TimeCreated SystemTime="2026-12-29T12:22:33.0000000Z"/></System>
<EventData><Data Name="AppName">DOOMTheDarkAges.exe</Data><Data Name="ProcessId">0x2a</Data>
<Data Name="ModuleName">example.dll</Data><Data Name="FaultingOffset">ff</Data>
<Data Name="ExceptionCode">c0000005</Data><Data Name="ModulePath">private</Data></EventData></Event>"""
assert decode(xml,42,0)==dict(status='event_1000',module='example.dll',offset='0xff',exception='0xc0000005')
assert not decode(xml,43,0) and not decode(xml,42,2e9) and not decode(xml.replace('DOOM','OTHER'),42,0)
assert lookup(os.getpid(),time.time())['status']=='not_found'
print('PASS Windows event metadata and process/time filters')
with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    import rtstats,pipeline_trace
    base=Path(tmp)
    q=base/'DoomPascalAlpha1/build/channel-v3'
    q.mkdir(parents=True)
    exe=base/'DOOMTheDarkAges.exe'
    shutil.copyfile(Path(os.environ['WINDIR'])/'System32/vulkan-1.dll',base/'vulkan-1_real.dll')
    subprocess.run(['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include','tests/target.cpp','build/libreal.a','-o',exe],check=True)
    for mode in (1,2,3,4):
        with rtstats.session(q,mode=mode) as stats:
            subprocess.run([exe],cwd=base,timeout=12,check=True)
            a=stats.lab()['target']
            print(mode,a,flush=True)
            watch=stats.lab()['startup_watch']
            assert watch['enabled'] and watch['access_violations']==2 and watch['last_access']=='execute' and watch['execute_target']=='null'
            assert watch['trace_cutoff']==254094
            f=stats.flight()
            assert f['frozen'] and f['cutoff']==254094 and f['thread']==watch['last_thread']
            assert f['counts']['vkResetFences']==120000 and f['counts']['vkCreateImage']==3000
            assert len(f['on_fault_thread'])==64 and not f['lost_thread_calls']
            assert f['on_fault_thread'][-2]['api']=='vkDeviceWaitIdle'
            assert f['on_fault_thread'][-2]['result']==0
            assert f['on_fault_thread'][-1]['api']=='vkResetCommandPool'
            assert 'result' not in f['on_fault_thread'][-1]
            assert not f['milestones']['vkAcquireNextImageKHR']
            assert f['lookups']['rejected_names']==1
            assert f['fault_after_idle']['next_call']=='vkResetCommandPool'
            assert f['fault_after_idle']['ordinal']==11 and f['fault_after_idle']['gap_us']>=0
            assert f['lookups']['overflow']==0
            assert f['lookups']['available']==dict(device=['vkTestAvailable'],instance=[])
            windows=f['device_idle_windows']
            assert [w['ordinal'] for w in windows]==list(range(4,12))
            assert all(w['on_fault_thread'] and w['result']==0 for w in windows)
            for w in windows[:-1]:
                assert [v['api'] for v in w['following']]==['vkGetBufferDeviceAddress','vkDeviceWaitIdle']
                assert all(v['result']==0 and v['after_us']>=0 for v in w['following'])
            last=windows[-1]['following']
            assert len(last)==1 and last[0]['api']=='vkResetCommandPool' and 'result' not in last[0]
            assert f['tracked_apis']>220 and f['counts']['vkGetBufferDeviceAddress']==10
            print('PASS idle trace rollover, per-thread follow-up, pending call and available names')
            assert [(e['scope'],e['loader_available'],e['game_available']) for e in f['lookups']['entries']]==[('instance',True,False),('device',False,True)]
            assert all(e['on_fault_thread'] for e in f['lookups']['entries'])
            print('PASS ring at 254094, per-thread isolation, null cutoff, missing/hidden/bridged lookup filtering')
            assert watch['return_hint']['image']=='game' and int(watch['return_hint']['rva'],16)>0
            assert 0<=watch['first_us']<watch['last_us']<=watch['end_us'] and watch['last_thread']
            assert a['eligible']==a['entered']==a['returned']==2 and a['nonzero']==1
            assert a['applied']==0 and a['fragment_failures']==0
            g=pipeline_trace.report(*stats.graphics_log())
            assert g['failed']==1 and g['successful']==2 and len(g['target_calls'])==2
            assert all(c['target_action']=='control' for c in g['target_calls'])
print('PASS unmodified pipelines, null execute diagnosis and error reporting')

s=pipeline_trace.Startup(123,70001)
list(s.read(['startup begin id=70001 tid=123 api=vkResetFences\n',
             'startup end id=70001 result=0\n',
             'startup begin id=70002 tid=123 api=vkDeviceWaitIdle\n']))
x=s.finish()
assert not x['malformed_lines'] and [k['id'] for k in x['last_calls_on_fault_thread']]==[70001]
print('PASS extended startup log and fault cutoff')
