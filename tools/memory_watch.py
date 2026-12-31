"""Memory pressure indicators. System page reads are not attributable to a single process."""
import ctypes as c
from ctypes import wintypes as w
import threading, time

MiB=1<<20
class ProcessMemory(c.Structure):
    _fields_=[('size',w.DWORD),('faults',w.DWORD)]+[(s,c.c_size_t) for s in (
        'peak_ws','ws','peak_paged','paged','peak_nonpaged','nonpaged','commit','peak_commit','private')]

class Performance(c.Structure):
    _fields_=[('size',w.DWORD)]+[(s,c.c_size_t) for s in (
        'commit','limit','peak','physical','available','cache','kernel','paged','nonpaged','page_size'
    )]+[(s,w.DWORD) for s in ('handles','processes','threads')]

ps=c.WinDLL('psapi',winmode=0x800)
ps.GetPerformanceInfo.argtypes=[c.POINTER(Performance),w.DWORD]
ps.GetProcessMemoryInfo.argtypes=[w.HANDLE,c.POINTER(ProcessMemory),w.DWORD]

def game(handle):
    info=ProcessMemory()
    info.size=c.sizeof(info)
    if ps.GetProcessMemoryInfo(handle,c.byref(info),info.size):
        return info.ws//MiB,info.private//MiB,info.faults
    return None

def system():
    info=Performance()
    if not ps.GetPerformanceInfo(c.byref(info),c.sizeof(info)):return {}
    return dict(total_ram_mb=info.physical*info.page_size//MiB,
                commit_headroom_mb=(info.limit-info.commit)*info.page_size//MiB)

class Number(c.Structure):
    _fields_=[('status',w.DWORD),('value',c.c_double)]

class PageReads:
    """English PDH paths work with localized Windows. Keep PDH off the launcher loop."""
    def __init__(self):
        self.last=None
        self.stop=threading.Event()
        self.thread=None
    def start(self):
        self.thread=threading.Thread(target=self.worker,daemon=True)
        self.thread.start()
    def worker(self):
        query=w.HANDLE()
        try:
            pdh=c.WinDLL('pdh',winmode=0x800)
            if pdh.PdhOpenQueryW(None,0,c.byref(query)):return
            counters={}
            for key,tail in [('pages_in_s','Pages Input/sec'),('page_reads_s','Page Reads/sec')]:
                handle=w.HANDLE()
                path=c.c_wchar_p('\\Memory\\'+tail)
                if pdh.PdhAddEnglishCounterW(query,path,0,c.byref(handle))==0:
                    counters[key]=handle
            if not counters or pdh.PdhCollectQueryData(query):return
            while not self.stop.wait(1):
                if pdh.PdhCollectQueryData(query):continue
                out={}
                for key,handle in counters.items():
                    num=Number()
                    if not pdh.PdhGetFormattedCounterValue(handle,0x200,None,c.byref(num)):
                        if num.status in (0,1) and 0<=num.value<1e12:out[key]=round(num.value,2)
                if out:self.last=time.monotonic(),out
        except (OSError,AttributeError):pass
        finally:
            if query.value:pdh.PdhCloseQuery(query)
    def snapshot(self):
        pair=self.last
        if not pair:return {}
        age=round(1000*(time.monotonic()-pair[0]))
        return dict(pair[1],page_sample_age_ms=age) if 0<=age<1800 else {}

def sample(current,previous,seconds,reads):
    out=system()
    out.update(reads.snapshot())
    if not current or len(current)<3 or not current[2]:return out
    ws,private,faults=current[2]
    out.update(game_ws_mb=ws,game_private_mb=private)
    if previous and len(previous)>2 and previous[2] and current[0]==previous[0]:
        old_ws,_,old_faults=previous[2]
        out.update(game_ws_delta_mb=ws-old_ws,game_faults_s=round(((faults-old_faults)&0xffffffff)/seconds,1))
    return out

class Groups:
    # Session-wide foreground intervals. Buckets are descriptive, not pass/fail thresholds.
    def __init__(self):
        self.data={}
        self.foreground=[]
    def add(self,r):
        self.foreground.append(r)
        del self.foreground[:-120]
        free=r.get('available_ram_mb')
        ram='unknown' if free is None else 'lt512' if free<512 else '512_1023' if free<1024 else 'ge1024'
        calls=r['exceptions_per_second']
        load='lt200k' if calls<200000 else '200k_299k' if calls<300000 else 'ge300k'
        for key in ('all',ram,ram+'_'+load):
            g=self.data.setdefault(key,dict(seconds=0,frames=0,exceptions=0,gaps=0,halt=0,
                                          page_seconds=0,pages=0,fault_seconds=0,faults=0))
            d=r['seconds']
            g['seconds']+=d
            g['frames']+=r['presents']
            g['exceptions']+=r['exceptions']
            g['gaps']+=r['present_gaps_ms']['ge100']
            if not r['presents']:g['halt']+=d
            if 'pages_in_s' in r:
                g['page_seconds']+=d
                g['pages']+=r['pages_in_s']*d
            if 'game_faults_s' in r:
                g['fault_seconds']+=d
                g['faults']+=r['game_faults_s']*d
    def report(self):
        groups={}
        for key,g in self.data.items():
            sec=g['seconds']
            groups[key]=dict(seconds=round(sec,3),presents_per_second=round(g['frames']/sec,2),
                exceptions_per_second=round(g['exceptions']/sec),gaps_ge100_per_min=round(g['gaps']*60/sec,2),
                zero_present_seconds=round(g['halt'],3),page_seconds=round(g['page_seconds'],3),
                pages_in_s=round(g['pages']/g['page_seconds'],2) if g['page_seconds'] else None,
                game_faults_s=round(g['faults']/g['fault_seconds'],1) if g['fault_seconds'] else None)
        return groups
