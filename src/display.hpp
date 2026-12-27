#pragma once

namespace display {
// Track only the device successfully created for this session. Do not make guesses for other handles.
inline std::atomic<VkPhysicalDevice> physical{};
inline std::atomic<VkDevice> logical{};

inline bool eligible(const VkSwapchainCreateInfoKHR& info){
    if(info.presentMode!=VK_PRESENT_MODE_IMMEDIATE_KHR || info.flags!=0)return false;
    // Leave dynamic presentation and any unknown swapchain extensions untouched.
    for(auto p=static_cast<const VkBaseInStructure*>(info.pNext);p;p=p->pNext){
        if(p->sType!=VK_STRUCTURE_TYPE_SURFACE_FULL_SCREEN_EXCLUSIVE_INFO_EXT &&
           p->sType!=VK_STRUCTURE_TYPE_SURFACE_FULL_SCREEN_EXCLUSIVE_WIN32_INFO_EXT)return false;
    }
    return true;
}

inline bool canUseFifo(VkDevice device,const VkSwapchainCreateInfoKHR& info){
    if(!eligible(info) || device!=logical.load())return false;
    auto gpu=physical.load();
    if(!gpu)return false;
    VkPresentModeKHR modes[32]{};
    uint32_t n=32;
    auto r=vkGetPhysicalDeviceSurfacePresentModesKHR(gpu,info.surface,&n,modes);
    if(r!=VK_SUCCESS || n>32 || std::find(modes,modes+n,VK_PRESENT_MODE_FIFO_KHR)==modes+n)
        return false;
    VkSurfaceCapabilitiesKHR caps{};
    if(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(gpu,info.surface,&caps)!=VK_SUCCESS)return false;
    return info.minImageCount>=caps.minImageCount &&
           (!caps.maxImageCount || info.minImageCount<=caps.maxImageCount);
}
}
