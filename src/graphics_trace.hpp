#pragma once
#include <chrono>

// One ID per Vulkan call, not per pipeline. A batch shares a single VkResult.
// Write before entering the driver. Never hold the log lock across Vulkan.
#include <mutex>

namespace graphics_trace {
// Only gate DOOM's startup graphics work on RX 5700 / 5700 XT. Never
// serialize submissions, shader conversion, compute, or frame presentation.
inline std::atomic<VkDevice> serialDevice{VK_NULL_HANDLE};
inline std::recursive_mutex pipelineLock;
inline bool affected(const VkPhysicalDeviceProperties& props){
    return props.vendorID==0x1002 && props.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU &&
           (props.deviceID==0x731f || props.deviceID==0x731e) &&
           std::strstr(props.deviceName,"5700")!=nullptr;
}
inline void configure(VkDevice d,const VkPhysicalDeviceProperties& props){
    if(auto p=rtstats::counters()){
        InterlockedExchange64(p+rtstats::labOffset+rtstats::selectedPCI,props.deviceID);
        InterlockedExchange64(p+rtstats::labOffset+rtstats::serialActive,rtstats::labMode()==4);
    }
    // The production proxy checks RX 5000 eligibility before configuring this device.
    if(rtstats::labMode()!=4)return;
    serialDevice.store(d);
    record("gfx-mode serial=1 pci=%04x",props.deviceID);
}
inline void presented(VkResult r){
    if((r==VK_SUCCESS || r==VK_SUBOPTIMAL_KHR) && serialDevice.exchange(VK_NULL_HANDLE))
        record("gfx-mode serial=0 first_present=1");
}

using Clock=std::chrono::steady_clock;
struct Call {
    static inline std::atomic<unsigned long long> sequence{};
    unsigned long long id=0;
    DWORD tid=0;
    Clock::time_point started{};
    Call(VkDevice device,VkPipelineCache cache,uint32_t count){
        if(!capture())return;
        id=sequence.fetch_add(1,std::memory_order_relaxed)+1;
        tid=GetCurrentThreadId();
        record("gfx begin id=%llu tid=%lu n=%u device=%p cache=%u",id,tid,count,(void*)device,unsigned(cache!=VK_NULL_HANDLE));
        // Publish only the identity of this process's log, never a caller-supplied path.
        if(auto data=rtstats::counters();data && logTick){
            auto pos=data+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords;
            InterlockedExchange64(pos+1,logTick);
            InterlockedExchange64(pos,GetCurrentProcessId());
        }
        started=Clock::now();
    }
    void item(uint32_t j,const VkGraphicsPipelineCreateInfo& p)const{
        if(!id)return;
        // A graphics library can leave entire state blocks undefined. Don't
        // walk ignored pointers or dump application memory / shader code.
        record("gfx item id=%llu index=%u flags=%u stages=%u layout=%p pass=%p subpass=%u next=%d",
               id,j,p.flags,p.stageCount,(void*)p.layout,(void*)p.renderPass,p.subpass,
               p.pNext?int(((const VkBaseInStructure*)p.pNext)->sType):-1);
        if(p.flags&VK_PIPELINE_CREATE_LIBRARY_BIT_KHR)return;
        if(auto rs=p.pRasterizationState)
            record("gfx raster id=%llu index=%u polygon=%d cull=%u front=%d discard=%u",
                   id,j,int(rs->polygonMode),rs->cullMode,int(rs->frontFace),rs->rasterizerDiscardEnable);
    }
    void stage(uint32_t j,uint32_t k,const VkPipelineShaderStageCreateInfo& s,uint32_t code)const{
        if(!id)return;
        auto spec=s.pSpecializationInfo;
        record("gfx stage id=%llu index=%u slot=%u stage=%u module=%p inline=%08x flags=%u constants=%u bytes=%zu",
               id,j,k,unsigned(s.stage),(void*)s.module,code,s.flags,
               spec?spec->mapEntryCount:0,spec?spec->dataSize:0);
    }
    void enter(){
        if(!id)return;
        record("gfx driver id=%llu tid=%lu at_us=%lld",id,tid,(long long)startup_watch::elapsedUs());
        started=Clock::now();
    }
    VkResult finish(VkResult result,const char* phase="driver")const{
        if(id){
            auto us=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-started).count();
            record("gfx end id=%llu tid=%lu phase=%s result=%d us=%lld",id,tid,phase,int(result),(long long)us);
        }
        return result;
    }
};
}
