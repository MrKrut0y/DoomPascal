"""Shared memory layout defined by src/rtstats.hpp. Only FIFO is requested."""
import mmap, secrets, struct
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

class Session:
    def __init__(self, view):
        self.view=view

    def finish(self):
        totals=dict(zip(FIELDS,COUNTERS.unpack_from(self.view)))
        return dict(mode='fifo-keep',fps_limit=0,**{key:totals[key] for key in (
            'attached','present','present_errors','fifo_active','fifo_skipped','paced_waits','wait_us')})

@contextmanager
def session(queue):
    locator=queue/'profile-v12'
    locator.unlink(missing_ok=True)
    token=secrets.token_hex(16)
    size=COUNTERS.size+32+SHADER_ROWS*SHADER.size
    with mmap.mmap(-1,size,tagname='Local\\DoomPascalRT-'+token) as view:
        # FIFO, detailed profiling off, no frame limit, no experimental flags.
        struct.pack_into('<4Q',view,COUNTERS.size,1,0,0,0)
        try:
            with locator.open('xb') as stream:
                stream.write(token.encode('ascii'))
            yield Session(view)
        finally:
            locator.unlink(missing_ok=True)
