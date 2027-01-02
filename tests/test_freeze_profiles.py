"""Exercise the four packaged DLLs on one AMD/Intel device with test shaders."""
import os, shutil, sys, subprocess, tempfile
from pathlib import Path
sys.path[:0]=['tools','tests']
import freeze, rtstats
from graphics_trace import shaders

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    queue=work/'DoomPascalAlpha1/build/channel-v3'
    queue.mkdir(parents=True)
    shaders(work)
    src=work/'probe.cpp'
    code=Path('tests/graphics_probe.cpp').read_text().replace('L"amd.dll"','L"vulkan-1.dll"')
    code=code.replace('assert(vkCreateDevice(gpu,&dc,nullptr,&d)==VK_SUCCESS);',
        'auto status=vkCreateDevice(gpu,&dc,nullptr,&d); if(status==VK_ERROR_FEATURE_NOT_PRESENT)return 12; assert(status==VK_SUCCESS);')
    src.write_text(code)
    exe=work/'DOOMTheDarkAges.exe'
    subprocess.run(['g++','-std=c++17','-O1','-static','-Ibuild/Vulkan-Headers-1.4.312/include',src,'-o',exe],check=True)
    shutil.copyfile(Path(os.environ['SystemRoot'])/'System32/vulkan-1.dll',work/'vulkan-1_real.dll')
    for dll in ('amd','proxy','native','off-native'):
        shutil.copyfile(Path('build/payload')/(dll+'.dll'),work/'vulkan-1.dll')
        with rtstats.options(dll,'auto',True,True,True),rtstats.session(queue,native=dll=='native') as session:
            result=subprocess.run([exe,'+r_allowRayTracingOnOlderGPUs','1'],cwd=work,
                env={**os.environ,'LOCALAPPDATA':tmp,'TEMP':tmp,'TMP':tmp},timeout=30)
            active,totals,dropped=freeze.snapshot(session.view)
            assert not active and not dropped
            if result.returncode==12:
                assert dll in ('proxy','off-native','amd') and totals['vkCreateDevice'][5]==-8
                print('Profile unavailable on this GPU, verified clean rejection:',dll)
                continue
            result.check_returncode()
            assert session.graphics_log()[0] and totals['vkCreateGraphicsPipelines'][0]==8
            for key,count in [('vkDestroyPipeline',16),('vkDestroyRenderPass',1),('vkDestroyPipelineLayout',1)]:
                assert totals[key][0]==count,(dll,key,totals.get(key))
            print('PASS',dll,'create via GDPA and cleanup via exported functions')
