#pragma once
#include <type_traits>

// Only configured after the checked RX 5000 path creates the game device.
// Never replace a driver function or invent a device extension.
namespace rx_dispatch {
inline std::atomic<VkDevice> fixedDevice{},syncDevice{};
inline void flag(rtstats::LabWord field,LONG64 bits){
    if(auto p=rtstats::counters())InterlockedOr64(p+rtstats::labOffset+field,bits);
}
inline void increment(rtstats::LabWord field){
    if(auto p=rtstats::counters())InterlockedIncrement64(p+rtstats::labOffset+field);
}
inline bool wantsSync(){auto m=rtstats::labMode();return m==1 || m==3;}
inline bool wantsFixed(){auto m=rtstats::labMode();return m==1 || m==2;}

// Work on lab::Device's private copy. Do not add nodes or turn on
// synchronization2 unless the card supports it and the game uses Vulkan 1.3.
inline bool prepare(VkPhysicalDevice gpu,const VkDeviceCreateInfo& ci){
    if(!wantsSync())return false;
    for(auto n=(const VkBaseInStructure*)ci.pNext;n;n=n->pNext){
        if(n->sType!=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES)continue;
        auto v=(VkPhysicalDeviceVulkan13Features*)n;
        if(v->synchronization2)return false;
        VkPhysicalDeviceVulkan13Features support{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
        VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&support};
        vkGetPhysicalDeviceFeatures2(gpu,&query);
        if(!support.synchronization2)return false;
        v->synchronization2=VK_TRUE;
        return true;
    }
    return false;
}
inline void configure(VkDevice d,const VkDeviceCreateInfo& ci,bool added){
    bool sync=false,vrs=false;
    for(auto n=(const VkBaseInStructure*)ci.pNext;n;n=n->pNext){
        if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES)
            sync=reinterpret_cast<const VkPhysicalDeviceVulkan13Features*>(n)->synchronization2;
        if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SYNCHRONIZATION_2_FEATURES)
            sync=reinterpret_cast<const VkPhysicalDeviceSynchronization2Features*>(n)->synchronization2;
    }
    for(unsigned j=0;j<ci.enabledExtensionCount;j++)
        if(!strcmp(ci.ppEnabledExtensionNames[j],"VK_KHR_fragment_shading_rate"))vrs=true;
    if(sync)flag(rtstats::syncEnabled,1);
    if(added)flag(rtstats::syncAdded,1);
    fixedDevice.store(!vrs && wantsFixed()?d:VK_NULL_HANDLE);
    syncDevice.store(sync && wantsSync()?d:VK_NULL_HANDLE);
}
inline void release(VkDevice d){
    auto key=d;
    fixedDevice.compare_exchange_strong(key,VK_NULL_HANDLE);
    syncDevice.compare_exchange_strong(d,VK_NULL_HANDLE);
}
// Without VRS the hardware keeps its normal rate. Record requests for any
// other rate separately since they cannot be reproduced by this path.
inline void VKAPI_CALL fixed(VkCommandBuffer,const VkExtent2D* size,
                             const VkFragmentShadingRateCombinerOpKHR ops[2]){
    flag(rtstats::calledMask,1);
    increment(rtstats::fixedCalls);
    if(!size || size->width!=1 || size->height!=1 || !ops ||
        ops[0]!=VK_FRAGMENT_SHADING_RATE_COMBINER_OP_KEEP_KHR ||
        ops[1]!=VK_FRAGMENT_SHADING_RATE_COMBINER_OP_KEEP_KHR)increment(rtstats::nonDefaultCalls);
}
static_assert(std::is_same_v<decltype(&fixed),PFN_vkCmdSetFragmentShadingRateKHR>);

// Use the verified loader's core exports, which dispatch by the supplied
// command buffer or queue. Do not cache device-specific function pointers.
template<unsigned Bit,auto Fn>struct Alias;
template<unsigned Bit,class R,class... Args,R(VKAPI_CALL *Fn)(Args...)>
struct Alias<Bit,Fn>{
    static R VKAPI_CALL call(Args... args){
        flag(rtstats::calledMask,1LL<<Bit);
        increment(rtstats::syncCalls);
        return Fn(args...);
    }
};
inline PFN_vkVoidFunction resolve(VkDevice d,const char* name,PFN_vkVoidFunction real){
    if(real || !d || d!=display::logical.load())return real;
    if(!strcmp(name,"vkCmdSetFragmentShadingRateKHR")){
        flag(rtstats::missingMask,1);
        if(fixedDevice.load()!=d)return nullptr;
        flag(rtstats::bridgedMask,1);
        return reinterpret_cast<PFN_vkVoidFunction>(&fixed);
    }
#define RX_ALIAS(bit,core,target) \
    if(!strcmp(name,#core "KHR")){ \
        flag(rtstats::missingMask,1LL<<bit); \
        if(syncDevice.load()!=d || !vkGetDeviceProcAddr(d,#core))return nullptr; \
        using Bridge=Alias<bit,&target>; \
        static_assert(std::is_same_v<decltype(&Bridge::call),PFN_##core##KHR>); \
        flag(rtstats::bridgedMask,1LL<<bit); \
        return reinterpret_cast<PFN_vkVoidFunction>(&Bridge::call); \
    }
    RX_ALIAS(1,vkCmdPipelineBarrier2,lab::vkCmdPipelineBarrier2)
    RX_ALIAS(2,vkCmdSetEvent2,::vkCmdSetEvent2)
    RX_ALIAS(3,vkCmdResetEvent2,::vkCmdResetEvent2)
    RX_ALIAS(4,vkCmdWaitEvents2,::vkCmdWaitEvents2)
    RX_ALIAS(5,vkCmdWriteTimestamp2,lab::vkCmdWriteTimestamp2)
    RX_ALIAS(6,vkQueueSubmit2,::vkQueueSubmit2)
#undef RX_ALIAS
    return nullptr;
}
}
