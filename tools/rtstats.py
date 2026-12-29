"""Shared memory layout defined by src/rtstats.hpp. The native path uses a separate mode word."""
import mmap, secrets, struct, json
from pathlib import Path
from contextlib import contextmanager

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

CPU=struct.Struct("<20Q")
LOG_ID=struct.Struct('<2Q')
LOG_OFFSET=COUNTERS.size+32+SHADER_ROWS*SHADER.size

class Session:
    def __init__(self, view):
        self.view=view

    def presents(self):
        return struct.unpack_from("<Q",self.view,8)[0]

    def graphics_log(self):
        return LOG_ID.unpack_from(self.view,LOG_OFFSET)

    def cpu(self):
        result=CPU.unpack_from(self.view,LOG_OFFSET+LOG_ID.size)
        state,handled,unknown,invalid,fma,avx2,bmi,movbe=result[:8]
        samples=[]
        for i in range(8,20,3):
            size,low,high=result[i:i+3]
            if 0<size<=15:
                samples.append(struct.pack('<QQ',low,high)[:size].hex())
        return dict(mode={0:'not_attached',1:'native_avx2',2:'avx_unavailable',
                          3:'avx_fallback',4:'handler_unavailable'}.get(state,'unknown'),
                    emulated_vpcmpeqd=handled,emulated_fma3=fma,emulated_other_avx2=avx2,
                    emulated_bmi=bmi,emulated_movbe=movbe,
                    unsupported=unknown,missing_context_or_operand=invalid,
                    unknown_instruction_windows=samples)

    def save_cpu(self,queue,final=False):
        report=self.cpu()
        report['phase']='finished' if final else 'running'
        report['present_calls']=self.presents()
        dest=queue.parent.parent/'evidence'/'cpu-lab-2.json'
        try:
            dest.parent.mkdir(exist_ok=True,parents=True)
            temp=dest.with_suffix('.tmp')
            temp.write_text(json.dumps(report,indent=2),encoding='utf8')
            temp.replace(dest)
        except OSError:
            if final:print('CPU Lab 2 report could not be saved.',flush=True)
            return
        if final or report['mode']=='avx_fallback':
            print('CPU Lab 2',report['mode'],'| VPCMPEQD:',report['emulated_vpcmpeqd'],
                  '| FMA3:',report['emulated_fma3'],'| AVX2 other:',report['emulated_other_avx2'],
                  '| BMI:',report['emulated_bmi'],'| MOVBE:',report['emulated_movbe'],
                  '| unsupported:',report['unsupported'],'| context/operand errors:',
                  report['missing_context_or_operand'],flush=True)
        if final:print(dest.absolute(),flush=True)

    def progress(self,queue,elapsed):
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
    locator=queue/'profile-v12'
    locator.unlink(missing_ok=True)
    token=secrets.token_hex(16)
    size=LOG_OFFSET+LOG_ID.size+CPU.size
    with mmap.mmap(-1,size,tagname='Local\\DoomPascalRT-'+token) as view:
        # Preserve native presentation. Bit 8 enables only the query mask in native.dll.
        struct.pack_into('<4Q',view,COUNTERS.size,int(not native),0,0,8 if native and not baseline else 0)
        try:
            with locator.open('xb') as stream:
                stream.write(token.encode('ascii'))
            yield Session(view)
        finally:
            locator.unlink(missing_ok=True)
            Session(view).save_cpu(queue,final=True)
