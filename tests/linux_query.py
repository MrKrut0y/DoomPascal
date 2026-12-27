"""Exercise two shader module creations through the actual Vulkan loader."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import doompascal as dp
from doompascal import c,P,S,U,Block

def smoke(gpu,fn,call):
    # Compile a private, empty ray generation stage. No game assets or GPU submissions.
    class Queue(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('family',U),('count',U),('priority',c.POINTER(c.c_float))]
    class Device(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('count',U),('queue',c.POINTER(Queue)),('layers',U),('names',P),('n',U),('extensions',c.POINTER(S)),('features',P)]
    class Layout(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('n',U),('sets',P),('m',U),('ranges',P)]
    class Module(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('length',c.c_size_t),('words',c.POINTER(U))]
    class Stage(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('stage',U),('shader',P),('name',S),('spec',P)]
    class Group(c.Structure):
        _fields_=[('type',U),('next',P),('kind',U),('general',U),('hit',U),('any',U),('intersect',U),('handle',P)]
    class Pipeline(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('n',U),('stage',c.POINTER(Stage)),('m',U),('groups',c.POINTER(Group)),('depth',U),('libs',P),('iface',P),('dynamic',P),('layout',P),('base',P),('index',c.c_int)]
    qs=(U*(32*6))()
    count=U(32)
    fn('GetPhysicalDeviceQueueFamilyProperties',None,P,P,P)(gpu,c.byref(count),qs)
    idx=next((i for i in range(count.value) if qs[6*i]&2 and qs[6*i+1]),None)
    if idx is None:raise RuntimeError('no compute queue')
    q=Queue(2,None,0,idx,1,c.pointer(c.c_float(1)))
    ext=(S*4)(b'VK_KHR_acceleration_structure',b'VK_KHR_ray_tracing_pipeline',b'VK_KHR_deferred_host_operations',b'VK_KHR_ray_query')
    nodes=[]
    for t in (1000257000,1000150013,1000347000,1000348013,1000082000):
        v=Block(t,c.addressof(nodes[-1]) if nodes else None)
        v.data[0]=1
        nodes.append(v)
    di=Device(3,c.addressof(nodes[-1]),0,1,c.pointer(q),0,None,len(ext),ext,None)
    dev=P()
    call(fn('CreateDevice',c.c_int,P,P,P,P),gpu,c.byref(di),None,c.byref(dev))
    layout,mod,pipeline=P(),P(),P()
    class Binding(c.Structure):
        _fields_=[('binding',U),('kind',U),('n',U),('stage',U),('sampler',P)]
    class CP(c.Structure):
        _fields_=[('type',U),('next',P),('flags',U),('stage',Stage),('layout',P),('base',P),('index',c.c_int)]
    desc=P()
    try:
        bindings=(Binding*2)(Binding(0,7,1,32,None),Binding(1,1000150000,1,32,None))
        dl=Layout(32,None,0,2,c.addressof(bindings),0,None)
        call(fn('CreateDescriptorSetLayout',c.c_int,P,P,P,P),dev,c.byref(dl),None,c.byref(desc))
        li=Layout(30,None,0,1,c.addressof(desc),0,None)
        call(fn('CreatePipelineLayout',c.c_int,P,P,P,P),dev,c.byref(li),None,c.byref(layout))
        for file in ('query.spv','query.spv'):
            raw=open(file,'rb').read()
            data=(U*(len(raw)//4)).from_buffer_copy(raw)
            mi=Module(16,None,0,c.sizeof(data),data)
            call(fn('CreateShaderModule',c.c_int,P,P,P,P),dev,c.byref(mi),None,c.byref(mod))
            entry=Stage(18,None,0,32,mod,b'main',None)
            pi=CP(29,None,0,entry,layout,None,-1)
            call(fn('CreateComputePipelines',c.c_int,P,P,U,P,P,P),dev,None,1,c.byref(pi),None,c.byref(pipeline))
            assert pipeline.value
            print('PASS native VkComputePipeline',file,flush=True)
            fn('DestroyPipeline',None,P,P,P)(dev,pipeline,None)
            pipeline=P()
            fn('DestroyShaderModule',None,P,P,P)(dev,mod,None)
            mod=P()
        return True
    finally:
        for kind,obj in [('Pipeline',pipeline),('PipelineLayout',layout),('DescriptorSetLayout',desc),('ShaderModule',mod)]:
            if obj:fn('Destroy'+kind,None,P,P,P)(dev,obj,None)
        fn('DestroyDevice',None,P,P)(dev,None)


dp.smoke=lambda gpu,fn,call,pascal:smoke(gpu,fn,call)
# Simulate the app name for the synthetic shader. Production scanning excludes software adapters.
app=dp.App
dp.App=lambda *a:app(a[0],a[1],b'DOOMTheDarkAges.exe',*a[3:])
dp.classify=lambda d:'native_rt'
assert dp.scan(True)[0].get('compiled')
