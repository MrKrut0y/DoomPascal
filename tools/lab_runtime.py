"""Per-process Lab identity, original launch options and in-memory telemetry."""
import json
import re
import threading
from contextlib import contextmanager
from lab_identity import SERIES, NUMBER, TITLE, EXE, TAG

CPU=SERIES=='cpu-lab'
FREEZE=SERIES=='freeze-lab'
RX=SERIES=='rx5000-amd-lab'
POLARIS=SERIES=='amd-polaris-lab'
REPORT=('cpu-lab-'+str(NUMBER)+'.json' if CPU else
        'Freeze-Lab-'+str(NUMBER)+'.txt' if FREEZE else
        ('RX5000-Lab' if RX else 'Polaris-Lab')+str(NUMBER)+'.json')
SESSIONS=(('last-session-lab10-off.json','last-session-lab10.json') if CPU else
          (f'last-freeze-lab{NUMBER}.json','last-session-061.json') if FREEZE else ())
def modes(t):
    if CPU:return {1:t('Standard launch','Стандартный запуск'),2:t('Skip intros','Без заставок'),
                   3:t('RT Off without intros','RT Off без заставок')}
    if RX:return {
        1:t('Generic vendor ID and AMD extension filter','Нейтральный ID производителя и фильтр расширений AMD'),
        2:t('Same as 1, with startup videos','Как в режиме 1, с заставками'),
        3:t('AMD extension filter only','Только фильтр расширений AMD'),
        4:t('Serial control','Контрольный запуск с последовательной сборкой')}
    if POLARIS:return {
        1:t('Fixed shading rate and Vulkan 1.3 sync','Фиксированная частота затенения и синхронизация Vulkan 1.3'),
        2:t('Fixed shading rate only','Только фиксированная частота затенения'),
        3:t('Vulkan 1.3 sync only','Только синхронизация Vulkan 1.3'),
        4:t('Serial control without fixes','Контрольный запуск без исправлений')}
    auto=t('Standard launch (automatic profile)','Стандартный запуск (автопрофиль)')
    return {1:'RT Off',2:auto}

def options(mode):
    if mode not in modes(lambda en,ru:en):raise ValueError('Invalid Lab mode')
    if CPU:return dict(no_intro=mode!=1,off=mode==3)
    if RX or POLARIS:return dict(no_intro=not (RX and mode==2),off=True,lab_mode=mode)
    return dict(no_intro=True,off=mode==1)

# A single launcher can run several tests. Bind the report to the actual live
# statistics object, never a path glob or a stale file from another run.
_lock=threading.Lock()
_current=None
class Capture:
    def __init__(self):
        self.stats=None
        self.payload=None
        self.log=None
    def snapshot(self):
        with _lock:
            if self.stats is not None:self.log=self.stats.graphics_log()
            return self.log,self.payload

@contextmanager
def capture(recorder):
    global _current
    with _lock:_current=recorder
    try:yield
    finally:
        with _lock:_current=None

@contextmanager
def attach(stats):
    with _lock:
        rec=_current
        if rec:rec.stats=stats
    try:yield
    finally:
        if rec:
            with _lock:
                rec.log=stats.graphics_log()
                rec.stats=None

def publish(stats,report):
    with _lock:
        rec=_current
        if rec is None or rec.stats is not stats:return
    # Freeze and AMD reporters reuse mutable state. Take a copy on the producer thread.
    try:payload=json.dumps(report,ensure_ascii=True,allow_nan=False,separators=(',',':'))
    except (TypeError,ValueError,RecursionError):return
    if len(payload)<=4_000_000:
        with _lock:rec.payload=payload

def clean(value,depth=0):
    # Lab-specific counters and compact traces. No file names or arbitrary paths.
    if depth>20:return None
    if isinstance(value,dict):
        return {k:clean(v,depth+1) for k,v in value.items()
                if re.fullmatch(r'[A-Za-z0-9_ .()+:-]{1,112}',k)
                and k.lower() not in ('path','user','username','account','email','command','cmdline','token','environment','folder')}
    if isinstance(value,list):return [clean(v,depth+1) for v in value]
    if isinstance(value,str):
        if value=='Freeze Lab 3 / 0.6.1':return value
        return value if re.fullmatch(r'[A-Za-z0-9_ +.,()\[\];:=><#%-]{0,512}',value) else None
    if type(value) in (int,float,bool) and -1e25<value<1e25:return value
    return None

def add_snapshot(rec,result):
    ref,payload=rec.snapshot()
    if ref and all(ref):result['_log']=list(ref)
    if payload:
        data=clean(json.loads(payload))
        result['_lab']=data
        if CPU:result['present']=data.get('present_calls')
        if FREEZE:result['present']=data.get('present')
