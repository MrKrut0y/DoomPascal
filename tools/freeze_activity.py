"""Numeric Windows counters for the game. No handles to suspend or modify threads."""
import ctypes as c
from ctypes import wintypes as w
import threading
from collections import Counter
from freeze_system import D,H,k

U=c.c_ulonglong
P=c.POINTER
class IO(c.Structure):
    _fields_=[(n,U) for n in ('reads','writes','other','read_bytes','write_bytes','other_bytes')]

class Thread(c.Structure):
    _fields_=[(n,D) for n in ('size','usage','tid','pid','base','delta','flags')]

class WaitNode(c.Structure):
    # WAITCHAIN_NODE_INFO x64. The union is 272 bytes, aligned to eight.
    # Never copy lock names into a report.
    _fields_=[('kind',D),('status',D),('payload',U*34)]

def bind(dll,name,ret,*args):
    fn=getattr(dll,name)
    fn.argtypes=list(args)
    fn.restype=ret
    return fn

io=bind(k,'GetProcessIoCounters',w.BOOL,H,P(IO))
image=bind(k,'QueryFullProcessImageNameW',w.BOOL,H,D,w.LPWSTR,P(D))
snapshot=bind(k,'CreateToolhelp32Snapshot',H,D,D)
first=bind(k,'Thread32First',w.BOOL,H,P(Thread))
more=bind(k,'Thread32Next',w.BOOL,H,P(Thread))
open_thread=bind(k,'OpenThread',H,D,w.BOOL,D)
owner=bind(k,'GetProcessIdOfThread',D,H)
thread_time=bind(k,'GetThreadTimes',w.BOOL,H,P(U),P(U),P(U),P(U))
process_time=bind(k,'GetProcessTimes',w.BOOL,H,P(U),P(U),P(U),P(U))
adv=c.WinDLL('advapi32',use_last_error=True)
open_wait=bind(adv,'OpenThreadWaitChainSession',H,D,c.c_void_p)
close_wait=bind(adv,'CloseThreadWaitChainSession',None,H)
chain=bind(adv,'GetThreadWaitChain',w.BOOL,H,c.c_size_t,D,D,P(D),P(WaitNode),P(w.BOOL))
KINDS=('unknown','critical_section','message','mutex','alpc','com','thread_wait',
       'process_wait','thread','activation','unknown','socket','smb')

def times(fn,h):
    start,end,kernel,user=U(),U(),U(),U()
    if fn(h,c.byref(start),c.byref(end),c.byref(kernel),c.byref(user)) and not end.value:
        return start.value,kernel.value+user.value

def sample_threads(pid):
    snap=snapshot(4,0)  # TH32CS_SNAPTHREAD
    if snap==c.c_void_p(-1).value:return {}
    rows={}
    try:
        entry=Thread()
        entry.size=c.sizeof(entry)
        ok=first(snap,c.byref(entry))
        while ok:
            if entry.pid==pid:
                handle=open_thread(0x800,False,entry.tid)
                if handle:
                    try:
                        stamp=times(thread_time,handle) if owner(handle)==pid else None
                        if stamp:rows[entry.tid]=stamp
                    finally:k.CloseHandle(handle)
            entry.size=c.sizeof(entry)
            ok=more(snap,c.byref(entry))
    finally:k.CloseHandle(snap)
    return rows

def get_chains(pid,ids,at):
    result=dict(ms=at,checked=0,chains=[])
    session=open_wait(0,None)
    if not session:
        result['unavailable']=c.get_last_error()
        return result
    failures=Counter()
    try:
        for tid in ids:
            count=D(16)
            nodes=(WaitNode*16)()
            cycle=w.BOOL()
            if not chain(session,0,0,tid,c.byref(count),nodes,c.byref(cycle)):
                failures[c.get_last_error()]+=1
                continue
            if not count.value or nodes[0].kind!=8 or nodes[0].payload[0]&0xffffffff!=pid:
                continue
            result['checked']+=1
            if count.value==1 and not cycle.value:continue
            path=[]
            for node in nodes[:count.value]:
                kind=KINDS[node.kind] if node.kind<len(KINDS) else 'unknown'
                if node.kind==8:
                    if node.payload[0]&0xffffffff!=pid:
                        path.append(['external'])
                        break
                    path.append([kind,node.status,node.payload[0]>>32])
                else:path.append([kind,node.status])
            result['chains'].append(dict(tid=tid,cycle=bool(cycle.value),path=path))
    finally:close_wait(session)
    if failures:result['errors']=dict(failures)
    return result

class Activity:
    def __init__(self):
        self.identity=None
        self.previous=None
        self.threads={}
        self.last_thread=None
        self.worker=None
        self.result=None
        self.last_wait=-10000
        self.episode=None
        self.offset=0

    def waits(self,pid,ids,at):
        try:self.result=get_chains(pid,ids,at)
        except Exception:self.result=dict(ms=at,unavailable=True)

    def sample(self,pid,at,pause,priority):
        if not pid:return {}
        h=k.OpenProcess(0x1000,False,pid)
        if not h:return {'unavailable':True}
        try:
            name=c.create_unicode_buffer(32768)
            size=D(len(name))
            if not image(h,0,name,c.byref(size)) or name.value.rsplit('\\',1)[-1].lower()!='doomthedarkages.exe':
                return {'unavailable':True}
            proc=times(process_time,h)
            if not proc:return {'unavailable':True}
            ident=(pid,proc[0])
            if self.identity and self.identity!=ident:return {'unavailable':True}
            self.identity=ident
            counts=IO()
            raw=dict(cpu=proc[1])
            if io(h,c.byref(counts)):
                raw.update({n:getattr(counts,n) for n in ('reads','writes','read_bytes','write_bytes')})
        finally:k.CloseHandle(h)
        out={}
        if self.previous:
            prev,values=self.previous
            out['interval_ms']=at-prev
            for key in raw.keys() & values.keys():
                delta=raw[key]-values[key]
                if delta>=0:
                    if key=='cpu':out['cpu_ms']=round(delta/10000,2)
                    else:out[key]=delta
        self.previous=at,raw
        # Enumerate only at a low rate during gameplay and once per second on stalls.
        if self.last_thread is None or at-self.last_thread>=(900 if pause>=1000 else 5000):
            rows=sample_threads(pid)
            out['threads']=len(rows)
            if self.last_thread is not None:
                out['thread_interval_ms']=at-self.last_thread
                diff=[]
                for tid,(born,total) in rows.items():
                    old=self.threads.get(tid)
                    if old and old[0]==born and total>old[1]:
                        diff.append([tid,round((total-old[1])/10000,2)])
                out['top_cpu']=sorted(diff,key=lambda x:-x[1])[:8]
            self.last_thread=at
            self.threads=rows
        if pause<8000:
            self.episode=None
        elif self.threads:
            if self.episode is None:
                self.episode=at
                self.offset=0
            if not self.worker or not self.worker.is_alive():
                if self.result and self.result['ms']>=self.episode:out['waits']=self.result
                self.result=None
                if at-self.last_wait>=5000:
                    group=list(self.threads)
                    group=group[self.offset:]+group[:self.offset]
                    ids=list(dict.fromkeys([i for i in priority if i in self.threads]+group))[:64]
                    self.offset=(self.offset+max(1,64-len(priority)))%len(group)
                    self.last_wait=at
                    # A slow Windows wait query must not block the recorder or restoration.
                    self.worker=threading.Thread(target=self.waits,args=(pid,ids,at),daemon=True)
                    self.worker.start()
        return out
