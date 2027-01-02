"""Vulkan error chronology, filtered Windows events and optional NVIDIA samples."""
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime
from pathlib import Path
import os, struct, threading, time
from xml.etree import ElementTree

import crash_info
import rtstats
from freeze_apis import NAMES

def snapshot(view,start):
    offset=rtstats.LOSS_OFFSET
    header=struct.unpack_from('<8q',view,offset)
    state,stamp,api,tid,duration,queries,sleeps,last=header
    if state!=1 or not 0<=api<len(NAMES):return None
    history=[]
    for seq in range(max(1,last-rtstats.LOSS_ROWS+1),last+1):
        pos=offset+64+((seq-1)%rtstats.LOSS_ROWS)*48
        nr,end,index,thread,ms,result=struct.unpack_from('<6q',view,pos)
        if nr!=seq or end>stamp or not 0<=index<len(NAMES):continue
        if struct.unpack_from('<q',view,pos)[0]!=seq:continue
        history.append([end-start,NAMES[index],thread,ms,result])
    return dict(code=-4,first_api=NAMES[api],ms=stamp-start,thread=tid,call_ms=duration,
                query_lost=queries,query_backoffs=sleeps,
                recent_format='end_ms,api,thread,call_ms,result',recent=history)

def classify(totals,detail=None):
    # Older reports contain only the last negative result per function.
    lost=[name for name,row in totals.items() if row[4] and row[5]==-4]
    if not lost and not detail:return None
    return dict(detail or {},code=-4,observed_on=lost)

def event(xml,started,pid):
    root=ElementTree.fromstring(xml)
    system=root.find('{*}System')
    name=system.find('{*}Provider').get('Name')
    code=int(system.findtext('{*}EventID'))
    stamp=system.find('{*}TimeCreated').get('SystemTime')
    at=round((datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp()-started)*1000)
    if at<0:return None
    if (name,code) in (('Display',4101),('nvlddmkm',153),('nvlddmkm',14)):
        return dict(ms=at,provider=name,id=code)
    nodes=root.findall('./{*}EventData/{*}Data')
    if (name,code)==('Application Error',1000):
        fault=crash_info.application_error(nodes,pid)
        return dict(ms=at,provider=name,id=code,**fault) if fault else None
    if (name,code)!=('Windows Error Reporting',1001):return None
    fields={d.get('Name'):d.text for d in nodes}
    if len(nodes)>=10 and all(not d.get('Name') for d in nodes):
        # Classic Windows 10 WER events store unnamed insertion strings.
        fields=dict(EventName=nodes[2].text,P1=nodes[5].text,P5=nodes[9].text)
    if fields.get('EventName')!='LiveKernelEvent' or fields.get('P1') not in ('141','117','142'):return None
    return dict(ms=at,provider='WER',id=1001,live_kernel=fields['P1'],
                parameter4_matches_pid=bool(pid and (fields.get('P5') or '').lower()==format(pid,'x')))

def events(started,pid):
    # Return only filtered metadata, never event messages or file paths.
    dll=c.WinDLL('wevtapi',use_last_error=True,winmode=0x800)
    H,D=w.HANDLE,w.DWORD
    def bind(name,ret,*args):
        fn=getattr(dll,name)
        fn.argtypes=args
        fn.restype=ret
        return fn
    query=bind('EvtQuery',H,H,w.LPCWSTR,w.LPCWSTR,D)
    fetch=bind('EvtNext',w.BOOL,H,D,c.POINTER(H),D,D,c.POINTER(D))
    render=bind('EvtRender',w.BOOL,H,H,D,D,H,c.POINTER(D),c.POINTER(D))
    close=bind('EvtClose',w.BOOL,H)
    found=[]
    unavailable=[]
    since=max(0,int((time.time()-started)*1000)+1000)
    # Prioritize the game fault. A filtered EvtNext can need over 100 ms
    # even with no matches on an otherwise healthy local Windows log.
    for log,flt in [('Application','EventID=1000 or EventID=1001'),
                    ('System','EventID=4101 or EventID=153 or EventID=14')]:
        h=query(None,log,f'*[System[({flt}) and TimeCreated[timediff(@SystemTime) <= {since}]]]',0x201)
        if not h:
            unavailable.append(log)
            continue
        try:
            item=H()
            used,count=D(),D()
            buf=c.create_unicode_buffer(65536)
            for _ in range(64):
                if not fetch(h,1,c.byref(item),450,0,c.byref(count)):
                    if c.get_last_error()!=259:unavailable.append(log)
                    break
                try:
                    if render(None,item,1,c.sizeof(buf),buf,c.byref(used),c.byref(count)):
                        row=event(buf.value,started,pid)
                        if row:found.append(row)
                    elif log not in unavailable:unavailable.append(log)
                finally:close(item)
        finally:close(h)
    return dict(records=sorted(found,key=lambda r:r['ms'])[-32:],unavailable=unavailable)

class Util(c.Structure):
    _fields_=[('gpu',c.c_uint),('memory',c.c_uint)]

def nv_samples(stop,publish):
    # The driver may stop responding during a TDR. This worker never holds the
    # report lock or a reference to the shared Vulkan mapping.
    path=Path(os.environ['SystemRoot'])/'System32'/'nvml.dll'
    if not path.is_file():return
    nv=c.WinDLL(str(path),winmode=0x900)
    if nv.nvmlInit_v2()!=0:return
    try:
        num=c.c_uint()
        handle=c.c_void_p()
        if nv.nvmlDeviceGetCount_v2(c.byref(num)) or num.value!=1:return
        if nv.nvmlDeviceGetHandleByIndex_v2(0,c.byref(handle)):return
        while not stop.is_set():
            values={}
            for key,func in (('temperature_c','nvmlDeviceGetTemperature'),
                             ('graphics_mhz','nvmlDeviceGetClockInfo'),
                             ('gpu_pct','nvmlDeviceGetUtilizationRates'),
                             ('encoder_pct','nvmlDeviceGetEncoderUtilization')):
                fn=getattr(nv,func,None)
                if not fn:continue
                v=c.c_uint()
                if key=='gpu_pct':
                    u=Util()
                    if not fn(handle,c.byref(u)):values[key]=u.gpu
                elif key=='encoder_pct':
                    period=c.c_uint()
                    if not fn(handle,c.byref(v),c.byref(period)):values[key]=v.value
                elif not fn(handle,0,c.byref(v)):values[key]=v.value
            publish(values)
            stop.wait(1)
    finally:nv.nvmlShutdown()

class Observer:
    def __init__(self):
        self.started=time.time()
        self.stop=threading.Event()
        self.nv=None
        self.windows=None
        self.worker=None
        self.next_check=0
    def start(self):
        def publish(data):
            self.nv=(time.monotonic(),data)
        def run():
            try:nv_samples(self.stop,publish)
            except (OSError,AttributeError,ValueError):pass
        threading.Thread(target=run,daemon=True).start()
    def gpu(self):
        sample=self.nv
        if not sample:return None
        stamp,data=sample
        return dict(data,age_ms=round((time.monotonic()-stamp)*1000))
    def refresh(self,pid,ms,final=False):
        if not final and ms<self.next_check:return
        def run():
            try:self.windows=events(self.started,pid)
            except Exception:self.windows=dict(records=[],unavailable=['System','Application'])
        if final and self.worker and self.worker.is_alive():self.worker.join(.3)
        if not self.worker or not self.worker.is_alive():
            self.next_check=ms+10000
            self.worker=threading.Thread(target=run,daemon=True)
            self.worker.start()
        if final:self.worker.join(1.4)
