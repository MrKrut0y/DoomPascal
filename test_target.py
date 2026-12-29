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
            assert a['eligible']==a['entered']==a['returned']==2 and a['nonzero']==1
            assert a['applied']==[2,1,0,0][mode-1] and a['fragment_failures']==int(mode==2)
            g=pipeline_trace.report(*stats.graphics_log())
            assert g['failed']==1 and g['successful']==2 and len(g['target_calls'])==2
            if mode==2:assert g['target_calls'][1]['target_action']=='original_after_failure'
print('PASS production pair, cleanup, fallback and error reporting')
