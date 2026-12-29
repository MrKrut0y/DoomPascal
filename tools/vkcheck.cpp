#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define VK_NO_PROTOTYPES
#include <windows.h>
#include <cstdio>
#include "../src/compat.hpp"

int main(){
    auto dll=LoadLibraryExW(L"vulkan-1.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll)return 10;
    auto get=reinterpret_cast<PFN_vkGetInstanceProcAddr>(GetProcAddress(dll,"vkGetInstanceProcAddr"));
    if(!get)return 11;
    VkInstance instance{};
#define LOAD(name) auto name=reinterpret_cast<PFN_##name>(get(instance,#name)); if(!name)return 12
    LOAD(vkEnumerateInstanceVersion);
    uint32_t version=0;
    if(vkEnumerateInstanceVersion(&version)!=VK_SUCCESS)return 13;
    std::printf("loader_api=%u.%u.%u\n",VK_API_VERSION_MAJOR(version),VK_API_VERSION_MINOR(version),VK_API_VERSION_PATCH(version));
    if(version<VK_API_VERSION_1_2)return 14;
    LOAD(vkCreateInstance);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName="DoomPascal GPU check";
    app.apiVersion=version>=VK_API_VERSION_1_3?VK_API_VERSION_1_3:VK_API_VERSION_1_2;
    VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ci.pApplicationInfo=&app;
    auto result=vkCreateInstance(&ci,nullptr,&instance);
    if(result!=VK_SUCCESS){std::printf("instance_error=%d\n",int(result));return 15;}
    LOAD(vkDestroyInstance);
    LOAD(vkEnumeratePhysicalDevices);
    LOAD(vkEnumerateDeviceExtensionProperties);
    LOAD(vkGetPhysicalDeviceProperties);
    LOAD(vkGetPhysicalDeviceFeatures2);
    VkPhysicalDevice cards[32]{};
    uint32_t count=32;
    if(vkEnumeratePhysicalDevices(instance,&count,cards)!=VK_SUCCESS || !count)return 16;
    bool candidate=false;
    for(uint32_t n=0;n<count;n++){
        auto c=compat::inspect(cards[n],vkGetPhysicalDeviceProperties,vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2);
        auto &p=c.props;
        for(auto &ch:p.deviceName)if(ch && (ch<32 || ch>126))ch='?';
        p.deviceName[sizeof(p.deviceName)-1]=0;
        std::printf("GPU %u | %s | PCI %04x:%04x | Vulkan %u.%u.%u | driver %u",n,p.deviceName,p.vendorID,p.deviceID,
            VK_API_VERSION_MAJOR(p.apiVersion),VK_API_VERSION_MINOR(p.apiVersion),VK_API_VERSION_PATCH(p.apiVersion),p.driverVersion);
        if(p.vendorID==0x10de)std::printf(" (%u.%02u)",p.driverVersion>>22,(p.driverVersion>>14)&255);
        if(p.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU)std::printf(" | integrated");
        std::printf("\nRT_pipeline=%d AS=%d deferred=%d address=%d swapchain=%d ray_query=%d FP16=%d mesh_NV=%d\nstatus=%s\n",
            c.pipeline,c.accel,c.deferred,c.address,c.swap,c.query,c.fp16,c.mesh,c.status());
        if(c.nativeOff() || c.pascalOff())std::puts("rt_off_available=1");
        if(c.rx5000Off())std::puts("rx5000_fp16=1");
        candidate|=c.eligible() || c.native() || c.raster();
    }
    vkDestroyInstance(instance,nullptr);
    return candidate?0:20;
}
