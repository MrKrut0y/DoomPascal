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

CPU=struct.Struct("<5Q")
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
        state,handled,unknown,invalid,opcode=CPU.unpack_from(self.view,LOG_OFFSET+LOG_ID.size)
        return dict(mode={0:'not_attached',1:'native_avx2',2:'avx_unavailable',
                          3:'avx_fallback',4:'handler_unavailable'}.get(state,'unknown'),
                    emulated_vpcmpeqd=handled,unsupported=unknown,missing_context=invalid,
                    first_unknown_bytes=f'{opcode:010x}' if unknown else None)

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
            report=Session(view).cpu()
            dest=queue.parent.parent/'evidence'/'cpu-lab-1.json'
            try:
                dest.parent.mkdir(exist_ok=True,parents=True)
                temp=dest.with_suffix('.tmp')
                temp.write_text(json.dumps(report,indent=2),encoding='utf8')
                temp.replace(dest)
                print('CPU Lab 1',report['mode'],'| VPCMPEQD:',report['emulated_vpcmpeqd'],
                      '| unsupported:',report['unsupported'],'| context errors:',report['missing_context'],flush=True)
                print(dest.absolute(),flush=True)
            except OSError:
                print('CPU Lab 1 report could not be saved.',flush=True)
