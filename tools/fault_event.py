"""Optional Windows Application Error metadata for the game process of this run."""
import ctypes as c
from datetime import datetime
import re
from xml.etree import ElementTree as ET

def decode(xml, pid, start):
    event = ET.fromstring(xml)
    stamp = event.find('./{*}System/{*}TimeCreated')
    if stamp is None or datetime.fromisoformat(stamp.attrib['SystemTime']).timestamp() < start:
        return None
    data = {v.get('Name'):v.text or '' for v in event.findall('./{*}EventData/{*}Data')}
    if data.get('AppName','').lower() != 'doomthedarkages.exe':
        return None
    if int(data.get('ProcessId','0'),0) != pid:
        return None
    name=data.get('ModuleName','')
    if not re.fullmatch(r'[A-Za-z0-9_.+-]{1,96}',name):
        name='unknown'
    result=dict(status='event_1000',module=name)
    for k,label in (('ExceptionCode','exception'),('FaultingOffset','offset')):
        value=data.get(k,'').lower().removeprefix('0x')
        if re.fullmatch('[0-9a-f]{1,16}',value):
            result[label]='0x'+value
    return result

def lookup(pid,start):
    if not pid:
        return dict(status='no_game_pid')
    try:
        api=c.WinDLL('wevtapi.dll',winmode=0x800)
        handle,num,string=c.c_void_p,c.c_uint32,c.c_wchar_p
        ref=c.POINTER(num)
        api.EvtQuery.argtypes=[handle,string,string,num]
        api.EvtQuery.restype=handle
        api.EvtNext.argtypes=[handle,num,c.POINTER(handle),num,num,ref]
        api.EvtRender.argtypes=[handle,handle,num,num,handle,ref,ref]
        api.EvtClose.argtypes=[handle]
        query="*[System[Provider[@Name='Application Error'] and EventID=1000 and TimeCreated[timediff(@SystemTime) <= 120000]]]"
        q=api.EvtQuery(None,'Application',query,0x201)
        if not q:
            return dict(status='unavailable')
        try:
            for _ in range(16):
                item,got=handle(),num()
                if not api.EvtNext(q,1,c.byref(item),100,0,c.byref(got)):
                    break
                try:
                    buf=c.create_unicode_buffer(32768)
                    used,props=num(),num()
                    if api.EvtRender(None,item,1,c.sizeof(buf),buf,c.byref(used),c.byref(props)):
                        match=decode(buf.value,pid,start)
                        if match:return match
                finally:api.EvtClose(item)
        finally:api.EvtClose(q)
        return dict(status='not_found')
    except Exception:
        return dict(status='unavailable')
