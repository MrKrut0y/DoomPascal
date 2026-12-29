#!/usr/bin/env python3
"""DoomPascal 0.5.8. Linux launcher and isolated Vulkan capability test."""
import ctypes as c
import argparse, json, os, sys, subprocess
from pathlib import Path
VERSION='0.5.8'
LAYER='VK_LAYER_DOOMPASCAL_compat'
ROOT=Path(__file__).resolve().parent
U,P,S=c.c_uint32,c.c_void_p,c.c_char_p

def avx2():
    try:
        with Path('/proc/cpuinfo').open(encoding='ascii',errors='replace') as info:
            flags=[line.partition(':')[2].split() for line in info if line.partition(':')[0].strip()=='flags']
    except OSError:
        return 'unknown'
    if not flags:return 'unknown'
    return 'yes' if all('avx2' in cpu for cpu in flags) else 'no'

def stage(name):
    if sys.argv[1:] in (['--scan'],['--compile']):
        print('probe_stage='+name,file=sys.stderr,flush=True)

class App(c.Structure):
    _fields_=[('type',U),('next',P),('app',S),('version',U),('engine',S),('engineVer',U),('api',U)]
class Instance(c.Structure):
    _fields_=[('type',U),('next',P),('flags',U),('app',c.POINTER(App)),('layers',U),('names',P),('extcount',U),('ext',P)]
class Block(c.Structure):
    _fields_=[('type',U),('next',P),('data',U*512)]
class Ext(c.Structure):
    _fields_=[('name',c.c_char*256),('version',U)]
def scan(compile_rt=False):
    if c.sizeof(P)!=8:raise RuntimeError('64-bit Python required')
    stage('load_vulkan')
    vk=c.WinDLL('vulkan-1.dll',winmode=0x800) if os.name=='nt' else c.CDLL('libvulkan.so.1')
    def fn(name,ret,*args):
        f=getattr(vk,'vk'+name)
        f.restype=ret
        f.argtypes=args
        return f
    def call(f,*args):
        stage(getattr(f,'__name__','vkCreateRayTracingPipelinesKHR'))
        r=f(*args)
        if r:raise RuntimeError(f'{getattr(f,"__name__","RT pipeline")}: VkResult {r}')
    app=App(0,None,b'DoomPascal-probe',1,None,0,(1<<22)|(2<<12))
    info=Instance(1,None,0,c.pointer(app),0,None,0,None)
    if compile_rt and os.getenv('DOOMPASCAL_PROFILE'):
        layer_names=(S*1)(LAYER.encode())
        info.layers=1
        info.names=c.addressof(layer_names)
    inst=P()
    call(fn('CreateInstance',c.c_int,P,P,P),c.byref(info),None,c.byref(inst))
    devices=fn('EnumeratePhysicalDevices',c.c_int,P,P,P)
    extensions=fn('EnumerateDeviceExtensionProperties',c.c_int,P,P,P,P)
    properties=fn('GetPhysicalDeviceProperties2',None,P,P)
    features=fn('GetPhysicalDeviceFeatures2',None,P,P)
    results=[]
    try:
        n=U(32)
        gpus=(P*32)()
        call(devices,inst,c.byref(n),gpus)
        for index,gpu in enumerate(gpus[:n.value]):
            stage('vkGetPhysicalDeviceProperties2 GPU '+str(index))
            dr=Block(1000196000)
            prop=Block(1000059001,c.addressof(dr))
            properties(gpu,c.byref(prop))
            api,driver,vendor,device,kind=prop.data[:5]
            name=bytes(prop.data)[20:276].split(b'\0')[0].decode(errors='replace')
            k=U(2048)
            ext=(Ext*k.value)()
            call(extensions,gpu,None,c.byref(k),ext)
            exts={x.name.decode() for x in ext[:k.value]}
            blocks={}
            f=Block(1000059000)
            for label,stype,required in [
                ('pipeline',1000347000,'VK_KHR_ray_tracing_pipeline'),
                ('as',1000150013,'VK_KHR_acceleration_structure'),
                ('query',1000348013,'VK_KHR_ray_query'),
                ('mesh',1000328000,'VK_EXT_mesh_shader'),
                ('fp16',1000082000,None),('address',1000257000,None)]:
                if (not required or required in exts) and api>=app.api:
                    node=Block(stype,f.next)
                    blocks[label]=node
                    f.next=c.addressof(node)
            stage('vkGetPhysicalDeviceFeatures2 GPU '+str(index))
            features(gpu,c.byref(f))
            flags={k:bool(v.data[1 if k=='mesh' else 0]) for k,v in blocks.items()}
            flags['deferred']='VK_KHR_deferred_host_operations' in exts
            flags['swapchain']='VK_KHR_swapchain' in exts
            results.append(dict(name=name,pci='%04x:%04x'%(vendor,device),radv=dr.data[0]==3,discrete=kind==2,integrated=kind==1,api='%d.%d.%d'%(api>>22,(api>>12)&1023,api&4095),features=flags))
            profile=classify(results[-1])
            results[-1]['status']=status(results[-1])
            simulated=dr.data[0]==3 and 'null hardware' in name.lower()
            probe_pci=os.getenv('DOOMPASCAL_PCI')
            if compile_rt and (not probe_pci or results[-1]['pci']==probe_pci) and (profile or simulated):
                if profile!='pascal' and not all(flags.get(k) for k in REQUIRED):continue
                try:results[-1]['compiled']=smoke(gpu,fn,call,profile=='pascal')
                except RuntimeError as error:results[-1]['error']=str(error)
    finally:
        stage('vkDestroyInstance')
        fn('DestroyInstance',None,P,P)(inst,None)
    return results

