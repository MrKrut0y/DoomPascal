import tempfile,os,sys,subprocess,shutil,json
from pathlib import Path
root=Path.cwd()
sys.path.insert(0,str(root/'tools'))
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    import pascal as p,rtstats,pipeline_trace
    base=Path(tmp)
    queue=p.HOME/'build/channel-v3'
    queue.mkdir(parents=True)
    (p.HOME/'evidence').mkdir()
    exe=base/'DOOMTheDarkAges.exe'
    shutil.copyfile(Path(os.environ['WINDIR'])/'System32/vulkan-1.dll',base/'vulkan-1_real.dll')
    flags=['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include']
    subprocess.run([*flags,'tests/startup_interrupted.cpp','build/libreal.a','-o',exe],check=True)
    launcher=base/'idTechLauncher.exe'
    shutil.copyfile(exe,launcher)
    boards=[('67df','Radeon (TM) RX 470 Graphics'),('67df','Radeon RX 480'),
            ('67df','AMD Radeon RX 570 Series'),('67df','Radeon RX 580 Series'),('6fdf','RX580 2048SP')]
    other=[('731f','Radeon RX 5700'),('67df','Radeon RX 5700'),('67df','Radeon RX 590'),
           ('67df','Radeon Pro RX 580'),('15e7','AMD Radeon Graphics'),('67ff','RX 580')]
    for pci,card in boards+other:
        eligible=(pci,card) in boards
        with rtstats.session(queue,mode=1) as stats:
            subprocess.run([launcher,pci,card,str(int(eligible))],cwd=base,timeout=15,check=True)
            fmt=stats.lab()['launcher_format91']
            assert fmt['queries']==int(eligible)
            if eligible:
                assert fmt['adjusted'] and fmt['original']=='00000058' and fmt['reported']=='20000058'
    print('PASS launcher-only format adjustment and unaffected device',flush=True)
    for pci,card in boards:
        for mode in (1,2,3,4):
            with rtstats.session(queue,mode=mode) as stats:
                subprocess.run([exe,pci,card,"1"],cwd=base,timeout=15,check=True)
                x=stats.lab()
                dispatch=x['dispatch']
                assert dispatch['non_default_rate_calls']==int(mode in (1,2))
                assert len(dispatch['missing'])==7
                assert len(dispatch['bridged'])==[7,1,6,0][mode-1]
                assert dispatch['sync2_enabled'] and not dispatch['sync2_added']
                assert not x['launcher_format91']['queries'] and x['startup_watch']['enabled']
                assert x['precision']=='FP32' and x['device_id']==pci and x['serial']==(mode==4)
                assert x['game_proxy_seen'] and not x['flags']['older_gpu']
                s={}
                g=pipeline_trace.report(*stats.graphics_log(),s)
                correlated={}
                pipeline_trace.report(*stats.graphics_log(),correlated,s['incomplete'][0]['thread'])
                assert correlated['last_calls_on_fault_thread'][-1]==s['incomplete'][0]
                assert s['incomplete_count']==1 and s['incomplete'][0]['api']=='vkGetSwapchainImagesKHR'
                assert not s['malformed_lines'] and g['started']==0
        print('PASS mock',pci,card,'all 4 modes and early interruption',flush=True)
    # Call actual lab DLL from both processes with and without the launch flag.
    shutil.copy2('build/payload/amd.dll',base/'vulkan-1.dll')
    src=base/'marker.cpp'
    src.write_text('''#include <windows.h>
#include <cassert>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan_core.h>
int main(){
    auto lib=LoadLibraryExW(L"vulkan-1.dll",nullptr,LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    assert(lib);
    auto get=(PFN_vkGetInstanceProcAddr)GetProcAddress(lib,"vkGetInstanceProcAddr");
    assert(get);
    auto create=(PFN_vkCreateInstance)get(VK_NULL_HANDLE,"vkCreateInstance");
    assert(create);
    VkInstanceCreateInfo info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    VkInstance i{};
    assert(create(&info,nullptr,&i)==VK_SUCCESS);
    auto destroy=(PFN_vkDestroyInstance)get(i,"vkDestroyInstance");
    assert(destroy);
    destroy(i,nullptr);
}''')
    subprocess.run([*flags,src,'-o',exe],check=True)
    other=base/'idTechLauncher.exe'
    shutil.copy2(exe,other)
    for has_flag in (False,True):
        with rtstats.session(queue,mode=2) as stats:
            subprocess.run([other],cwd=base,check=True,timeout=20)
            assert stats.lab()['launcher_proxy_seen'] and not stats.lab()['game_proxy_seen']
            subprocess.run([exe,*(p.launch_flags(True)[2:] if has_flag else [])],cwd=base,check=True,timeout=20)
            assert stats.lab()['game_proxy_seen'] and all(v==has_flag for v in stats.lab()['flags'].values())
            assert stats.finish()['attached']==int(has_flag)
            p.REPORT_PATH=None
            path=p.save_lab(dict(phase='finished',launch='steam'),stats)
            assert json.loads(path.read_bytes())['activation']==('device_not_confirmed' if has_flag else 'no_launch_flag')
            print('PASS real DLL, launcher and game calls with flags',has_flag)
