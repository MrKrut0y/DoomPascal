#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#include "../src/proxy.cpp"
#include <cassert>
// No invalid Vulkan arguments are submitted to the driver.
int main(int argc,char** argv){
    assert(capture());
    if(argc==6 && !strcmp(argv[1],"--test-session")){
        const auto data=rtstats::counters();
        assert(data && data[rtstats::count]==atoi(argv[2]));
        assert(data[rtstats::count+2]==atoi(argv[4]));
        assert(rtstats::experiment()==bool(atoi(argv[5])&1));
        assert(rtstats::preferBuild()==bool(atoi(argv[5])&2));
        assert(rtstats::detailed()==bool(atoi(argv[3])));
        auto stub=reinterpret_cast<PFN_vkVoidFunction>(&vkGetDeviceProcAddr);
        auto target=rtstats::Dispatch<true>::route("vkCmdTraceRaysKHR",stub);
        assert((target!=stub)==rtstats::detailed());
        if(rtstats::detailed()){
            using D=rtstats::Dispatch<true>;
            VkAccelerationStructureBuildGeometryInfoKHR infos[2]{};
            infos[0].type=VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR;
            infos[0].mode=VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR;
            infos[0].geometryCount=2;
            infos[1].type=VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR;
            infos[1].mode=VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR;
            infos[1].geometryCount=1;
            infos[1].flags=VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
            VkAccelerationStructureBuildRangeInfoKHR bottom[2]{{17},{40}},top[1]{{1203}};
            const VkAccelerationStructureBuildRangeInfoKHR* ranges[]{bottom,top};
            infos[0].flags=VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
            infos[1].flags|=VK_BUILD_ACCELERATION_STRUCTURE_ALLOW_UPDATE_BIT_KHR;
            D::sizes.store([](VkDevice,VkAccelerationStructureBuildTypeKHR,
                              const rtstats::Geometry* src,const uint32_t*,D::Sizes* out){
                bool fast=src->flags&VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_BUILD_BIT_KHR;
                out->accelerationStructureSize=fast?256:512;
                out->buildScratchSize=fast?1024:512;
                out->updateScratchSize=256;
            });
            D::Sizes sizes{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
            uint32_t counts[]={1203};
            D::measure(nullptr,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,&infos[1],counts,&sizes);
            assert(sizes.accelerationStructureSize==512 && sizes.buildScratchSize==(rtstats::preferBuild()?1024u:512u));
            static int calls=0;
            D::build.store([](VkCommandBuffer, uint32_t n, D::Info info,
                              const VkAccelerationStructureBuildRangeInfoKHR*const* ranges){
                assert(n==2 && info[0].geometryCount==2 && ranges[1][0].primitiveCount==1203);
                assert(info[0].flags==VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR);
                auto hint=rtstats::preferBuild()?VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_BUILD_BIT_KHR:
                          VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
                assert(info[1].flags==(hint|VK_BUILD_ACCELERATION_STRUCTURE_ALLOW_UPDATE_BIT_KHR));
                ++calls;
            });
            D::make(nullptr,2,infos,ranges);
            assert(infos[1].flags&VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR);
            assert(calls==1 && data[rtstats::tlasUpdate]==1 && data[rtstats::blas]==1);
        }
        rtstats::add(rtstats::present,123);
        if(data[rtstats::count]==rtstats::paced)rtstats::add(rtstats::pacedWaits,12);
        puts("PASS shared display mode and optional RT dispatch");
        return 0;
    }
    // Simulated queue calls never reach Vulkan. Preserve the application's
    // arrays, the other waits and the original result for both submit APIs.
    auto dev=reinterpret_cast<VkDevice>(1);
    auto sem=reinterpret_cast<VkSemaphore>(2);
    auto other=reinterpret_cast<VkSemaphore>(3);
    display::logical=dev;
    queues::remember(dev,sem,VK_TIMEOUT);
    assert(!queues::take(sem));
    queues::remember(dev,sem,VK_SUCCESS);
    VkSemaphore pair[]={other,sem};
    VkPipelineStageFlags stages[]={VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT};
    VkSubmitInfo legacy[2]{};
    legacy[1].waitSemaphoreCount=2;
    legacy[1].pWaitSemaphores=pair;
    legacy[1].pWaitDstStageMask=stages;
    auto check=[&](VkQueue,uint32_t n,const VkSubmitInfo* b,VkFence){
        assert(n==2 && b[1].pWaitSemaphores==pair);
        assert(b[1].pWaitDstStageMask[0]==stages[0]);
        assert(b[1].pWaitDstStageMask[1]==VK_PIPELINE_STAGE_ALL_COMMANDS_BIT);
        return VK_ERROR_DEVICE_LOST;
    };
    auto result=queues::widen<VkSubmitInfo,VkPipelineStageFlags>(check,nullptr,2,legacy,nullptr);
    assert(result==VK_ERROR_DEVICE_LOST && stages[1]==VK_PIPELINE_STAGE_TRANSFER_BIT && !queues::take(sem));
    queues::remember(dev,sem,VK_SUBOPTIMAL_KHR);
    VkSemaphoreSubmitInfo wait{};
    wait.semaphore=sem;
    wait.stageMask=VK_PIPELINE_STAGE_2_COPY_BIT;
    VkSubmitInfo2 batch{};
    batch.waitSemaphoreInfoCount=1;
    batch.pWaitSemaphoreInfos=&wait;
    auto check2=[](VkQueue,uint32_t,const VkSubmitInfo2* b,VkFence){
        assert(b->pWaitSemaphoreInfos->stageMask==VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT);
        return VK_SUCCESS;
    };
    queues::widen<VkSubmitInfo2,VkSemaphoreSubmitInfo>(check2,nullptr,1,&batch,nullptr);
    assert(wait.stageMask==VK_PIPELINE_STAGE_2_COPY_BIT && !queues::take(sem));
    display::logical=VK_NULL_HANDLE;
    assert(pacing::delay100ns(0,100,90000)==0);
    assert(pacing::delay100ns(1000,900,90000)==0);
    assert(pacing::delay100ns(1000,1500,90000)==55555);
    assert(pacing::delay100ns(1000,2000,90000)==0);
    assert(pacing::delay100ns(1000,2364,90000)==0);
    assert(pacing::delay100ns(1000,1001,0)==0);
    assert(pacing::anchor(2000,2090,90000)==2000);
    assert(pacing::anchor(2000,2270,90000)==2270);
    assert(pacing::interval(90000,0)==1000);
    assert(pacing::interval(90000,75)==1200);
    assert(pacing::delay100ns(1000,2000,90000,60)==55555);
    for(int rate:{60,75,90}){
        pacing::Limiter limiter(rate);
        assert(limiter.waitUs()==0);
        LARGE_INTEGER start{},end{},freq{};
        QueryPerformanceFrequency(&freq);
        QueryPerformanceCounter(&start);
        int waits=0;
        for(int i=0;i<rate;++i)if(limiter.waitUs()>0)++waits;
        QueryPerformanceCounter(&end);
        double seconds=double(end.QuadPart-start.QuadPart)/freq.QuadPart;
        printf("Pacing: %d waits, %d calls in %.4f s (%.2f/s)\n",waits,rate,seconds,rate/seconds);
        assert(waits>0 && seconds>=0.98);
        Sleep(20);
        assert(limiter.waitUs()==0);
    }
    VkSwapchainCreateInfoKHR swap{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    swap.presentMode=VK_PRESENT_MODE_IMMEDIATE_KHR;
    assert(display::eligible(swap));
    swap.presentMode=VK_PRESENT_MODE_MAILBOX_KHR;
    assert(!display::eligible(swap));
    swap.presentMode=VK_PRESENT_MODE_IMMEDIATE_KHR;
    swap.flags=VK_SWAPCHAIN_CREATE_PROTECTED_BIT_KHR;
    assert(!display::eligible(swap));
    swap.flags=0;
    VkBaseInStructure ext{VK_STRUCTURE_TYPE_SURFACE_FULL_SCREEN_EXCLUSIVE_INFO_EXT,nullptr};
    swap.pNext=&ext;
    assert(display::eligible(swap));
    ext.sType=VK_STRUCTURE_TYPE_SWAPCHAIN_PRESENT_MODES_CREATE_INFO_EXT;
    assert(!display::eligible(swap));
    VkPipelineShaderStageCreateInfo s{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};
    s.pName="main";s.stage=VK_SHADER_STAGE_RAYGEN_BIT_KHR;
    assert(!stageInfo(s));
    uint32_t unsupported[]={0x07230203,0x10600,0,10,0,0x20011,4472};
    VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    info.pCode=unsupported;info.codeSize=sizeof(unsupported);
    s.pNext=&info;
    assert(!stageInfo(s));
    rejectedModule=true;
    VkPipeline output[2]={(VkPipeline)1,(VkPipeline)2};
    assert(stopPipelines(2,output));
    assert(!output[0]&&!output[1]);
    puts("PASS null stage, inline query, rejected batch");
}
