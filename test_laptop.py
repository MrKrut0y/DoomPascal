"""Local Vulkan integration only. No game, game installation or account required."""
import subprocess,sys,os,shutil,tempfile,json,hashlib
from pathlib import Path
from unittest.mock import patch
root=Path.cwd()
sys.path[:0]=[str(root/'tools'),str(root/'tests')]
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    base=Path(tmp)
    os.environ.update(LOCALAPPDATA=tmp,TMP=tmp,TEMP=tmp)
    import pascal as p, gpucheck
    p.ROOT=base/'payload'
    shutil.copytree(root/'build/payload',p.ROOT)
    lib=p.ROOT/'amd.dll'
    shutil.copyfile(root/'build/test-only.dll',lib)
    lib.with_suffix('.sha256').write_text(p.digest(lib))
    # The local probe additionally accepts the laptop's 15e7. Never ship this DLL.
    game=base/'Lab Fixture'
    (game/'base').mkdir(parents=True)
    for name in ['common.resources','core.resources']:
        (game/'base'/name).write_bytes(b'fixture')
    # Exercise actual FP16 math and the normal FP32 converter on both stages.
    src=(root/'tests/graphics_trace.py').read_text().split('def test(folder):')[0]
    src=src.replace('OpCapability Shader','OpCapability Shader\nOpCapability Float16')
    src=src.replace('%one = OpConstant %f 1','%h = OpTypeFloat 16\n%x = OpConstant %h 0.5')
    src=src.replace('%color = OpConstantComposite %vec %one %one %one %one','')
    src=src.replace('%entry = OpLabel','%entry = OpLabel\n%sum = OpFAdd %h %x %x\n%one = OpFConvert %f %sum\n%color = OpCompositeConstruct %vec %one %one %one %one')
    exec(src)
    shaders(base)
    import amd_batch,promote
    promote.tools=p.ROOT/'spvtools'
    promote.env='vulkan1.3'
    (base/'verify').mkdir()
    for name in ['vert','frag']:
        row=amd_batch.analyze(base/(name+'.spv'),target=base/'verify')
        print(row,flush=True)
        assert row['validation']=='PASS'
    code=(root/'tests/graphics_probe.cpp').read_text().replace('L"amd.dll"','L"vulkan-1.dll"')
    code=code.replace('VkDevice d{};', '''VkPhysicalDeviceVulkan12Features v12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    v12.shaderFloat16=VK_TRUE; dc.pNext=&v12;
    VkPhysicalDeviceVulkan13Features dr{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    dr.dynamicRendering=VK_TRUE; v12.pNext=&dr;
    VkDevice d{};''').replace('puts("PASS:', 'Sleep(2100); puts("PASS:')
    code=code.replace('std::atomic<unsigned> ready{};', '''VkPipelineRenderingCreateInfo ri{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
    ri.colorAttachmentCount=1;ri.pColorAttachmentFormats=&color.format;
    ci.pNext=&ri;ci.renderPass=VK_NULL_HANDLE;
    rs.frontFace=VK_FRONT_FACE_CLOCKWISE;
    std::atomic<unsigned> ready{};''')
    code=code.replace('assert(create(d,VK_NULL_HANDLE,2,batch,nullptr,pipelines)==VK_SUCCESS);','''
            for(unsigned k=0;k<2;k++){
                assert(create(d,VK_NULL_HANDLE,1,&batch[k],nullptr,pipelines+k)==VK_SUCCESS);
                assert(!batch[k].flags && batch[k].pStages==stages);
            }
            VkPipeline more[2]{};
            assert(create(d,VK_NULL_HANDLE,2,batch,nullptr,more)==VK_SUCCESS);
            for(auto m:more)vkDestroyPipeline(d,m,nullptr);
            ''').replace('16 graphics pipelines, 8 calls','32 graphics pipelines, 24 calls')
    code=code.replace('auto back=rs;back.cullMode','auto back=rs;back.frontFace=VK_FRONT_FACE_COUNTER_CLOCKWISE;back.cullMode')
    code=code.replace("    assert(create);", """
    assert(create && !dr.synchronization2);
    LOAD(vkGetDeviceQueue); LOAD(vkQueueWaitIdle);
    auto rate=(PFN_vkCmdSetFragmentShadingRateKHR)vkGetDeviceProcAddr(d,"vkCmdSetFragmentShadingRateKHR");
    auto submit=(PFN_vkQueueSubmit2KHR)vkGetDeviceProcAddr(d,"vkQueueSubmit2KHR");
    if(submit){
        VkQueue q{};
        vkGetDeviceQueue(d,family,0,&q);
        assert(q && submit(q,0,nullptr,VK_NULL_HANDLE)==VK_SUCCESS);
        assert(vkQueueWaitIdle(q)==VK_SUCCESS);
    }
    LOAD(vkCreateCommandPool); LOAD(vkAllocateCommandBuffers);
    LOAD(vkBeginCommandBuffer); LOAD(vkEndCommandBuffer); LOAD(vkDestroyCommandPool);
    VkCommandPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    poolInfo.queueFamilyIndex=family;
    VkCommandPool pool{};
    assert(vkCreateCommandPool(d,&poolInfo,nullptr,&pool)==VK_SUCCESS);
    VkCommandBufferAllocateInfo alloc{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    alloc.commandPool=pool;alloc.commandBufferCount=1;
    VkCommandBuffer cmdBuffer{};
    assert(vkAllocateCommandBuffers(d,&alloc,&cmdBuffer)==VK_SUCCESS);
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    assert(vkBeginCommandBuffer(cmdBuffer,&begin)==VK_SUCCESS);
    if(rate){
        VkExtent2D size{1,1};
        VkFragmentShadingRateCombinerOpKHR ops[2]{};
        rate(cmdBuffer,&size,ops);
    }
    auto barrier=(PFN_vkCmdPipelineBarrier2KHR)vkGetDeviceProcAddr(d,"vkCmdPipelineBarrier2KHR");
    if(barrier){
        VkDependencyInfo dep{VK_STRUCTURE_TYPE_DEPENDENCY_INFO};
        barrier(cmdBuffer,&dep);
    }
    assert(vkEndCommandBuffer(cmdBuffer)==VK_SUCCESS);
    vkDestroyCommandPool(d,pool,nullptr);
    """)
    f=base/'probe.cpp'
    f.write_text(code)
    subprocess.run(['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include',f,'-o',game/p.installations.EXE],check=True)
    def files():return {q.relative_to(game):p.digest(q) for q in game.rglob('*') if q.is_file()}
    initial=files()
    opts=dict(selection=(None,game),no_intro=True,off=True)
    try:
        try:p.run('check',**opts)
        except RuntimeError as e:assert 'RX 470/480/570/580' in str(e)
        else:raise AssertionError('Expected the actual laptop to be ineligible')
        assert initial==files()
        # Exercise the exact same launcher, shader queue, DAL and reporting code with the private probe only.
        def check(root,home,off,lab):
            verified,profile,nvidia=gpucheck.check_real(root,home,off=True,lab=False)
            assert profile=='rt_off' and not nvidia
            return verified,'rt_off',False
        gpucheck.check_real=gpucheck.check
        with patch.object(gpucheck,'check',check):
            assert p.run('check',**opts)=='unverified'
            try:p.run('play',confirm=lambda *_:False,**opts)
            except RuntimeError as exc:assert 'cancelled' in str(exc)
            else:raise AssertionError('missing cancellation')
            assert initial==files() and not p.STATE.exists()
            for mode in (1,2,3,4):
                assert p.run('play',confirm=lambda *_:True,lab_mode=mode,**opts)=='restored'
                assert initial==files() and not p.STATE.exists()
                report=json.loads(p.REPORT_PATH.read_bytes())
                print('REPORT',report['experiment'],report['processed'],report['direct_exit'],flush=True)
                x=report['experiment']
                dispatch=x['dispatch']
                assert dispatch['fixed_rate_calls']==int(mode in (1,2)) and not dispatch['non_default_rate_calls']
                assert dispatch['sync2_calls']==(2 if mode in (1,3) else 0)
                assert dispatch['sync2_enabled']==dispatch['sync2_added']==(mode in (1,3))
                assert dispatch['called']==dispatch['bridged'] and len(dispatch['missing'])==3
                g=report['graphics_pipelines']
                assert report['direct_exit']=='0x00000000' and report['profile']['attached']==1
                assert x['device_id']=='15e7' and x['game_proxy_seen'] and all(x['flags'].values())
                assert x['mode']==mode and x['fp16_modules']==2
                assert g['successful']==24 and not g['incomplete_count'] and g['startup_serial']==(mode==4)
                assert report['shader_pass']=='rt_off' and x['precision']=='FP32' and report['processed']==2 and not report['errors'] and not g['malformed_lines']
                assert report['memory_hits']==(0 if mode==1 else 2)
                assert report['requests']==(2 if mode==1 else 0)
                target=x['target']
                assert target['pair_seen']==16 and target['eligible']==target['entered']==target['returned']==16
                assert target['applied']==0
                assert not target['nonzero'] and not target['fragment_failures']
                from collections import Counter
                assert Counter(c['target_action'] for c in g['target_calls'])=={target['requested']:16}
                assert report['direct_process_ms']>=2000 and x['startup_watch']['enabled']
                assert all(c['driver_start_us']>=0 for c in g['target_calls'])
                assert not x['launcher_format91']['queries']
                print('PROCESS ms',report['direct_process_ms'],'POLL s',report['session_seconds'],flush=True)
                assert all(c['result']==0 for c in g['target_calls'])
                assert g['recent'] and all(stage['converted'] for entry in g['recent'] for item in entry['items'] for stage in item['stages'])
                print('PASS MODE',mode,x['precision'],'serial',x['serial'],'converted',report['processed'],'cache',report['memory_hits'],'restored',flush=True)
            assert len(list((p.HOME/'evidence').glob('Polaris-*.json')))==4
    finally:os.chdir(root)
