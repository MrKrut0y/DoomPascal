"""Shared memory layout defined by src/rtstats.hpp. The native path uses a separate mode word."""
import mmap, secrets, struct, json, time, ctypes
from pathlib import Path
from game_time import Comparison, timing_delta
import memory_watch

reference_seconds=None
from contextlib import contextmanager
from contextvars import ContextVar
_runtime=ContextVar("runtime",default=("auto","auto",False,True,True))

@contextmanager
def options(profile,requested,diagnostics,cpu_auto,polaris):
    handle=_runtime.set((profile,requested,diagnostics,cpu_auto,polaris))
    try:yield
    finally:_runtime.reset(handle)


FIELDS = ('attached','present','present_errors','trace','launch_points','trace_indirect',
          'blas_build','blas_update','tlas_build','tlas_update','as_indirect','other_dispatch',
          'fifo_active','fifo_skipped','paced_waits','wait_us','ray_modules','ray_sites','ray_fallback',
          'blas_primitives','blas_update_primitives','tlas_instances','tlas_update_instances',
          'tlas_fast_build','tlas_fast_trace','acquire_calls','acquire_waits','widened',
          'submits','submits2','fence_done','fence_us','fence_timeouts','sync_skipped',
          'at_submit','at_image','late_wait','tlas_sizes','tlas_size_changes','intervals','over_16ms7','over_20ms','over_33ms3',
          'gpu_samples','gpu_skipped','graphics_ns','compute_ns','ray_ns','tlas_ns','blas_ns','mixed_ns',
          'graphics_calls','compute_calls','ray_calls','tlas_calls','blas_calls','mixed_calls','compute_eligible')
SHADER_ROWS=1024
SHADER=struct.Struct('<4Q')
COUNTERS = struct.Struct('<'+'Q'*len(FIELDS))

CPU=struct.Struct("<302Q")
FILL_REASONS=('inserted','split_inserted','already_present','changed','busy','full','ineligible','boundary')
kernel=ctypes.WinDLL('kernel32')
user=ctypes.WinDLL('user32')
kernel.OpenProcess.restype=ctypes.c_void_p
user.GetForegroundWindow.restype=ctypes.c_void_p

def game_activity(pid):
    """Read only process time and focus, never include identifiers in the report."""
    if not pid:return None,None
    owner=ctypes.c_uint32()
    user.GetWindowThreadProcessId(ctypes.c_void_p(user.GetForegroundWindow()),ctypes.byref(owner))
    focus=owner.value==pid if owner.value else None
    h=ctypes.c_void_p(kernel.OpenProcess(0x1000,False,ctypes.c_uint32(pid)))
    if not h:return None,focus
    try:
        times=[ctypes.c_uint64() for _ in range(4)]
        if kernel.GetProcessTimes(h,*(ctypes.byref(t) for t in times)):
            return (times[0].value,times[2].value+times[3].value,memory_watch.game(h)),focus
        return None,focus
    finally:
        kernel.CloseHandle(h)

def fma_name(slot):
    opcode, variant=divmod(slot,8)
    order, op=divmod(opcode,10)
    root=('VFMADDSUB','VFMSUBADD','VFMADD','VFMADD','VFMSUB','VFMSUB',
          'VFNMADD','VFNMADD','VFNMSUB','VFNMSUB')[op]
    suffix=('S' if op in (3,5,7,9) else 'P')+('D' if variant&4 else 'S')
    return f"{root}{(132,213,231)[order]}{suffix} {'ymm' if variant&1 else 'xmm'} {'mem' if variant&2 else 'reg'}"

LOG_ID=struct.Struct('<2Q')
LOG_OFFSET=COUNTERS.size+32+SHADER_ROWS*SHADER.size
import fg4
FREEZE_OFFSET=LOG_OFFSET+LOG_ID.size+CPU.size
LOSS_OFFSET=FREEZE_OFFSET+904*8+8+fg4.DATA.size
LOSS_ROWS=64
LOSS_BYTES=(8+LOSS_ROWS*6)*8
assert 8+fg4.DATA.size==18*8
THREAD_OFFSET=LOSS_OFFSET+LOSS_BYTES
THREAD=struct.Struct('<8Q')
THREAD_SLOTS=32
MAPPING_SIZE=THREAD_OFFSET+THREAD_SLOTS*THREAD.size+8

