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
    supported=[('67df','Radeon (TM) RX 470 Graphics'),('67df','Radeon RX 480'),
               ('67df','Radeon RX 570 Series'),('67df','Radeon RX 580 Series'),
               ('6fdf','AMD Radeon RX 580 2048SP')]
    excluded=[('731f','Radeon RX 5700 XT'),('15e7','AMD Radeon Graphics'),
              ('67df','Radeon Pro 580'),('67df','Radeon RX 590'),('67ff','Radeon RX 570')]
    for pci,card in supported+excluded:
        ok=(pci,card) in supported
        with rtstats.session(queue,mode=1) as stats:
            subprocess.run([launcher,pci,card,str(int(ok))],cwd=base,timeout=15,check=True)
            fmt=stats.lab()['launcher_format91']
            assert fmt['queries']==int(ok)
            if ok:assert fmt['adjusted'] and fmt['original']=='00000058' and fmt['reported']=='20000058'
            assert not stats.lab()['game_format91']['queries']
        if not ok:
            with rtstats.session(queue,mode=1) as stats:
                subprocess.run([exe,pci,card,'0'],cwd=base,timeout=15,check=True)
                assert not stats.lab()['game_format91']['queries']
    print('PASS separate launcher probe and excluded cards in both processes',flush=True)
    for pci,card in supported:
        for mode in (1,2,3,4):
            with rtstats.session(queue,mode=mode) as stats:
                subprocess.run([exe,pci,card,'1'],cwd=base,timeout=15,check=True)
                flight=stats.flight()
                assert flight['as_build_sizes']==dict(device_lookups=2,device_resolved=2,calls=1)
                assert stats.lab()['game_format91']==dict(queries=2,original='00000058',reported='20000058',adjusted=True)
                assert flight['open_calls'][-1]['api']=='vkGetSwapchainImagesKHR'
                assert flight['milestones']['vkCreateSwapchainKHR']==1
                queries={e['api']:e for e in flight['lookups']['entries']}
                assert queries['vkCmdPipelineBarrier2KHR']['game_available']==(mode!=4)
                assert not queries['vkCreateImage']['game_available']
                assert not queries['vkCreateImage']['loader_available']
                x=stats.lab()
                vendor=x['vendor_test']
                assert vendor['neutral_queries']==(2 if mode in (1,2) else 0)
                assert len(vendor['hidden'])==(3 if mode in (1,2,3) else 0)
                assert vendor['requested_by_engine']==['VK_AMD_memory_overallocation_behavior']
                assert x['memory']==dict(overallocation_advertised=True,overallocation_requested=True,
                    allocation_calls=3,out_of_device_memory=2,first_failed_bytes=512<<20,
                    first_failed_type=2,largest_failed_bytes=768<<20),x['memory']
                dispatch=x['dispatch']
                assert dispatch['non_default_rate_calls']==int(mode!=4)
                assert len(dispatch['missing'])==7
                assert len(dispatch['bridged'])==[7,7,7,0][mode-1]
                assert dispatch['sync2_enabled'] and not dispatch['sync2_added']
                assert not x['launcher_format91']['queries'] and x['startup_watch']['enabled']
                assert x['device_id']==pci and x['serial']==(mode==4)
                assert x['game_proxy_seen'] and not x['flags']['older_gpu']
                s={}
                g=pipeline_trace.report(*stats.graphics_log(),s)
                correlated={}
                pipeline_trace.report(*stats.graphics_log(),correlated,s['incomplete'][0]['thread'])
                assert correlated['last_calls_on_fault_thread'][-1]==s['incomplete'][0]
                assert s['incomplete_count']==1 and s['incomplete'][0]['api']=='vkGetSwapchainImagesKHR'
                assert not s['malformed_lines'] and g['started']==0
        print('PASS mock',card,pci,'all 4 modes and early interruption',flush=True)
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