REQUIRED=('fp16','pipeline','query','as','address','deferred','swapchain')

def smoke(gpu,fn,call,pascal=False):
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
    names=[b'VK_KHR_acceleration_structure',b'VK_KHR_ray_tracing_pipeline',b'VK_KHR_deferred_host_operations']
    types=[1000257000,1000150013,1000347000]
    if not pascal:
        names.append(b'VK_KHR_ray_query')
        types.extend([1000348013,1000082000])
    ext=(S*len(names))(*names)
    nodes=[]
    for t in types:
        v=Block(t,c.addressof(nodes[-1]) if nodes else None)
        v.data[0]=1
        nodes.append(v)
    di=Device(3,c.addressof(nodes[-1]),0,1,c.pointer(q),0,None,len(ext),ext,None)
    dev=P()
    call(fn('CreateDevice',c.c_int,P,P,P,P),gpu,c.byref(di),None,c.byref(dev))
    layout,mod,pipeline=P(),P(),P()
    try:
        def op(code,*args):return [((len(args)+1)<<16)|code,*args]
        def literal(s):
            raw=s.encode()+b'\0'
            return [int.from_bytes(raw[i:i+4],'little') for i in range(0,len(raw),4)]
        words=([0x07230203,0x00010500,0,5,0]+op(17,4479)+op(10,*literal('SPV_KHR_ray_tracing'))+
            op(14,0,1)+op(15,5313,3,*literal('main'))+op(19,1)+op(33,2,1)+op(54,1,3,0,2)+op(248,4)+op(253)+op(56))
        data=(U*len(words))(*words)
        mi=Module(16,None,0,c.sizeof(data),data)
        call(fn('CreateShaderModule',c.c_int,P,P,P,P),dev,c.byref(mi),None,c.byref(mod))
        call(fn('CreatePipelineLayout',c.c_int,P,P,P,P),dev,c.byref(Layout(30)),None,c.byref(layout))
        entry=Stage(18,None,0,256,mod,b'main',None)
        group=Group(1000150016,None,0,0,0xffffffff,0xffffffff,0xffffffff,None)
        pi=Pipeline(1000150015,None,0,1,c.pointer(entry),1,c.pointer(group),1,None,None,None,layout,None,-1)
        addr=fn('GetDeviceProcAddr',P,P,S)(dev,b'vkCreateRayTracingPipelinesKHR')
        if not addr:raise RuntimeError('missing RT pipeline function')
        create=c.CFUNCTYPE(c.c_int,P,P,P,U,P,P,P)(addr)
        call(create,dev,None,None,1,c.byref(pi),None,c.byref(pipeline))
        if not pipeline:raise RuntimeError('null pipeline')
        return True
    finally:
        for kind,obj in [('Pipeline',pipeline),('PipelineLayout',layout),('ShaderModule',mod)]:
            if obj:fn('Destroy'+kind,None,P,P,P)(dev,obj,None)
        fn('DestroyDevice',None,P,P)(dev,None)

# Polaris, Vega, Navi 1x. Only enable emulation on a matching RADV device.
DEVICES={'1002:'+i for i in '67df 6fdf 687f 6863 66af 731f 7310 7340 7360'.split()}
def target(dev):
    return dev['radv'] and dev['discrete'] and dev['pci'] in DEVICES

def emulation(env,devices):
    result=dict(env)
    if any(not all(d['features'].get(k) for k in ('pipeline','as','query')) for d in devices):
        result['radv_emulate_rt']='true'
    if any((d['pci'] in ('1002:67df','1002:6fdf') or 'RADV POLARIS10' in d['name']) and not d['features'].get('fp16') for d in devices):
        result['radv_enable_float16_gfx8']='true'
    return result