def thread_hint(pid,tid):
    """Match only known audio keywords outside the game. Do not retain names."""
    if not pid or not tid or not hasattr(kernel,'GetThreadDescription'):return 'unknown'
    kernel.OpenThread.restype=ctypes.c_void_p
    h=ctypes.c_void_p(kernel.OpenThread(0x0800,False,ctypes.c_uint32(tid)))
    if not h:return 'unknown'
    ptr=ctypes.c_void_p()
    try:
        if kernel.GetProcessIdOfThread(h)!=pid:return 'unknown'
        if kernel.GetThreadDescription(h,ctypes.byref(ptr))<0 or not ptr.value:return 'unknown'
        name=ctypes.wstring_at(ptr).casefold()
        if any(word in name for word in ('audio','sound','wwise','ak::','akbank','fmod','mixer')):
            return 'audio_name_match'
        return 'unclassified' if name else 'unknown'
    finally:
        if ptr.value:kernel.LocalFree(ptr)
        kernel.CloseHandle(h)


def available_mb():
    # MEMORYSTATUSEX: dwLength, dwMemoryLoad, ullTotalPhys, ullAvailPhys, ...
    memory=(ctypes.c_uint64*8)()
    memory[0]=ctypes.sizeof(memory)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        return memory[2]//1048576
    return None

