"""Only include fault metadata from the game process that ran during this session."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import io, json, os, struct, sys, tempfile, time, zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import crash_info, freeze_loss, issue_report

now=int(time.time())
stamp=datetime.fromtimestamp(now,timezone.utc).isoformat()
def event(named=True, pid=45, started=now-1):
    values=[('AppName','DOOMTheDarkAges.exe'),('AppVersion','1'),('AppTimeStamp','1'),
            ('ModuleName',r'C:\Private\demo.dll'),('ModuleVersion','1'),('ModuleTimeStamp','1'),
            ('ExceptionCode','c0000005'),('FaultingOffset','42'),('ProcessId','0x2d')]
    fields=''.join((f'<Data Name="{k}">' if named else '<Data>')+v+'</Data>' for k,v in values)
    return freeze_loss.event(f'<Event><System><Provider Name="Application Error"/><EventID>1000</EventID>'
        f'<TimeCreated SystemTime="{stamp}"/></System><EventData>{fields}</EventData></Event>',started,pid)

assert event()==event(False)
assert event()['module']=='demo.dll' and event()['exception']=='0xC0000005'
assert not event(pid=46) and not event(started=now+1) and not event(pid=0)
assert 'module' not in crash_info.failure(1,'private info.txt','event1000')
with tempfile.TemporaryDirectory() as name,patch.dict(os.environ,TEMP=name):
    root=Path(name)
    data=bytearray(1024)
    def write(offset,fmt,*args):
        struct.pack_into('<'+fmt,data,offset,*args)
    write(0,'4s5I',b'MDMP',0xa793,3,32,0,now)
    write(32,'9I',15,24,80,6,168,104,4,220,272)
    write(80,'III',24,1,45)
    write(112,'IIQQ',0xc0000005,0,0,0x2001)
    write(272,'I',2)
    for i,base in enumerate(('DOOMTheDarkAges.exe','demo.dll')):
        rva=512+128*i
        write(276+108*i,'QIIII',4096*(i+1),1024,0,0,rva)
        raw=('C:/Private/'+base).encode('utf-16-le')
        write(rva,'I',len(raw))
        data[rva+4:rva+4+len(raw)]=raw
    path=root/'TitanSteam123.dmp'
    path.write_bytes(data)
    fault=crash_info.recent_dump(45,now-1)
    assert fault==dict(exception='0xC0000005',module='demo.dll',source='bugsplat'),fault
    assert not crash_info.recent_dump(44,now-1) and not crash_info.recent_dump(45,now+2)
    for offset in (0,32,44,56,84,512,538):
        broken=data.copy()
        broken[offset:offset+4]=(b'\0' if offset==84 else b'\xff')*4
        path.write_bytes(broken)
        assert not crash_info.recent_dump(45,now-1),offset
    path.write_bytes(data[:120])
    assert not crash_info.recent_dump(45,now-1)
    (root/'evidence').mkdir()
    run=issue_report.Run(root,'0.6.4-beta','gpu.txt','Steam',True,False)
    (root/'evidence/freeze-064.json').write_text(json.dumps(dict(crash=fault,game_exit='0x00000025')))
    result=run.collect('finished')
    assert result['game_exit']=='0x00000025'
    with zipfile.ZipFile(io.BytesIO(issue_report.archive(result))) as z:
        assert b'0xC0000005 in demo.dll' in z.read('system.txt')
        assert json.loads(z.read('freeze.json'))['crash']==fault
        assert all(not n.endswith('.dmp') and b'Private' not in z.read(n) for n in z.namelist())
print('PASS named and classic Windows events, PID, timestamps, synthetic BugSplat, malformed dumps, report ZIP')
