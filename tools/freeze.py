"""Read anonymous API counters from the launcher-owned shared view."""
from contextlib import contextmanager
from collections import deque
from pathlib import Path
import ctypes, os, sys, json, time, struct, threading
from freeze_apis import NAMES
import rtstats

START=rtstats.LOG_OFFSET+rtstats.LOG_ID.size
SIZE=897*8
SLOTS=256
tick=ctypes.windll.kernel32.GetTickCount64
tick.restype=ctypes.c_ulonglong
ROW=struct.Struct('<8q')

def snapshot(view):
    # Read aligned words once. Counts and timestamps can differ by a concurrent call.
    raw=view[START:START+SIZE]
    now=tick()
    active=[]
    for word, in struct.iter_unpack('<Q',raw[:SLOTS*8]):
        api=(word&255)-1
        if not 0<=api<len(NAMES):continue
        age=(now-(word>>8))&0xffffff
        active.append([NAMES[api],age,word>>32])
    active.sort(key=lambda a:-a[1])
    totals={}
    for i,name in enumerate(NAMES):
        n,last,nr,to,err,code,when,slow=ROW.unpack_from(raw,SLOTS*8+i*ROW.size)
        if n or err:
            totals[name]=[n,now-last if last else None,nr,to,err,code,now-when if when else None,slow]
    return active,totals,struct.unpack_from('<Q',raw,SIZE-8)[0]

class Recorder:
    def __init__(self,stats,folder):
        self.stats=stats
        self.start=tick()
        self.last=self.start
        self.present=0
        self.tail=deque(maxlen=75)
        self.incidents=deque(maxlen=6)
        self.seen=False
        self.prev={}
        self.path=folder/('Freeze-21-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid())+'.txt')
        self.stop=threading.Event()
        self.errors=0
        self.thread=threading.Thread(target=self.run,daemon=True)
    def sample(self,final=False):
        now=tick()
        v=self.stats.view
        attached,p,errs=struct.unpack_from('<3Q',v)
        if p!=self.present:
            self.present=p
            self.last=now
            self.seen=False
        active,totals,missed=snapshot(v)
        delta={}
        for name,values in totals.items():
            before=self.prev.get(name,[0]*8)
            if values[0]!=before[0]:
                delta[name]=[values[k]-before[k] for k in (0,2,3,4)]
        self.prev=totals
        age=now-self.last
        row=dict(ms=now-self.start,present=p,unchanged_ms=age,errors=errs,
                 active=active[:16],delta=delta)
        self.tail.append(row)
        if age>=8000 and p and not self.seen:
            self.seen=True
            self.incidents.append(list(self.tail)[-10:])
        if not final and len(self.tail)>1 and now-self.saved<5000:return
        report=dict(lab='Freeze Lab 1 / 0.5.8 / RT Off',finished=final,attached=attached,
                    present=p,present_errors=errs,slot_overflow=missed,monitor_errors=self.errors,
                    totals_format='calls,ms_since_return,not_ready,timeouts,negative_results,last_negative,ms_since_negative,over_100ms',
                    active_format='api,elapsed_ms,thread_id (sampled, not proof of deadlock)',
                    delta_format='calls,not_ready,timeouts,negative_results',
                    totals=totals,stalls=list(self.incidents),tail=list(self.tail))
        temp=self.path.with_suffix('.tmp')
        with temp.open('w',encoding='ascii') as f:
            json.dump(report,f,ensure_ascii=True,separators=(',',':'))
        os.replace(temp,self.path)
        self.saved=now
    def run(self):
        while True:
            final=self.stop.is_set()
            try:self.sample(final)
            except Exception as ex:
                self.errors+=1
                if self.errors==1:print('Freeze report error:',type(ex).__name__,flush=True)
            if final:break
            self.stop.wait(1)

@contextmanager
def watch(stats,home):
    rec=None
    try:
        folder=Path(sys.executable).parent if getattr(sys,'frozen',False) else home/'evidence'
        rec=Recorder(stats,folder)
        rec.saved=-5000
        try:rec.sample()
        except OSError:
            rec.path=home/'evidence'/rec.path.name
            rec.sample()
        rec.thread.start()
        print('Freeze Lab 1 | '+str(rec.path),flush=True)
    except Exception as ex:
        print('Freeze monitor unavailable:',type(ex).__name__,flush=True)
        rec=None
    try:
        yield
    finally:
        if rec:
            rec.stop.set()
            rec.thread.join(timeout=4)
            print('Freeze Lab 1 | '+str(rec.path),flush=True)