def probe(env,compile_rt):
    try:
        cp=subprocess.run([sys.executable,os.path.abspath(__file__),'--compile' if compile_rt else '--scan'],
                          text=True,errors='replace',capture_output=True,timeout=45,env=env)
    except subprocess.TimeoutExpired as exc:
        tail=(exc.stderr or b'').decode(errors='replace')[-320:]
        raise RuntimeError('Vulkan probe timed out after 45 s. '+tail) from exc
    if cp.returncode:
        raise RuntimeError('Vulkan probe failed (%d) %s'%(cp.returncode,cp.stderr[-320:]))
    if compile_rt and env.get('DOOMPASCAL_PROFILE') in ('rt_off','rt_off_native'):
        if 'DoomPascal: RT Off stages=1 ' not in cp.stderr:
            raise RuntimeError('RT Off layer did not replace the test RT shader.')
    cards=json.loads(cp.stdout)
    if not cards:raise RuntimeError('No Vulkan devices found. Check the GPU driver and Vulkan ICD.')
    return cards

def eligible(dev):
    return target(dev) and dev.get('compiled',False) and 'null hardware' not in dev['name'].lower() and all(dev['features'].get(k) for k in REQUIRED)

def status(dev):
    if 'null hardware' in dev['name'].lower():return 'null_hardware'
    vendor=dev['pci'].split(':')[0]
    if vendor not in ('10de','1002','8086'):return 'unsupported_vendor'
    if not dev['discrete'] and not (vendor in ('1002','8086') and dev.get('integrated')):return 'not_discrete'
    flags=dev['features']
    api=tuple(int(i) for i in dev.get('api','0.0').split('.')[:2])
    if api<(1,2):return 'need_vulkan_1_2'
    raster=not flags.get('pipeline') and not flags.get('query')
    if raster and api>=(1,3) and flags.get('address') and flags.get('swapchain'):return 'rt_off'
    if target(dev):return 'linux_radv'
    if raster and api<(1,3):return 'need_vulkan_1_3'
    if not flags.get('address'):return 'need_buffer_device_address'
    if not flags.get('swapchain'):return 'need_swapchain'
    if not flags.get('pipeline'):return 'need_ray_tracing_pipeline'
    if not flags.get('as'):return 'need_acceleration_structure'
    if not flags.get('deferred'):return 'need_deferred_host_operations'
    if not flags.get('query') and vendor!='10de':return 'need_ray_query'
    if flags.get('query') and not flags.get('fp16'):return 'need_native_fp16'
    return 'native_rt' if flags.get('query') else 'pascal'

def classify(dev):
    result=status(dev)
    return result if result in ('rt_off','linux_radv','native_rt','pascal') else None

def configure(profile,dev,env):
    if profile=='linux_radv':return emulation(env,[dev])
    path=ROOT/'layer'
    if not (path/'layer.json').is_file() or not (path/'libDoomPascal.so').is_file():
        raise RuntimeError('Extract the whole archive including linux/layer.')
    result=dict(env,DOOMPASCAL_PROFILE=profile,DOOMPASCAL_PCI=dev['pci'])
    key='VK_LAYER_PATH' if env.get('VK_LAYER_PATH') else 'VK_ADD_LAYER_PATH'
    for k,value in [(key,str(path)),('VK_INSTANCE_LAYERS',LAYER)]:
        result[k]=':'.join([value]+[v for v in env.get(k,'').split(':') if v and v!=value])
    return result

