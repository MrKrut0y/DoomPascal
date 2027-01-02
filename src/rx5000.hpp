#pragma once
namespace rx5000 {
inline std::atomic<VkDevice> syncDevice{},polarisDevice{};
// Work on lab::Device's private copy. Do not add nodes or turn on
// synchronization2 unless the card supports it and the game uses Vulkan 1.3.
inline bool prepare(VkPhysicalDevice gpu,const VkDeviceCreateInfo& ci){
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

inline bool active(VkPhysicalDevice gpu){
    if(!capture() && !launcher())return false;
    return compat::inspect(gpu,vkGetPhysicalDeviceProperties,
        vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2).rx5000Off();
}
inline bool hidden(const char* name){
    for(auto ext:{"VK_AMD_gcn_shader","VK_AMD_shader_explicit_vertex_parameter",
                  "VK_AMD_shader_trinary_minmax","VK_AMD_memory_overallocation_behavior"})
        if(!strcmp(name,ext))return true;
    return false;
}
inline void properties(VkPhysicalDevice gpu,VkPhysicalDeviceProperties& p){
    if(capture() && p.vendorID==0x1002 && active(gpu))p.vendorID=0;
}
inline void format(VkFormatProperties2& p,bool game){
    p.formatProperties.bufferFeatures|=VK_FORMAT_FEATURE_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR;
    if(game)for(auto node=(VkBaseOutStructure*)p.pNext;node;node=node->pNext)
        if(node->sType==VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3)
            reinterpret_cast<VkFormatProperties3*>(node)->bufferFeatures|=
                VK_FORMAT_FEATURE_2_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR;
}
inline void configure(VkDevice d,const VkDeviceCreateInfo& ci){
    for(auto n=(const VkBaseInStructure*)ci.pNext;n;n=n->pNext){
        if((n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES &&
            reinterpret_cast<const VkPhysicalDeviceVulkan13Features*>(n)->synchronization2) ||
           (n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SYNCHRONIZATION_2_FEATURES &&
            reinterpret_cast<const VkPhysicalDeviceSynchronization2Features*>(n)->synchronization2))
            syncDevice.store(d);
    }
}
inline void release(VkDevice d){auto key=d;polarisDevice.compare_exchange_strong(key,VK_NULL_HANDLE);syncDevice.compare_exchange_strong(d,VK_NULL_HANDLE);}
inline PFN_vkVoidFunction resolve(VkDevice d,const char* n,PFN_vkVoidFunction real){
    if(real || !d || syncDevice.load()!=d)return real;
    for(auto core:{"vkCmdSetEvent2","vkCmdResetEvent2","vkCmdWaitEvents2","vkQueueSubmit2"}){
        auto len=strlen(core);
        if(!strncmp(n,core,len) && !strcmp(n+len,"KHR"))return vkGetDeviceProcAddr(d,core);
    }
    // Barrier2 and WriteTimestamp2 are already routed by amdRoute.
    return nullptr;
}
}
