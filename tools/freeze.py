"""Read anonymous API counters from the launcher-owned shared view."""
from contextlib import contextmanager
from collections import deque
from pathlib import Path
import ctypes, os, sys, json, time, struct, threading
from freeze_apis import NAMES
import rtstats, freeze_system, freeze_activity, fg4, freeze_loss, crash_info

START=rtstats.FREEZE_OFFSET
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

GPU=struct.Struct('<6Q')
GPU_OFFSET=START+SIZE
FG_OFFSET=GPU_OFFSET+GPU.size+8
def video_memory(view,now):
    for _ in range(3):
        seq,stamp,capacity,usage,budget,kind=GPU.unpack_from(view,GPU_OFFSET)
        if not seq or not stamp:return {}
        if seq&1 or struct.unpack_from('<Q',view,GPU_OFFSET)[0]!=seq:continue
        result={'gpu_type':{1:'integrated',2:'discrete'}.get(kind,'other'),
                'gpu_capacity':capacity//1048576,'gpu_age_ms':max(0,now-stamp)}
        if budget:
            result.update(gpu_used=usage//1048576,gpu_budget=budget//1048576)
        return result
    return {}

class History:
    def __init__(self):
        self.timeline=deque(maxlen=1440)
        self.episodes=deque(maxlen=16)
        self.open=None
        self.last=None
        self.windows=set()
        self.low={}
        self.high={}
        self.seen=0
        self.error_base=0
        self.previous_errors=0
        self.count=0

    def update(self,ms,frames,window,mem,errors):
        for k in ('ram_available','gpu_headroom','commit_headroom','game_ram','game_private',
                  'pagefile_used','gpu_used','commit_used'):
            if k in mem:
                self.low[k]=min(self.low.get(k,mem[k]),mem[k])
                self.high[k]=max(self.high.get(k,mem[k]),mem[k])
        point=dict(ms=ms,frames=frames,window=window,**mem)
        if not self.timeline or ms-self.timeline[-1]['ms']>=15000:self.timeline.append(point)
        if not frames:return False
        prev_errors=self.previous_errors
        self.previous_errors=errors
        if frames!=self.seen:
            if self.open:
                self.open.update(resumed=True,end_ms=ms,duration_ms=ms-self.last)
                self.open=None
            self.seen=frames
            self.last=ms
            self.windows=set()
            self.error_base=prev_errors
            return False
        self.windows.add(window)
        if ms-self.last<8000:return False
        fresh=self.open is None
        if fresh:
            self.count+=1
            self.open=dict(start_ms=self.last,resumed=False,first_sample=point,
                           states_at_detection=sorted(self.windows))
            self.episodes.append(self.open)
        # A background window is not evidence that the game was minimized.
        # Keep all observed states and the Vulkan error as independent signals.
        if 'minimized' in self.windows:kind='minimized_seen'
        elif 'background' in self.windows:kind='focus_lost'
        elif self.windows=={'foreground'}:kind='foreground_pause'
        else:kind='unknown'
        self.open.update(kind=kind,states=sorted(self.windows),duration_ms=ms-self.last,
                         present_errors=max(0,errors-self.error_base),last_sample=point)
        return fresh

class Recorder:
    def __init__(self,stats,folder,profile='rt_off',requested='rt_off'):
        self.profile=profile
        self.external=fg4.external()
        self.next_external=0
        self.ls_events=deque(maxlen=32)
        self.guard=requested=='fsr_guard'
        if self.guard:struct.pack_into('<Q',stats.view,FG_OFFSET,fg4.MAGIC)
        self.requested=requested
        self.activity=freeze_activity.Activity()
        self.stats=stats
        self.start=tick()
        self.observer=freeze_loss.Observer()
        self.game_exit=crash_info.GameExit()
        self.loss_window=None
        self.last=self.start
        self.present=0
        self.history=History()
        self.tail=deque(maxlen=75)
        self.incidents=deque(maxlen=6)
        self.prev={}
        self.path=folder/'freeze-064.json'
        self.stop=threading.Event()
        self.saved=-5000
        self.errors=0
        self.thread=threading.Thread(target=self.run,daemon=True)
    def sample(self,final=False):
        now=tick()
        v=self.stats.view
        attached,p,errs=struct.unpack_from('<3Q',v)
        frames=max(0,p-errs)
        if frames!=self.present:
            self.present=frames
            self.last=now
        active,totals,missed=snapshot(v)
        loss=freeze_loss.classify(totals,freeze_loss.snapshot(v,self.start))
        first_loss=loss is not None and self.loss_window is None
        delta={}
        for name,values in totals.items():
            before=self.prev.get(name,[0]*8)
            if values[0]!=before[0]:
                delta[name]=[values[k]-before[k] for k in (0,2,3,4)]
        self.prev=totals
        pid,_=self.stats.graphics_log()
        window='unknown'
        mem=video_memory(v,now)
        try:
            self.game_exit.observe(pid)
            mem.update(freeze_system.memory(pid))
            window=freeze_system.window_state(pid)
        except (OSError,ValueError,ctypes.ArgumentError):
            self.errors+=1
        if 'commit_limit' in mem:mem['commit_headroom']=mem['commit_limit']-mem['commit_used']
        if 'gpu_budget' in mem:mem['gpu_headroom']=mem['gpu_budget']-mem['gpu_used']
        elapsed=now-self.start
        if now>=self.next_external and not final:
            self.external=fg4.external()
            self.next_external=now+3000
        if not self.ls_events or self.ls_events[-1]['running']!=self.external:
            self.ls_events.append(dict(ms=elapsed,running=self.external))
        fg=fg4.sample(v,FG_OFFSET,now)
        row=dict(ms=elapsed,frame_generation=fg,lossless_scaling_running=self.external,present=p,unchanged_ms=now-self.last,errors=errs,
                 active=active[:16],delta=delta,window=window,memory=mem)
        nv=self.observer.gpu()
        if nv is not None:row['nvidia']=nv
        presenter=struct.unpack_from('<Q',v,GPU_OFFSET+GPU.size)[0]
        if presenter:row['present_thread']=presenter
        try:
            priority=[presenter]+[item[2] for item in active[:16]]
            row['activity']=self.activity.sample(pid,elapsed,now-self.last if frames else 0,priority)
        except Exception:
            self.errors+=1
            row['activity']={'unavailable':True}
        self.tail.append(row)
        if first_loss:self.loss_window=list(self.tail)[-20:]
        if loss or (frames and now-self.last>=8000) or final:
            self.observer.refresh(pid,elapsed,final)
        new=self.history.update(elapsed,frames,window,mem,errs)
        if new:
            self.incidents.append(list(self.tail)[-10:])
            self.history.open['kind_at_detection']=self.history.open['kind']
            self.history.open['last_present_result']=totals.get('vkQueuePresentKHR',[0]*6)[5] if self.history.open['present_errors'] else None
        episode=self.history.open
        if episode:
            if window!='foreground':episode.setdefault('first_nonforeground_sample_ms',elapsed)
            if new:
                episode['active_at_detection']=row['active']
                episode['recent_vulkan']=sorted(
                    ([name,vals[1]] for name,vals in totals.items() if vals[1] is not None),
                    key=lambda item:item[1])[:12]
                episode['activity']=[]
            samples=episode['activity']
            if new or 'waits' in row['activity'] or elapsed-samples[-1]['ms']>=6000:
                samples.append(dict(ms=elapsed,window=window,**row['activity']))
                if len(samples)>8:del samples[3]
        if not final and not new and not first_loss and now-self.saved<5000:return
        report=dict(version='0.6.4-beta',frame_generation=fg,session_start_ns=self.stats.started_ns,
                    diagnostics_revision=3,device_lost=loss,loss_window=self.loss_window,
                    windows_gpu_events=self.observer.windows,
                    lossless_scaling_process=list(self.ls_events),
                    requested=self.requested,profile=self.profile,
                    activity_format='Process CPU ms and IO deltas per interval (includes cached IO). top_cpu: [tid,cpu_ms] per thread_interval_ms. Wait nodes: kind, Windows status, game tid if applicable. No chain does not rule out a wait.',
                    finished=final,attached=attached,
                    seconds=round(elapsed/1000,3),present=p,present_errors=errs,
                    successful_presents=frames,slot_overflow=missed,monitor_errors=self.errors,
                    memory_unit='MiB; GPU from the last Vulkan sample; missing fields unavailable',
                    memory_min=self.history.low,memory_max=self.history.high,
                    history=list(self.history.timeline),pause_count=self.history.count,
                    pauses=list(self.history.episodes),
                    totals_format='calls,ms_since_return,not_ready,timeouts,negative_results,last_negative,ms_since_negative,over_100ms',
                    active_format='api,elapsed_ms,thread_id (sampled, not proof of deadlock)',
                    delta_format='calls,not_ready,timeouts,negative_results',
                    totals=totals,stalls=list(self.incidents),tail=list(self.tail))
        if final:
            try:
                status=self.game_exit.result(pid)
                if status:report['game_exit']=status
                records=(self.observer.windows or {}).get('records',[])
                fault=next((x for x in reversed(records) if x.get('id')==1000 and x.get('exception')),None)
                if not fault:
                    fault=crash_info.recent_dump(pid,self.observer.started)
                if fault:
                    report['crash']={k:fault[k] for k in ('exception','source','module') if k in fault}
            except Exception:
                report['monitor_errors']+=1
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
            if final:
                self.game_exit.close()
                break
            self.stop.wait(1)

@contextmanager
def watch(stats,home,profile='rt_off',requested='rt_off'):
    rec=None
    try:
        folder=home/'evidence'
        folder.mkdir(parents=True,exist_ok=True)
        rec=Recorder(stats,folder,profile,requested)
        rec.saved=-5000
        try:rec.sample()
        except OSError:
            rec.path=home/'evidence'/rec.path.name
            rec.sample()
        rec.observer.start()
        rec.thread.start()
        print('DoomPascal diagnostics | '+str(rec.path),flush=True)
    except Exception as ex:
        if rec:rec.game_exit.close()
        print('Freeze monitor unavailable:',type(ex).__name__,flush=True)
        rec=None
    try:
        yield
    finally:
        if rec:
            rec.observer.stop.set()
            rec.stop.set()
            rec.thread.join(timeout=4)
            print('DoomPascal diagnostics | '+str(rec.path),flush=True)
