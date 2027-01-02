// Stress more simultaneous callers than the old eight-entry report could hold. No DOOM files or shader code.
#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1
#define NATIVE_OFF 1
#include "../src/proxy.cpp"
#include "fake_pipeline_cache.hpp"
#include <cassert>
#include <thread>
#include <array>

static std::atomic<unsigned> active{},peak{},entered{};
static bool parallel=false;
extern "C" VKAPI_ATTR VkResult VKAPI_CALL vkCreateGraphicsPipelines(
        VkDevice,VkPipelineCache cache,uint32_t,const VkGraphicsPipelineCreateInfo* info,
        const VkAllocationCallbacks*,VkPipeline*){
    assert(cache==fakeCache);
    unsigned n=++active;
    ++entered;
    auto old=peak.load();
    while(old<n && !peak.compare_exchange_weak(old,n)){}
    if(parallel){
        while(entered<16)Sleep(1);
    }else{
        while(GetFileAttributesW(L"resume")==INVALID_FILE_ATTRIBUTES)Sleep(5);
        Sleep(3);
    }
    --active;
    return info->subpass==2 ? VK_ERROR_OUT_OF_DEVICE_MEMORY : VK_SUCCESS;
}
int main(){
    assert(capture());
    VkDevice d=(VkDevice)1;
    VkPhysicalDeviceProperties p{};
    p.vendorID=0x1002;p.deviceID=0x731f;p.deviceType=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
    strcpy(p.deviceName,"AMD Radeon RX 5600 XT");
    assert(!graphics_trace::affected(p));
    strcpy(p.deviceName,"AMD Radeon RX 5700");
    assert(graphics_trace::affected(p));
    strcpy(p.deviceName,"AMD Radeon RX 5700 XT");
    p.vendorID=0x10de;assert(!graphics_trace::affected(p));p.vendorID=0x1002;
    graphics_trace::configure(d,p);
    assert(graphics_trace::serialDevice.load()==d);
    graphics_trace::presented(VK_ERROR_OUT_OF_DATE_KHR);
    assert(graphics_trace::serialDevice.load()==d);
    startup_trace::next=startup_trace::limit;
    startup_trace::Call skipped("vkCreateImage",lab6::api_vkCreateImage);
    assert(skipped.id==0);
    skipped.finish("vkCreateImage",VK_SUCCESS);
    for(unsigned round=0;round<2;round++){
        parallel=round==1;
        entered=peak=0;
        std::array<std::thread,16> workers;
        for(unsigned i=0;i<workers.size();i++)workers[i]=std::thread([=]{
            VkGraphicsPipelineCreateInfo ci{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
            ci.subpass=i;
            VkPipeline result{};
            auto r=startup_vkCreateGraphicsPipelines(d,VK_NULL_HANDLE,1,&ci,nullptr,&result);
            assert(r==(i==2?VK_ERROR_OUT_OF_DEVICE_MEMORY:VK_SUCCESS));
        });
        for(auto& t:workers)t.join();
        assert(peak==(parallel?16u:1u));
        graphics_trace::presented(VK_SUCCESS);
        assert(!graphics_trace::serialDevice.load());
    }
    puts("PASS RX 5700 serial startup, error propagation and parallel resume after first frame");
}