class Session:
    def __init__(self, view):
        self.view=view
        self.started_ns=time.time_ns()
        self.extended=_runtime.get()[2]
        self.disabled=not _runtime.get()[3]
        self.started=time.monotonic()
        self.history=[]
        self.window=None
        self.comparison=Comparison(reference_seconds)
        self.stalls=[]
        self.thread_hints={}
        self.foreground_seconds=0.0
        self.active_stall_seconds=0.0
        self.slow=[]
        self.intervals=[]
        self.low_mb=None
        self.reads=memory_watch.PageReads()
        self.groups=memory_watch.Groups()
        freq=ctypes.c_int64()
        self.frequency=freq.value if ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(freq)) else 0

    def presents(self):
        return struct.unpack_from("<Q",self.view,8)[0]

    def graphics_log(self):
        return LOG_ID.unpack_from(self.view,LOG_OFFSET)

    def cpu_threads(self,pid):
        rows=[]
        for slot in range(THREAD_SLOTS):
            tid,n,fmas,ticks,peak,slow,quick,checked=THREAD.unpack_from(self.view,THREAD_OFFSET+slot*THREAD.size)
            if not tid or not n:continue
            if (pid,tid) not in self.thread_hints:
                self.thread_hints[pid,tid]=thread_hint(pid,tid)
            scale=1e6/self.frequency if self.frequency else 0
            rows.append(dict(slot=slot,hint=self.thread_hints[pid,tid],samples=n,fma_ops=fmas,
                             mean_us=round(ticks*scale/n,3),peak_us=round(peak*scale,3),
                             over_100us=slow,fast_reads=quick,checked_reads=checked))
        overflow=struct.unpack_from('<Q',self.view,MAPPING_SIZE-8)[0]
        return dict(threads=sorted(rows,key=lambda r:-r['samples']),unassigned_samples=overflow)

    def cpu(self):
        result=CPU.unpack_from(self.view,LOG_OFFSET+LOG_ID.size)
        state,handled,unknown,invalid,fma,avx2,bmi,movbe=result[:8]
        calls,extra,sampled,ticks=result[20:24]
        mean=round(ticks*1e6/(self.frequency*sampled),3) if sampled and self.frequency else None
        hits,look,read,math,hot,hot_ticks,peak,slow,packed,gaps=result[24:34]
        def micro(total,n=sampled):
            return round(total*1e6/(self.frequency*n),3) if n and self.frequency else None
        sections=dict(lookup=micro(look),operand_read=micro(read),fma_math=micro(math),
                      other=micro(max(0,ticks-look-read-math)))
        fast=dict(hits=hits,hit_percent=round(100*hits/calls,2) if calls else None,
                  split_hits=result[284],fill_results=dict(zip(FILL_REASONS,result[276:284])),
                  hit_samples=hot,mean_hit_lookup_us=micro(hot_ticks,hot),
                  miss_samples=max(0,sampled-hot),
                  mean_miss_lookup_us=micro(max(0,look-hot_ticks),max(0,sampled-hot)))
        forms=sorted(((fma_name(i),v) for i,v in enumerate(result[34:274]) if v),
                     key=lambda row:-row[1])
        samples=[]
        for i in range(8,20,3):
            size,low,high=result[i:i+3]
            if 0<size<=15:
                samples.append(struct.pack('<QQ',low,high)[:size].hex())
        return dict(mode={0:'not_attached',1:'native_avx2',2:'avx_unavailable',
                          3:'avx_fallback',4:'handler_unavailable'}.get(state,'unknown'),
                    sampled_threads=self.cpu_threads(result[285]),
                    emulated_vpcmpeqd=handled,emulated_fma3=fma,emulated_other_avx2=avx2,
                    emulated_bmi=bmi,emulated_movbe=movbe,
                    emulated_vcvtps2ph=result[300],emulated_vcvtph2ps=result[301],
                    unsupported=unknown,missing_context_or_operand=invalid,
                    unknown_instruction_windows=samples,
                    exception_calls=calls,avoided_fma_exceptions=extra,
                    fma_links_across_sse=result[286],sampled_chain_replays=result[287],
                    extended_fma_links=result[294],chains_over_16=result[295],chains_at_32=result[296],
                    sampled_block_fma=result[297],sampled_saved_reads=result[298],sampled_new_fma_links=result[299],
                    present_gaps_ms=dict(zip(('ge50','ge100','ge250','ge500','ge1000'),result[288:293])),
                    handler_samples=sampled,mean_sampled_handler_us=mean,
                    mean_stage_us=sections,peak_handler_us=micro(peak,1) if sampled else None,
                    samples_over_100us=slow,decode_cache=fast,
                    sampled_packed_fma=packed,sampled_fma_after_register_gap=gaps-result[275],
                    sampled_fma_after_memory_gap=result[275],avoided_avx2_exceptions=result[274],
                    sampled_fma_total=sum(result[34:274]),
                    top_sampled_fma_forms=dict(forms[:10]))

    def save_cpu(self,queue,final=False):
        report=self.cpu()
        report['session_start_ns']=self.started_ns
        report['phase']='finished' if final else 'running'
        report['present_calls']=self.presents()
        free=available_mb()
        if free is not None:
            self.low_mb=free if self.low_mb is None else min(self.low_mb,free)
        point=dict(seconds=round(time.monotonic()-self.started,3),
                   presents=report['present_calls'],exceptions=report['exception_calls'],
                   fma3=report['emulated_fma3'],avoided=report['avoided_fma_exceptions'],
                   available_ram_mb=free,cache_hits=report['decode_cache']['hits'],
                   timed=report['handler_samples'],handler_mean_us=report['mean_sampled_handler_us'],
                   packed=report['sampled_packed_fma'],gaps=report['sampled_fma_after_register_gap'])
        self.history.append(point)
        self.history=self.history[-60:]
        report.update(session_seconds=point['seconds'],min_available_ram_mb=self.low_mb,
                      recent_samples=self.history,slow_present_windows=self.slow,
                      recent_windows=self.intervals,
                      foreground_windows=self.groups.foreground,
                      memory_by_foreground_load=self.groups.report(),
                      game_time=self.comparison.report(),
                      pacing=dict(foreground_seconds=round(self.foreground_seconds,3),
                                  no_present_with_emulation_seconds=round(self.active_stall_seconds,3),
                                  worst_foreground_windows=self.stalls))
        if self.disabled:report["mode"]="disabled"
        dest=queue.parent.parent/'evidence'/'cpu-063.json'
        try:
            dest.parent.mkdir(exist_ok=True,parents=True)
            temp=dest.with_suffix('.tmp')
            temp.write_text(json.dumps(report,indent=2),encoding='utf8')
            temp.replace(dest)
        except OSError:
            if final:print('DoomPascal CPU report could not be saved.',flush=True)
            return
        if final or report['mode']=='avx_fallback':
            print('DoomPascal CPU',report['mode'],'| VPCMPEQD:',report['emulated_vpcmpeqd'],
                  '| FMA3:',report['emulated_fma3'],'| AVX2 other:',report['emulated_other_avx2'],
                  '| F16C:',report['emulated_vcvtps2ph']+report['emulated_vcvtph2ps'],
                  '| BMI:',report['emulated_bmi'],'| MOVBE:',report['emulated_movbe'],
                  '| unsupported:',report['unsupported'],'| context/operand errors:',
                  report['missing_context_or_operand'],'| saved:',report['avoided_fma_exceptions']+report['avoided_avx2_exceptions'],
                  '| cache hits:',report['decode_cache']['hits'],flush=True)
        if final:print(dest.absolute(),flush=True)

    def track_window(self,elapsed):
        # Use the existing polling loop. Never sample or record audio.
        if self.window is not None and elapsed-self.window[0]<1:return
        present=self.presents()
        if not present:return
        if self.reads.thread is None:self.reads.start()
        cpu=CPU.unpack_from(self.view,LOG_OFFSET+LOG_ID.size)
        activity,focus=game_activity(cpu[285])
        self.comparison.poll(elapsed,focus)
        now=(elapsed,present,cpu[20],cpu[24],cpu[21],activity,cpu[276:284],cpu[274],cpu[284],cpu[286],cpu,focus)
        if self.window is not None:
            previous=self.window
            dt=elapsed-previous[0]
            count=present-previous[1]
            if 0<dt<=3 and count>=0:
                cores=None
                if activity and previous[5] and activity[0]==previous[5][0]:
                    cores=round(max(0,activity[1]-previous[5][1])/(dt*1e7),3)
                fills={k:v-old for k,v,old in zip(FILL_REASONS,now[6],previous[6]) if v>old}
                row=dict(end_seconds=round(elapsed,3),seconds=round(dt,3),
                         presents=count,exceptions=now[2]-previous[2],
                         fma_links_across_sse=now[9]-previous[9],
                         extended_fma_links=cpu[294]-previous[10][294],
                         chains_over_16=cpu[295]-previous[10][295],
                         hits=now[3]-previous[3],avoided=now[4]-previous[4],
                         avoided_avx2=now[7]-previous[7],split_hits=now[8]-previous[8],
                         cache_fills=fills,game_cpu_cores=cores,foreground=focus,
                         available_ram_mb=available_mb())
                row.update(timing_delta(previous[10],cpu,dt,self.frequency))
                row.update(memory_watch.sample(activity,previous[5],dt,self.reads))
                if row['available_ram_mb'] is not None:
                    self.low_mb=min(self.low_mb,row['available_ram_mb']) if self.low_mb is not None else row['available_ram_mb']
                row['presents_per_second']=round(count/dt,2)
                if focus is True and previous[11] is True and activity and previous[5] and activity[0]==previous[5][0]:
                    self.groups.add(row)
                    self.foreground_seconds+=dt
                    if not count and row['exceptions']>0:self.active_stall_seconds+=dt
                    if not count or row['present_gaps_ms']['ge100']:
                        self.stalls.append(row)
                        self.stalls.sort(key=lambda w:(w['presents_per_second'],-w['long_interval_seconds'] if w['long_interval_seconds'] else 0,-w['end_seconds']))
                        del self.stalls[12:]
                self.intervals.append(row)
                self.intervals=self.intervals[-120:]
                self.slow.append(row)
                self.slow.sort(key=lambda w:(w['presents']/w['seconds'],-w['end_seconds']))
                del self.slow[12:]
        self.window=now

    def progress(self,queue,elapsed):
        if not self.extended and not reference_seconds:return
        self.track_window(elapsed)
        if elapsed>=getattr(self,'next_report',0):
            self.next_report=elapsed+10
            self.save_cpu(queue)

    def off_counts(self):
        v=dict(zip(FIELDS,COUNTERS.unpack_from(self.view)))
        return dict(rt_stages=v['ray_modules'],trace_dispatches=v['trace'],as_objects=v['other_dispatch'],
                    blas=v['blas_build'],tlas=v['tlas_build'],indirect_as=v['as_indirect'])

    def finish(self):
        totals=dict(zip(FIELDS,COUNTERS.unpack_from(self.view)))
        if not struct.unpack_from('<Q',self.view,COUNTERS.size)[0]:
            return dict(attached=totals['attached'],present=totals['present'],present_errors=totals['present_errors'],
                        modules=totals['other_dispatch'],modified=totals['ray_modules'],
                        query_sites=totals['ray_sites'],skipped=totals['ray_fallback'])
        return dict(mode='fifo-keep',fps_limit=0,**{key:totals[key] for key in (
            'attached','present','present_errors','fifo_active','fifo_skipped','paced_waits','wait_us')})

@contextmanager
def session(queue,native=False,baseline=False):
    locator=queue/'profile-cpu-preview3'
    locator.unlink(missing_ok=True)
    token=secrets.token_hex(16)
    profile,requested,diagnostic,cpu_auto,polaris=_runtime.get()
    size=MAPPING_SIZE
    flags=(8 if native and not baseline else 0) | (0 if cpu_auto else 256) | (512 if diagnostic else 0) | (1024 if polaris else 0)
    with mmap.mmap(-1,size,tagname='Local\\DoomPascalRT-'+token) as view:
        # Preserve native presentation. Bit 8 enables only the query mask in native.dll.
        struct.pack_into('<4Q',view,COUNTERS.size,int(not native),0,0,flags)
        current=None
        try:
            with locator.open('xb') as stream:
                stream.write(token.encode('ascii'))
            current=Session(view)
            from contextlib import nullcontext
            monitor=nullcontext()
            if diagnostic:
                import freeze
                monitor=freeze.watch(current,queue.parent.parent,profile,requested)
            with monitor:
                try:yield current
                finally:current.save_cpu(queue,final=True)
        finally:
            if current is not None:
                current.reads.stop.set()
                current.comparison.close()
            locator.unlink(missing_ok=True)