def run(args):
    if args in (['--compile'],['--scan']):
        print(json.dumps(scan(args[0]=='--compile')))
        return 0
    if len(args)==1 and args[0] in ('--check-updates','--disable-updates','--enable-updates'):
        import notice
        return notice.command(args[0],VERSION)
    # Steam owns all tokens after the separator, including any matching launcher flags.
    split=args.index('--') if '--' in args else len(args)
    cmd=list(args[split+1:])
    parser=argparse.ArgumentParser(allow_abbrev=False,description='Steam: -- %command% | Direct: --choose-folder or --game-dir PATH')
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--choose-folder',action='store_true')
    source.add_argument('--game-dir',metavar='PATH')
    parser.add_argument('--runner',choices=('wine','wine64','umu-run'))
    parser.add_argument('--prefix',metavar='PATH',help='Existing Wine prefix for direct launch')
    for flag in ('no-intro','rt-off','rt-baseline','diagnose'):
        parser.add_argument('--'+flag,action='store_true')
    options=parser.parse_args(args[:split])
    skip,baseline,off=options.no_intro,options.rt_baseline,options.rt_off
    if baseline and off:raise RuntimeError('Choose either --rt-off or --rt-baseline.')
    direct=options.choose_folder or options.game_dir is not None
    if split<len(args) and (direct or options.diagnose or not cmd):
        raise RuntimeError('Use -- %command% only for a Steam launch without folder options.')
    if not direct and (options.runner or options.prefix is not None):
        raise RuntimeError('--runner and --prefix need --choose-folder or --game-dir.')
    diagnostic=options.diagnose or not (direct or cmd)
    if sys.platform!='linux':raise RuntimeError('Use DoomPascal.exe on Windows.')
    if any(os.getenv(k) for k in ('RADV_FORCE_FAMILY','AMD_FORCE_FAMILY','RADV_NULL_DEVICE')):
        print('Simulation detected. Refusing to start a game with null hardware.')
        return 2
    game_dir=None
    if direct:
        import game_folder
        folder=game_folder.choose() if options.choose_folder else options.game_dir
        if folder is None:return 0
        cmd,game_dir,overrides=game_folder.prepare(folder,options.runner,options.prefix)
        print('Direct:',cmd[0],'|',game_dir,flush=True)
    elif not diagnostic and os.getenv('SteamAppId',os.getenv('SteamGameId'))!='3017860':
        raise RuntimeError('Launch only through Steam AppID 3017860.')
    if not diagnostic:
        try:
            import notice
            notice.start(VERSION)
        except (ImportError,OSError):
            pass
    cpu=avx2()
    print('avx2='+cpu,flush=True)
    if cpu=='no':print('Warning: AVX2 not reported. The game may crash. The AVX2 check does not block launch.',flush=True)
    initial=probe(os.environ,False)
    print('Vulkan:',json.dumps(initial,ensure_ascii=True),flush=True)
    choice=next(((m,d) for discrete in (True,False)
                 for m in ('native_rt','pascal','rt_off','linux_radv')
                 for d in initial if d['discrete']==discrete and classify(d)==m),None)
    if not choice:
        print('No compatible GPU. See status above. RT Off requires Vulkan 1.3, buffer device address and swapchain on compatible AMD, Intel or discrete NVIDIA graphics.')
        return 1
    profile,dev=choice
    if off and profile!='rt_off':
        if profile not in ('native_rt','pascal') or tuple(map(int,dev['api'].split('.')[:2]))<(1,3):
            raise RuntimeError('RT Off needs a compatible GPU with Vulkan 1.3.')
        profile='rt_off_native' if profile=='native_rt' else 'rt_off'
    if baseline:
        if profile!='native_rt':raise RuntimeError('Baseline requires native RT Performance support.')
        profile='baseline'
    # A layer-enabled RT Off probe must advertise the replacement pipeline.
    # Test only a private shader. Never retry a game process after a failure.
    def preflight(mode):
        if mode in ('pascal','rt_off','rt_off_native'):
            import worker
            worker.check(mode)
        env=configure(mode,dev,os.environ)
        cards=probe(env,True)
        print('Driver test:',json.dumps(cards,ensure_ascii=True),flush=True)
        for c in cards:
            if c['pci']!=dev['pci'] or not c.get('compiled'):continue
            if mode=='linux_radv':
                if eligible(c):return env
            elif mode=='rt_off':
                if classify(c)=='native_rt' and classify(dev) in ('pascal','rt_off'):return env
                if target(c) and all(c['features'].get(k) for k in REQUIRED):return env
            elif classify(c)==classify(dev):return env
        raise RuntimeError('Pipeline test failed. Check the driver and Vulkan layer path.')
    try:env=preflight(profile)
    except (RuntimeError,subprocess.TimeoutExpired) as exc:
        if off or profile!='rt_off' or not target(dev):raise
        print('RT Off preflight:',exc,'Trying RADV software RT.',flush=True)
        profile='linux_radv'
        env=preflight(profile)
    print('profile='+profile+' | '+dev['name']+' | Gameplay unverified.',flush=True)
    if diagnostic:return 0
    if direct:env.update(overrides)
    if profile in ('linux_radv','pascal','rt_off','rt_off_native'):
        flags=[('+r_allowRayTracingOnOlderGPUs','1'),('+r_rayTraceOpaqueUseRayQueries','0'),
               ('+r_irradianceVolume','0'),('+r_raytracedReflections','0')]
        if profile in ('pascal','rt_off','rt_off_native'):flags.append(('+r_skipImageDiscards','1'))
        for key,val in flags:
            if key not in cmd:cmd.extend([key,val])
    if skip and '+com_skipIntroVideo' not in cmd:cmd.extend(['+com_skipIntroVideo','1'])
    if profile in ('pascal','rt_off','rt_off_native'):
        import worker
        if direct:return worker.launch(cmd,env,game_dir)
        return worker.launch(cmd,env)
    if direct:return subprocess.run(cmd,cwd=game_dir,env=env).returncode
    os.execvpe(cmd[0],cmd,env)

if __name__=='__main__':
    try:sys.exit(run(sys.argv[1:]))
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as exc:
        print('DoomPascal:',exc,file=sys.stderr)
        sys.exit(1)
