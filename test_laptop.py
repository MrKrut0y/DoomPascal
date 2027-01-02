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
    VkPhysicalDeviceAccelerationStructureFeaturesKHR as{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR};
    VkPhysicalDeviceRayTracingPipelineFeaturesKHR rt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR};
    dr.pNext=&as; as.pNext=&rt; as.accelerationStructure=VK_TRUE; rt.rayTracingPipeline=VK_TRUE;
    dc.enabledExtensionCount=5; dc.ppEnabledExtensionNames=required;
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
    code=code.replace("p.vendorID!=0x1002 &&", "p.vendorID!=0 && p.vendorID!=0x1002 &&")
    code=code.replace("    assert(gpu);", """
    assert(gpu);
    LOAD(vkEnumerateDeviceExtensionProperties);
    uint32_t num=0;
    assert(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&num,nullptr)==VK_SUCCESS && num<1024);
    VkExtensionProperties entries[1024]{};
    assert(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&num,entries)==VK_SUCCESS);
    bool swap=false,overalloc=false;
    unsigned amd=0;
    for(uint32_t j=0;j<num;++j){
        auto name=entries[j].extensionName;
        if(!strcmp(name,"VK_AMD_memory_overallocation_behavior"))overalloc=true;
        if(!strcmp(name,"VK_KHR_swapchain"))swap=true;
        if(!strcmp(name,"VK_AMD_gcn_shader") ||
           !strcmp(name,"VK_AMD_shader_explicit_vertex_parameter") || !strcmp(name,"VK_AMD_shader_trinary_minmax"))++amd;
    }
    assert(swap && overalloc);
    unsigned matched=0;
    const char* required[]={"VK_KHR_deferred_host_operations","VK_KHR_pipeline_library","VK_KHR_ray_tracing_pipeline",
                            "VK_KHR_acceleration_structure","VK_KHR_ray_query"};
    for(auto wanted:required)
        for(unsigned j=0;j<num;++j)matched+=!strcmp(wanted,entries[j].extensionName);
    assert(matched==5);
    LOAD(vkGetPhysicalDeviceFormatProperties2);
    VkFormatProperties2 fmt{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2};
    vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    assert(fmt.formatProperties.bufferFeatures & VK_FORMAT_FEATURE_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR);
    printf("AMD optional extensions %u\\n",amd);
    """)
    code=code.replace('    LOAD(vkGetDeviceQueue);', """
    assert(dc.enabledExtensionCount==5 && dr.pNext==&as && as.pNext==&rt && rt.rayTracingPipeline);
    LOAD(vkDeviceWaitIdle);LOAD(vkCreateBuffer);LOAD(vkDestroyBuffer);
    auto sizes=(PFN_vkGetAccelerationStructureBuildSizesKHR)vkGetDeviceProcAddr(d,"vkGetAccelerationStructureBuildSizesKHR");
    assert(sizes && vkDeviceWaitIdle(d)==VK_SUCCESS);
    VkAccelerationStructureBuildGeometryInfoKHR geom{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    VkAccelerationStructureBuildSizesInfoKHR sizesOut{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    sizes(d,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,&geom,nullptr,&sizesOut);
    assert(sizesOut.accelerationStructureSize==256 && sizesOut.buildScratchSize==256);
    VkBufferCreateInfo bufferInfo{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bufferInfo.size=sizesOut.accelerationStructureSize;
    bufferInfo.usage=VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR;
    VkBuffer data{};
    assert(vkCreateBuffer(d,&bufferInfo,nullptr,&data)==VK_SUCCESS);
    assert(bufferInfo.usage==VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR);
    vkDestroyBuffer(d,data,nullptr);
    LOAD(vkCreateFence);LOAD(vkDestroyFence);LOAD(vkGetFenceStatus);
    VkFenceCreateInfo fc{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    fc.flags=VK_FENCE_CREATE_SIGNALED_BIT;
    VkFence fence{};
    assert(vkCreateFence(d,&fc,nullptr,&fence)==VK_SUCCESS);
    assert(vkGetFenceStatus(d,fence)==VK_SUCCESS);
    auto reset=reinterpret_cast<PFN_vkResetFences>(vkGetDeviceProcAddr(d,"vkResetFences"));
    assert(reset && reset(d,1,&fence)==VK_SUCCESS && vkGetFenceStatus(d,fence)==VK_NOT_READY);
    vkDestroyFence(d,fence,nullptr);
    LOAD(vkGetDeviceQueue);""")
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
                assert report['game_exe_sha256']==p.digest(game/p.installations.EXE)
                flight=report['first_frame']
                assert flight['tracked_apis']>220 and not flight['lookups']['overflow']
                assert flight['counts']['vkDestroyPipeline']==32,flight['counts']
                assert flight['counts']['vkGetFenceStatus']==2
                assert not flight['lost_thread_calls'] and not flight['frozen']
                assert any(e['api']=='vkDestroyPipeline' and e.get('result')==0 for e in flight['recent'])
                x=report['experiment']
                assert report['lab']=='AMD Polaris Lab 3'
                assert x['game_format91']['queries']==1 and x['game_format91']['adjusted']
                assert flight['as_build_sizes']==dict(device_lookups=1,device_resolved=1,calls=1)
                assert flight['device_idle_windows'][0]['following'][0]['api']=='vkGetAccelerationStructureBuildSizesKHR'
                assert bool(x['vendor_test']['neutral_queries'])==(mode in (1,2))
                assert x['vendor_test']['filter_requested']==(mode in (1,2,3))
                calls=report['vulkan_startup']['calls']
                assert calls['vkGetFenceStatus']==2 and calls['vkResetFences']==1
                assert len(x['vendor_test']['hidden'])==(3 if mode in (1,2,3) else 0)
                assert x['memory']['overallocation_advertised'] and not x['memory']['out_of_device_memory']
                print('Memory',x['memory'],'Cache',x['pipeline_cache'],flush=True)
                dispatch=x['dispatch']
                assert dispatch['fixed_rate_calls']==int(mode!=4) and not dispatch['non_default_rate_calls']
                assert dispatch['sync2_calls']==(2 if mode!=4 else 0)
                assert dispatch['sync2_enabled']==dispatch['sync2_added']==(mode!=4)
                assert dispatch['called']==dispatch['bridged'] and len(dispatch['missing'])==3
                g=report['graphics_pipelines']
                assert report['direct_exit']=='0x00000000' and report['profile']['attached']==1
                assert x['device_id']=='15e7' and x['game_proxy_seen'] and all(v==(key!='skip_intro' or mode!=2) for key,v in x['flags'].items())
                assert x['mode']==mode and x['fp16_modules']==2
                assert g['successful']==24 and not g['incomplete_count'] and g['startup_serial']==(mode==4)
                assert x['precision']=='FP32' and report['shader_pass']=='rt_off' and report['processed']==2 and not report['errors'] and not g['malformed_lines']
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
            assert len(list((p.HOME/'evidence').glob('Polaris-Lab3-*.json')))==4
    finally:os.chdir(root)
