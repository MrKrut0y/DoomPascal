#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define VK_NO_PROTOTYPES
#include <windows.h>
#include <cstdio>
#include "../src/compat.hpp"
#include "../src/cpu_features.hpp"

static void stage(const char* name){std::printf("probe_stage=%s\n",name);}

int main(){
    // Preserve the last call even if the driver hangs or terminates this process.
    std::setvbuf(stdout,nullptr,_IONBF,0);
    auto cpu=cpu_lab::detect();
    std::printf("cpu_support=%s\n",cpu==cpu_lab::enabled?"avx_only":cpu==cpu_lab::native?"avx2":"no_avx");
    stage("load_vulkan");
    auto dll=LoadLibraryExW(L"vulkan-1.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll){std::printf("win32_error=%lu\n",GetLastError());return 10;}
    stage("vkGetInstanceProcAddr");
    auto get=reinterpret_cast<PFN_vkGetInstanceProcAddr>(GetProcAddress(dll,"vkGetInstanceProcAddr"));
    if(!get)return 11;
    VkInstance instance{};
#define LOAD(name) stage("resolve_" #name); auto name=reinterpret_cast<PFN_##name>(get(instance,#name)); if(!name)return 12
    LOAD(vkEnumerateInstanceVersion);
    uint32_t version=0;
    stage("vkEnumerateInstanceVersion");
    auto result=vkEnumerateInstanceVersion(&version);
    if(result!=VK_SUCCESS){std::printf("vk_result=%d\n",int(result));return 13;}
    std::printf("loader_api=%u.%u.%u\n",VK_API_VERSION_MAJOR(version),VK_API_VERSION_MINOR(version),VK_API_VERSION_PATCH(version));
    if(version<VK_API_VERSION_1_2)return 14;
    LOAD(vkCreateInstance);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName="DoomPascal GPU check";
    app.apiVersion=version>=VK_API_VERSION_1_3?VK_API_VERSION_1_3:VK_API_VERSION_1_2;
    VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ci.pApplicationInfo=&app;
    stage("vkCreateInstance");
    result=vkCreateInstance(&ci,nullptr,&instance);
    if(result!=VK_SUCCESS){std::printf("instance_error=%d\n",int(result));return 15;}
    LOAD(vkDestroyInstance);
    LOAD(vkEnumeratePhysicalDevices);
    LOAD(vkEnumerateDeviceExtensionProperties);
    LOAD(vkGetPhysicalDeviceProperties);
    LOAD(vkGetPhysicalDeviceFeatures2);
    VkPhysicalDevice cards[32]{};
    uint32_t count=32;
    stage("vkEnumeratePhysicalDevices");
    result=vkEnumeratePhysicalDevices(instance,&count,cards);
    if(result!=VK_SUCCESS){std::printf("vk_result=%d\n",int(result));return 16;}
    std::printf("gpu_count=%u\n",count);
    if(!count){vkDestroyInstance(instance,nullptr);return 17;}
    bool candidate=false;
    for(uint32_t n=0;n<count;n++){
        std::printf("probe_gpu=%u\n",n);
        compat::Probe probe{stage};
        auto c=compat::inspect(cards[n],vkGetPhysicalDeviceProperties,vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2,&probe);
        auto &p=c.props;
        for(auto &ch:p.deviceName)if(ch && (ch<32 || ch>126))ch='?';
        p.deviceName[sizeof(p.deviceName)-1]=0;
        std::printf("GPU %u | %s | PCI %04x:%04x | Vulkan %u.%u.%u | driver %u",n,p.deviceName,p.vendorID,p.deviceID,
            VK_API_VERSION_MAJOR(p.apiVersion),VK_API_VERSION_MINOR(p.apiVersion),VK_API_VERSION_PATCH(p.apiVersion),p.driverVersion);
        if(p.vendorID==0x10de)std::printf(" (%u.%02u)",p.driverVersion>>22,(p.driverVersion>>14)&255);
        if(p.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU)std::printf(" | integrated");
        if(probe.error)std::printf("\ndevice_error=%s VkResult=%d",probe.error,int(probe.result));
        std::printf("\nRT_pipeline=%d AS=%d deferred=%d address=%d swapchain=%d ray_query=%d FP16=%d mesh_NV=%d\nstatus=%s\n",
            c.pipeline,c.accel,c.deferred,c.address,c.swap,c.query,c.fp16,c.mesh,c.status());
        if(c.nativeOff() || c.pascalOff())std::puts("rt_off_available=1");
        if(c.rx5000Off())std::puts("rx5000_fp16=1");
        if(c.polarisOff())std::puts("polaris_off=1");
        if(c.queried)std::printf("fragment_shading_rate_ext=%u\n",unsigned(c.shadingRate));
        if(c.queried && p.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU){
            auto memory=(PFN_vkGetPhysicalDeviceMemoryProperties)get(instance,"vkGetPhysicalDeviceMemoryProperties");
            if(memory){
                VkPhysicalDeviceMemoryProperties props{};
                memory(cards[n],&props);
                VkDeviceSize total=0;
                for(uint32_t i=0;i<props.memoryHeapCount;i++)
                    if(props.memoryHeaps[i].flags&VK_MEMORY_HEAP_DEVICE_LOCAL_BIT)total+=props.memoryHeaps[i].size;
                if(total)std::printf("vram_mib=%llu\n",(unsigned long long)(total>>20));
            }
        }
        candidate|=c.eligible() || c.native() || c.raster();
    }
    stage("vkDestroyInstance");
    vkDestroyInstance(instance,nullptr);
    return candidate?0:20;
}
