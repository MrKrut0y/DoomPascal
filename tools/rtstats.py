"""Shared memory layout defined by src/rtstats.hpp. The native path uses a separate mode word."""
import mmap, secrets, struct, lab6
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

LOG_ID=struct.Struct('<2Q')
LOG_OFFSET=COUNTERS.size+32+SHADER_ROWS*SHADER.size

COMMANDS=('vkCmdSetFragmentShadingRateKHR','vkCmdPipelineBarrier2KHR','vkCmdSetEvent2KHR',
          'vkCmdResetEvent2KHR','vkCmdWaitEvents2KHR','vkCmdWriteTimestamp2KHR','vkQueueSubmit2KHR')
LAB=struct.Struct('<53Q')
AMD_EXTENSIONS=('VK_AMD_gcn_shader','VK_AMD_shader_explicit_vertex_parameter',
                'VK_AMD_shader_trinary_minmax','VK_AMD_memory_overallocation_behavior')
MODULES=('game','proxy','system_loader','amdvlk64','amdvlk64a','amdxc64')
LAB_OFFSET=LOG_OFFSET+LOG_ID.size
class Session:
    def __init__(self, view):
        self.view=view

    def lab(self):
        (mode,launcher,game,flags,pci,serial,half,pairs,eligible,applied,fail,entered,returned,failed,
         before,after,seen,enabled,freq,start,end,busy,count,first,last,tid,kind,
         target,sync,added,missing,bridged,called,fixed,nondefault,sync_calls,
         neutral,hidden,requested,cutoff,module,offset,game_before,game_after,game_seen,
         mem_flags,alloc_calls,oom_calls,first_bytes,first_type,largest_bytes,cache_read,cache_written)=LAB.unpack_from(self.view,LAB_OFFSET)
        def micros(t):
            return (t-start)*1000000//freq if freq and start and t>=start else None
        watch=dict(enabled=bool(enabled),origin='game_vulkan_startup',end_us=micros(end),
                   access_violations=count,updating=bool(busy))
        if count and not busy:
            watch.update(first_us=micros(first),last_us=micros(last),last_thread=tid,
                         last_access={0:'read',1:'write',8:'execute'}.get(kind,'unknown'))
            if kind==8:watch['execute_target']={1:'null',2:'low',3:'other'}.get(target,'unknown')
            watch['trace_cutoff']=cutoff
            if kind==8 and target==1 and 1<=module<=len(MODULES) and offset<2**32:
                watch['return_hint']=dict(image=MODULES[module-1],rva=hex(offset))
        vendor=dict(neutral_requested=mode in (1,2),neutral_queries=neutral,
                    filter_requested=mode in (1,2,3),
                    hidden=[n for j,n in enumerate(AMD_EXTENSIONS) if hidden&(1<<j)],
                    requested_by_engine=[n for j,n in enumerate(AMD_EXTENSIONS) if requested&(1<<j)])
        def names_for(mask):
            return [name for i,name in enumerate(COMMANDS) if mask&(1<<i)]
        dispatch=dict(fixed_rate_requested=mode!=4,sync2_requested=mode!=4,
                      sync2_enabled=bool(sync),sync2_added=bool(added),
                      missing=names_for(missing),bridged=names_for(bridged),called=names_for(called),
                      fixed_rate_calls=fixed,non_default_rate_calls=nondefault,sync2_calls=sync_calls)
        def fmt(before,after,seen):
            return dict(queries=seen,original=f'{before:08x}' if seen else None,
                        reported=f'{after:08x}' if seen else None,adjusted=bool(seen and before!=after))
        names=('older_gpu','opaque_query_off','irradiance_off','reflections_off','skip_discards','skip_intro')
        return dict(mode=mode,precision='FP32',launcher_format91=fmt(before,after,seen),
                    game_format91=fmt(game_before,game_after,game_seen),startup_watch=watch,
                    vendor_test=vendor,dispatch=dispatch,
                    memory=dict(overallocation_advertised=bool(mem_flags&1),overallocation_requested=bool(requested&8),
                                allocation_calls=alloc_calls,out_of_device_memory=oom_calls,
                                first_failed_bytes=first_bytes or None,first_failed_type=first_type-1 if first_type else None,
                                largest_failed_bytes=largest_bytes or None),
                    pipeline_cache=dict(loaded_bytes=cache_read,saved_bytes=cache_written),target=dict(requested='control',
                                pair_seen=pairs,eligible=eligible,applied=applied,fragment_failures=fail,
                                entered=entered,returned=returned,nonzero=failed),
                    requested_serial=mode==4,launcher_proxy_seen=bool(launcher),game_proxy_seen=bool(game),
                    flags={name:bool(flags&(1<<i)) for i,name in enumerate(names)} if game else None,
                    device_id=f'{pci:04x}' if pci else None,serial=bool(serial) if pci else None,
                    fp16_modules=half)

    def flight(self):
        values=LAB.unpack_from(self.view,LAB_OFFSET)
        return lab6.decode(self.view,LAB_OFFSET+LAB.size,values[19],values[18])

    def presents(self):
        return struct.unpack_from("<Q",self.view,8)[0]

    def graphics_log(self):
        return LOG_ID.unpack_from(self.view,LOG_OFFSET)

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
def session(queue,native=False,baseline=False,mode=4):
    if mode not in (1,2,3,4):raise ValueError('Invalid lab mode')
    locator=queue/'profile-polaris3'
    locator.unlink(missing_ok=True)
    token=secrets.token_hex(16)
    size=LAB_OFFSET+LAB.size+lab6.SIZE
    with mmap.mmap(-1,size,tagname='Local\\DoomPascalRT-'+token) as view:
        # Preserve native presentation. Bit 8 enables only the query mask in native.dll.
        struct.pack_into('<4Q',view,COUNTERS.size,int(not native),0,0,8 if native and not baseline else 0)
        LAB.pack_into(view,LAB_OFFSET,mode,*([0]*(LAB.size//8-1)))
        try:
            with locator.open('xb') as stream:
                stream.write(token.encode('ascii'))
            import lab_runtime
            active=Session(view)
            with lab_runtime.attach(active):yield active
        finally:
            locator.unlink(missing_ok=True)
