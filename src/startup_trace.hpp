#pragma once
#include <type_traits>

// Windows RT Off. Never modify a result or hold
// the log lock during a driver call. Stop at the first successful present.
namespace startup_trace {
inline std::atomic<bool> done{false};
// Count failures even after the bounded text trace has filled up.
template<class... T> inline void allocation(VkResult,T...){}
inline void allocation(VkResult result,VkDevice,const VkMemoryAllocateInfo* info,const VkAllocationCallbacks*,VkDeviceMemory*){
    if(!info || !capture())return;
    if(auto p=rtstats::counters()){
        p+=rtstats::labOffset;
        InterlockedIncrement64(p+rtstats::allocCalls);
        if(result!=VK_ERROR_OUT_OF_DEVICE_MEMORY)return;
        LONG64 bytes=static_cast<LONG64>(info->allocationSize);
        if(InterlockedIncrement64(p+rtstats::oomCalls)==1){
            InterlockedExchange64(p+rtstats::firstOomType,LONG64(info->memoryTypeIndex)+1);
            InterlockedExchange64(p+rtstats::firstOomBytes,bytes);
        }
        auto largest=p+rtstats::largestOomBytes;
        for(auto old=InterlockedCompareExchange64(largest,0,0);old<bytes;){
            auto seen=InterlockedCompareExchange64(largest,bytes,old);
            if(seen==old)break;
            old=seen;
        }
    }
}
using startup_watch::next;
constexpr unsigned limit=131072;
inline std::atomic<unsigned> important{};
constexpr unsigned reserve=16384;
inline bool essential(const char* name){
    // Large image pools can exhaust the normal budget before the first shader.
    for(auto api:{"vkCreateShaderModule","vkCreateGraphicsPipelines","vkCreateComputePipelines",
                  "vkCreateSwapchainKHR","vkGetSwapchainImagesKHR","vkAcquireNextImageKHR",
                  "vkAcquireNextImage2KHR","vkQueueSubmit","vkQueueSubmit2","vkQueuePresentKHR",
                  "vkWaitForFences","vkQueueWaitIdle","vkDeviceWaitIdle"})
        if(!strcmp(name,api))return true;
    return false;
}
struct Call {
    unsigned id=0;
    lab6::Entry entry;
    Call(const char* name,lab6::Api api){
        rtstats::observeProxy();
        if(done.load(std::memory_order_relaxed) || !capture())return;
        auto seq=next.fetch_add(1,std::memory_order_relaxed)+1;
        entry.begin(seq,api);
        if(seq>limit){
            if(seq==limit+1)record("startup limit");
            if(!essential(name))return;
            // The text file may fill up. Keep real IDs and continue the ring.
            if(important.fetch_add(1,std::memory_order_relaxed)>=reserve)return;
        }
        id=seq;
        record("startup begin id=%u tid=%lu api=%s",id,GetCurrentThreadId(),name);
        // The first shader or graphics pipeline might never be created.
        if(id==1 && logTick){
            if(auto data=rtstats::counters()){
                auto pos=data+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords;
                InterlockedExchange64(pos+1,logTick);
                InterlockedExchange64(pos,GetCurrentProcessId());
            }
        }
    }
    void finish(const char* name,VkResult result){
        entry.finish(result);
        if(id)record("startup end id=%u result=%d",id,int(result));
        if((id || entry.id) && (result==VK_SUCCESS || result==VK_SUBOPTIMAL_KHR) && !strcmp(name,"vkQueuePresentKHR"))
            done=true;
    }
};
}

// Wrappers are used for both the .def exports and GIPA/GDPA. The target
// is the regular trace hook when present, otherwise the verified loader.
#define DP_EXPAND(...) __VA_ARGS__
#define DP_START_VkResult(name,target,signature,args) \
extern "C" VKAPI_ATTR VkResult VKAPI_CALL startup_##name signature { \
    startup_trace::Call dpCall(#name,lab6::api_##name); \
    const VkResult dpResult=target args; \
    if constexpr(lab6::api_##name==lab6::api_vkAllocateMemory)startup_trace::allocation(dpResult,DP_EXPAND args); \
    dpCall.finish(#name,dpResult);return dpResult; \
} static_assert(std::is_same_v<decltype(&startup_##name),PFN_##name>);
#define DP_START_void(name,target,signature,args) \
extern "C" VKAPI_ATTR void VKAPI_CALL startup_##name signature { \
    startup_trace::Call dpCall(#name,lab6::api_##name);target args;dpCall.finish(#name,VK_SUCCESS); \
} static_assert(std::is_same_v<decltype(&startup_##name),PFN_##name>);
#include "../build/startup.inc"
#include "startup_frame.inc"
#define DP_START_value(type,name,target,signature,args) \
extern "C" VKAPI_ATTR type VKAPI_CALL startup_##name signature { \
    startup_trace::Call dpCall(#name,lab6::api_##name); \
    const type value=target args;dpCall.finish(#name,VK_SUCCESS);return value; \
} static_assert(std::is_same_v<decltype(&startup_##name),PFN_##name>);
#include "startup_device.inc"
#undef DP_START_value
#undef DP_START_VkResult
#undef DP_EXPAND
#undef DP_START_void
static PFN_vkVoidFunction startupRoute(const char* key){
#define DP_START_VkResult(name,target,signature,args) if(!strcmp(key,#name))return (PFN_vkVoidFunction)startup_##name;
#define DP_START_void DP_START_VkResult
#include "../build/startup.inc"
#include "startup_frame.inc"
#define DP_START_value(type,name,target,signature,args) DP_START_VkResult(name,target,signature,args)
#include "startup_device.inc"
#undef DP_START_value
#undef DP_START_VkResult
#undef DP_START_void
    return nullptr;
}
