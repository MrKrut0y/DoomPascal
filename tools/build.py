from pathlib import Path
import hashlib, pefile, shutil, subprocess, sys
out=Path('build')
headers=out/'Vulkan-Headers-1.4.312/include'
loader=Path(r'C:\Windows\System32\vulkan-1.dll')
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def exports(path):
    pe=pefile.PE(str(path),fast_load=True)
    pe.parse_data_directories(directories=[0])
    return {s.name.decode():s.ordinal for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
def run(*args):
    subprocess.run(list(map(str,args)),check=True)
assert sha(headers/'vulkan/vulkan_core.h')=='9b03dbd8accfebb05947fa7d80dc186add1987d25b083c68e056b6a937724522'
if 'portable' in sys.argv:
    from device_registry import generate
    generate(headers,headers.parent/'registry/vk.xml',out/'features.inc')
assert sha(loader)==sha(Path('originals/vulkan-1_real.dll')), 'System Vulkan changed. Recheck exports and backup.'
allvk=exports(loader)
wrapped=set(('vkGetInstanceProcAddr vkGetDeviceProcAddr vkEnumerateDeviceExtensionProperties '
             'vkGetPhysicalDeviceFeatures vkGetPhysicalDeviceFeatures2 vkGetPhysicalDeviceProperties '
             'vkGetPhysicalDeviceProperties2 vkGetPhysicalDeviceFormatProperties2 vkCreateDevice '
             'vkCreateShaderModule vkCreateGraphicsPipelines vkCreateComputePipelines vkCreateInstance '
             'vkAcquireNextImageKHR vkAcquireNextImage2KHR vkGetDeviceQueue vkGetDeviceQueue2 '
             'vkDestroyDevice vkDestroySemaphore vkQueueSubmit vkQueueSubmit2 '
             'vkCreateCommandPool vkDestroyCommandPool vkAllocateCommandBuffers vkFreeCommandBuffers vkBeginCommandBuffer vkCmdBindPipeline vkCmdDispatch vkCmdDispatchBase vkCmdDispatchIndirect vkCmdBeginRenderPass vkCmdEndRenderPass vkCmdBeginRenderPass2 vkCmdEndRenderPass2 vkCmdBeginRendering vkCmdEndRendering '
             'vkCreateSwapchainKHR vkQueuePresentKHR').split())
assert wrapped<=allvk.keys()
modes=['observe','launcher','capture','pipeline','meshcheck','collect']
selected=[x for x in sys.argv[1:] if x!='--lab-check'] or modes
(out/'real.def').write_text('LIBRARY "vulkan-1_real.dll"\nEXPORTS\n'+'\n'.join(sorted(allvk))+'\n')
run('dlltool','-d',out/'real.def','-l',out/'libreal.a')
cfg='LIBRARY "vulkan-1.dll"\nEXPORTS\n'
for name,ordinal in allvk.items():
    target='trace_'+name if name in wrapped else f'"vulkan-1_real".{name}'
    cfg+=f'{name}={target} @{ordinal}\n'
(out/'proxy.def').write_text(cfg)
flags=['-std=c++17','-Wall','-Wextra','-Wno-missing-field-initializers','-Wno-cast-function-type','-O2','-static','-I',headers,'-Wl,--no-insert-timestamp']
for mode in selected:
    assert mode in modes+['replay','live','portable']
    extra=[]
    if mode=='portable':
        extra=['-DLIVE=1','-DPORTABLE=1','-s']
        run('g++',*flags,'-s','tools/vkcheck.cpp','-o',out/'vkcheck.exe')
        run('g++',*flags,'tests/compat.cpp','-o',out/'compat-test.exe')
        run(out/'compat-test.exe')
        run('g++',*flags,'tests/native_rt.cpp','-o',out/'native-test.exe')
        run(out/'native-test.exe')
        native={'vkGetInstanceProcAddr','vkGetDeviceProcAddr','vkCreateDevice','vkDestroyDevice',
                'vkCreateShaderModule','vkQueuePresentKHR'}
        assert native<=set(allvk)
        import startup_registry
        registry=headers.parent/'registry/vk.xml'
        startup_registry.generate(registry,out/'native_calls.inc',native)
        startup_registry.generate(registry,out/'pascal_calls.inc',wrapped)
        portable_lines=(out/'proxy.def').read_text().splitlines()
        for i,line in enumerate(portable_lines):
            name=line.split('=')[0]
            if name in startup_registry.COMMANDS:
                portable_lines[i]=f'{name}=startup_{name} @{allvk[name]}'
        (out/'pascal.def').write_text(chr(10).join(portable_lines)+chr(10))
        lines=['LIBRARY "vulkan-1.dll"','EXPORTS']
        for name,ordinal in allvk.items():
            target='trace_'+name if name in native else f'"vulkan-1_real".{name}'
            if name in startup_registry.COMMANDS:target="startup_"+name
            lines.append(f'{name}={target} @{ordinal}')
        (out/'native.def').write_text(chr(10).join(lines)+chr(10))
        run('g++',*flags,'-s','-shared','src/native_rt.cpp',out/'native.def',out/'libreal.a','-o',out/'native.dll')
        assert exports(out/'native.dll')==allvk
        for sym in pefile.PE(str(out/'native.dll')).DIRECTORY_ENTRY_EXPORT.symbols:
            if sym.name.decode() not in native|startup_registry.COMMANDS:assert sym.forwarder==b'vulkan-1_real.'+sym.name
        # Dedicated RT Off proxy. The pinned game imports only Vulkan 1.3 loader symbols.
        subset={n:allvk[n] for n in Path('tools/vk13.txt').read_text().splitlines()}
        amd_wrapped=wrapped | set('vkCmdBindDescriptorSets vkCmdPushConstants vkCreatePipelineLayout vkCreateDescriptorSetLayout vkCreateDescriptorPool vkUpdateDescriptorSets vkCreateBuffer vkCmdPipelineBarrier2 vkCmdPipelineBarrier vkCmdWriteTimestamp vkCmdWriteTimestamp2 vkCreateQueryPool vkDestroyQueryPool vkGetQueryPoolResults vkCmdCopyQueryPoolResults'.split())
        import startup_registry
        startup_registry.generate(headers.parent/'registry/vk.xml',out/'startup.inc',amd_wrapped)
        assert (amd_wrapped | startup_registry.COMMANDS)<=subset.keys()
        lines=['LIBRARY "vulkan-1.dll"','EXPORTS']
        for name,ordinal in subset.items():
            target='trace_'+name if name in amd_wrapped else f'"vulkan-1_real".{name}'
            if name in startup_registry.COMMANDS:target='startup_'+name
            lines.append(f'{name}={target} @{ordinal}')
        (out/'amd.def').write_text(chr(10).join(lines)+chr(10))
        amd_flags=['-DAMD_RASTER=1','-DLAUNCHER_TEST=1','-DCAPTURE=1','-DPIPELINE_TEST=1','-DMESH_CHECK=1','-DCOLLECT=1',*extra]
        def amd_build(filename,*opts):
            run('g++',*flags,'-shared',*amd_flags,*opts,'src/proxy.cpp',out/'amd.def',out/'libreal.a','-o',out/filename)
            assert exports(out/filename)==subset
            pe=pefile.PE(str(out/filename))
            for lib in pe.DIRECTORY_ENTRY_IMPORT:
                if lib.dll.lower()==b'vulkan-1_real.dll':
                    assert all(x.name.decode() in subset for x in lib.imports)
            for sym in pe.DIRECTORY_ENTRY_EXPORT.symbols:
                if sym.name.decode() not in amd_wrapped|startup_registry.COMMANDS:assert sym.forwarder==b'vulkan-1_real.'+sym.name
                else:assert sym.forwarder is None
        amd_build('amd.dll')
        amd_build('off-native.dll','-DNATIVE_OFF=1')
        names=[line.split('(',1)[1].split(',',1)[0] for line in (out/'startup.inc').read_text().splitlines()]
        names.append('vkQueueSubmit2KHR')
        assert len(names)<80
        Path('tools/freeze_apis.py').write_text('NAMES='+repr(names)+'\n',encoding='ascii',newline='\n')
        run('g++',*flags,'-s','tests/freeze_probe.cpp','-o',out/'freeze_probe.exe')
        if '--lab-check' in sys.argv:
            run(sys.executable,'tests/amd_fixture.py')
            amd_build('lab-test.dll','-DAMD_LAB_FIXTURE=1')
            run('g++',*flags,'-s','-I.','tests/lab_probe.cpp','-o',out/'AMD-Lab-Check.exe')
        run('g++',*flags,*extra,'tests/channel.cpp','-o',out/'portable-channel-test.exe')
    if mode in ['replay','live']:
        from cache import build_table
        build_table(mode=='live')
        extra=['-DREPLAY=1',out/'cache.o']
        if mode=='live':
            (out/'channel').mkdir(exist_ok=True)
            path=(out/'channel').resolve().as_posix()
            (out/'channel_path.hpp').write_text(f'constexpr auto queuePath=L"{path}/";\n',encoding='utf8')
            extra+=['-DLIVE=1']
            run('g++',*flags,'tests/channel.cpp','-o',out/'channel-test.exe')
    folder=out/mode
    folder.mkdir(exist_ok=True)
    dll=folder/'vulkan-1.dll'
    config='collect' if mode in ['replay','live','portable'] else mode
    run('g++',*flags,'-shared',f'-DLAUNCHER_TEST={int(config!="observe")}',f'-DCAPTURE={int(config in modes[2:])}',f'-DPIPELINE_TEST={int(config in modes[3:])}',f'-DMESH_CHECK={int(config in modes[4:])}',f'-DCOLLECT={int(config=="collect")}',*extra,'src/proxy.cpp',out/('pascal.def' if mode=='portable' else 'proxy.def'),out/'libreal.a','-o',dll)
    assert exports(dll)==allvk
    p=pefile.PE(str(dll))
    for s in p.DIRECTORY_ENTRY_EXPORT.symbols:
        if s.name.decode() not in wrapped and (mode!='portable' or s.name.decode() not in startup_registry.COMMANDS): assert s.forwarder==b'vulkan-1_real.'+s.name
    print(mode,len(allvk),'exports',sha(dll),[d.dll.decode() for d in p.DIRECTORY_ENTRY_IMPORT])
    shutil.copyfile(loader,folder/'vulkan-1_real.dll')
run('g++',*flags,'tests/probe.cpp','-o',out/'probe.exe')
guard=out/'guard'
guard.mkdir(exist_ok=True)
shutil.copyfile(loader,guard/'vulkan-1_real.dll')
run('g++',*flags,'tests/guard.cpp',out/'libreal.a','-o',guard/'DOOMTheDarkAges.exe')
if (out/'collect').exists():
    run('g++',*flags,'-DCOLLECT=1','tests/guard.cpp',out/'libreal.a','-o',out/'collect/DOOMTheDarkAges.exe')
