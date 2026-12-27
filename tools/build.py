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
selected=sys.argv[1:] or modes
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
    run('g++',*flags,'-shared',f'-DLAUNCHER_TEST={int(config!="observe")}',f'-DCAPTURE={int(config in modes[2:])}',f'-DPIPELINE_TEST={int(config in modes[3:])}',f'-DMESH_CHECK={int(config in modes[4:])}',f'-DCOLLECT={int(config=="collect")}',*extra,'src/proxy.cpp',out/'proxy.def',out/'libreal.a','-o',dll)
    assert exports(dll)==allvk
    p=pefile.PE(str(dll))
    for s in p.DIRECTORY_ENTRY_EXPORT.symbols:
        if s.name.decode() not in wrapped: assert s.forwarder==b'vulkan-1_real.'+s.name
    print(mode,len(allvk),'exports',sha(dll),[d.dll.decode() for d in p.DIRECTORY_ENTRY_IMPORT])
    shutil.copyfile(loader,folder/'vulkan-1_real.dll')
run('g++',*flags,'tests/probe.cpp','-o',out/'probe.exe')
guard=out/'guard'
guard.mkdir(exist_ok=True)
shutil.copyfile(loader,guard/'vulkan-1_real.dll')
run('g++',*flags,'tests/guard.cpp',out/'libreal.a','-o',guard/'DOOMTheDarkAges.exe')
if (out/'collect').exists():
    run('g++',*flags,'-DCOLLECT=1','tests/guard.cpp',out/'libreal.a','-o',out/'collect/DOOMTheDarkAges.exe')
