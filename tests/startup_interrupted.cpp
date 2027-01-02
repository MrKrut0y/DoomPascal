// Issue #12 regression, mock Windows driver. No window, hardware or game needed.
#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1

#include "../src/proxy.cpp"
#include <cassert>
#include <cstdlib>
static uint32_t device;
static const char* card;

extern "C" {
void VKAPI_CALL vkGetPhysicalDeviceProperties(VkPhysicalDevice, VkPhysicalDeviceProperties* p){
    *p={};std::snprintf(p->deviceName,sizeof(p->deviceName),"%s",card);p->vendorID=0x1002;p->deviceID=device;
    p->deviceType=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;p->apiVersion=VK_API_VERSION_1_3;
}
VkResult VKAPI_CALL vkEnumerateDeviceExtensionProperties(VkPhysicalDevice,const char*,uint32_t* n,VkExtensionProperties* out){
    if(out){
        if(*n<6){
            assert(*n==1);
            strcpy(out[0].extensionName,"VK_KHR_pipeline_library");
            return VK_INCOMPLETE;
        }
        strcpy(out[0].extensionName,"VK_KHR_pipeline_library");
        strcpy(out[1].extensionName,"VK_KHR_swapchain");
    }
    if(out){
        strcpy(out[2].extensionName,"VK_AMD_gcn_shader");
        strcpy(out[3].extensionName,"VK_AMD_memory_overallocation_behavior");
        strcpy(out[4].extensionName,"VK_AMD_shader_explicit_vertex_parameter");
        strcpy(out[5].extensionName,"VK_AMD_shader_trinary_minmax");
    }
    *n=6;return VK_SUCCESS;
}
void VKAPI_CALL vkGetPhysicalDeviceFeatures2(VkPhysicalDevice,VkPhysicalDeviceFeatures2* f){
    auto v=static_cast<VkPhysicalDeviceVulkan12Features*>(f->pNext);
    assert(v->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES);
    v->shaderFloat16=VK_FALSE;v->bufferDeviceAddress=VK_TRUE;
}
void VKAPI_CALL vkGetPhysicalDeviceProperties2(VkPhysicalDevice g,VkPhysicalDeviceProperties2* p){
    vkGetPhysicalDeviceProperties(g,&p->properties);
}
void VKAPI_CALL vkGetPhysicalDeviceFormatProperties2(VkPhysicalDevice,VkFormat,VkFormatProperties2* p){
    p->formatProperties.bufferFeatures=0x58;
}
// Simulate the 512 MiB failure in #11 without consuming any VRAM.
VkResult VKAPI_CALL vkAllocateMemory(VkDevice,const VkMemoryAllocateInfo* i,const VkAllocationCallbacks*,VkDeviceMemory* out){
    if(i->allocationSize>4096)return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    *out=(VkDeviceMemory)5;return VK_SUCCESS;
}
VkResult VKAPI_CALL vkCreateDevice(VkPhysicalDevice,const VkDeviceCreateInfo* ci,const VkAllocationCallbacks*,VkDevice* d){
    auto v=static_cast<const VkPhysicalDeviceVulkan12Features*>(ci->pNext);
    assert(!v->shaderFloat16 && !v->pNext);
    assert(ci->enabledExtensionCount==2 && !strcmp(ci->ppEnabledExtensionNames[0],"VK_KHR_swapchain"));
    assert(!strcmp(ci->ppEnabledExtensionNames[1],"VK_AMD_memory_overallocation_behavior"));
    *d=(VkDevice)2;return VK_SUCCESS;
}
VkResult VKAPI_CALL vkCreateSwapchainKHR(VkDevice,const VkSwapchainCreateInfoKHR*,const VkAllocationCallbacks*,VkSwapchainKHR* out){
    *out=(VkSwapchainKHR)3;return VK_SUCCESS;
}
VkResult VKAPI_CALL vkGetSwapchainImagesKHR(VkDevice,VkSwapchainKHR,uint32_t*,VkImage*){
    // Exit before returning a result, as in an abruptly terminated game.
    ExitProcess(0);
}
PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice,const char* key){
    if(!strcmp(key,"vkCmdPipelineBarrier2") || !strcmp(key,"vkCmdWaitEvents2") ||
       !strcmp(key,"vkCmdSetEvent2") || !strcmp(key,"vkCmdResetEvent2") ||
       !strcmp(key,"vkCmdWriteTimestamp2") || !strcmp(key,"vkQueueSubmit2"))
        return reinterpret_cast<PFN_vkVoidFunction>(vkCreateDevice); // lookup only
    if(!strcmp(key,"vkCreateSwapchainKHR"))return (PFN_vkVoidFunction)vkCreateSwapchainKHR;
    if(!strcmp(key,"vkGetSwapchainImagesKHR"))return (PFN_vkVoidFunction)vkGetSwapchainImagesKHR;
    return nullptr;
}
}
int main(int argc,char** argv){
    assert(argc==4);
    card=argv[2];
    const bool match=argv[3][0]=='1';
    device=std::strtoul(argv[1],nullptr,16);
    auto gpu=(VkPhysicalDevice)1;
    const auto mode=rtstats::labMode();
    const bool neutral=capture() && (mode==1 || mode==2) && match;
    const bool filter=capture() && (mode==1 || mode==2 || mode==3) && match;
    VkPhysicalDeviceProperties p{};
    VkPhysicalDeviceProperties2 q{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    trace_vkGetPhysicalDeviceProperties(gpu,&p);
    trace_vkGetPhysicalDeviceProperties2(gpu,&q);
    assert(p.vendorID==(neutral?0u:0x1002u) && q.properties.vendorID==p.vendorID);
    assert(q.properties.deviceID==device && p.deviceID==device);
    assert(testGPU(gpu)==(match));
    VkExtensionProperties list[16]{};
    uint32_t count=0;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,nullptr)==VK_SUCCESS);
    auto full=count;
    assert(count<=16);
    count=1;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,list)==VK_INCOMPLETE && count==1);
    count=16;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,list)==VK_SUCCESS && count==full);
    assert(has(list,count,"VK_KHR_swapchain") && has(list,count,"VK_KHR_pipeline_library"));
    assert(has(list,count,"VK_AMD_gcn_shader")!=filter);
    assert(has(list,count,"VK_AMD_memory_overallocation_behavior")); // never hidden
    VkFormatProperties2 fmt{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2};
    trace_vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R8_UNORM,&fmt);
    assert(fmt.formatProperties.bufferFeatures==0x58);
    trace_vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    if(launcher()){
        assert(fmt.formatProperties.bufferFeatures==(!match ? 0x58u : 0x20000058u));
        return 0;
    }
    assert(capture());
    if(!match){
        assert(fmt.formatProperties.bufferFeatures==0x58);
        return 0;
    }
    assert(fmt.formatProperties.bufferFeatures==0x20000058);
    VkFormatProperties3 wide{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3};
    wide.bufferFeatures=0x100000058ULL;
    fmt.pNext=&wide;
    trace_vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    assert(wide.bufferFeatures==0x120000058ULL && fmt.pNext==&wide && !wide.optimalTilingFeatures);
    for(auto name:{"VK_KHR_ray_query","VK_KHR_ray_tracing_pipeline","VK_KHR_deferred_host_operations",
                   "VK_KHR_acceleration_structure","VK_KHR_pipeline_library"})
        assert(has(list,count,name));
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,list)==VK_SUCCESS);
    assert(!has(list,count,"VK_NV_mesh_shader"));
    VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    v.shaderFloat16=VK_TRUE;
    VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&v};
    const char* names[]={"VK_KHR_swapchain","VK_KHR_ray_query","VK_KHR_ray_tracing_pipeline",
                         "VK_KHR_deferred_host_operations","VK_KHR_acceleration_structure","VK_AMD_memory_overallocation_behavior"};
    ci.enabledExtensionCount=6;ci.ppEnabledExtensionNames=names;
    VkDevice d{};
    assert(startup_vkCreateDevice(gpu,&ci,nullptr,&d)==VK_SUCCESS);
    assert(v.shaderFloat16 && ci.enabledExtensionCount==6);
    VkMemoryAllocateInfo alloc{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    alloc.memoryTypeIndex=2;
    VkDeviceMemory mem{};
    alloc.allocationSize=4096;
    assert(startup_vkAllocateMemory(d,&alloc,nullptr,&mem)==VK_SUCCESS);
    alloc.allocationSize=512ull<<20;
    assert(startup_vkAllocateMemory(d,&alloc,nullptr,&mem)==VK_ERROR_OUT_OF_DEVICE_MEMORY);
    alloc.allocationSize=768ull<<20;alloc.memoryTypeIndex=5;
    assert(startup_vkAllocateMemory(d,&alloc,nullptr,&mem)==VK_ERROR_OUT_OF_DEVICE_MEMORY);
    // The general loader and the engine both request this command.
    constexpr auto key="vkGetAccelerationStructureBuildSizesKHR";
    assert(trace_vkGetDeviceProcAddr(d,key));
    auto sizes=(PFN_vkGetAccelerationStructureBuildSizesKHR)trace_vkGetDeviceProcAddr(d,key);
    assert(sizes);
    VkAccelerationStructureBuildGeometryInfoKHR info{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    VkAccelerationStructureBuildSizesInfoKHR out{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    sizes(d,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,&info,nullptr,&out);
    assert(out.accelerationStructureSize==256 && out.buildScratchSize==256 && out.updateScratchSize==256);

    constexpr auto vrs="vkCmdSetFragmentShadingRateKHR";
    auto native=(PFN_vkVoidFunction)vkCreateDevice;
    assert(rx_dispatch::resolve(d,vrs,native)==native);
    assert(!rx_dispatch::resolve((VkDevice)47,vrs,nullptr));
    assert(!rx_dispatch::resolve(d,"vkCmdPipelineBarrier2KHR",nullptr)); // sync2 off
    assert(!rx_dispatch::resolve(d,"vkNotACommand",nullptr));
    auto rate=(PFN_vkCmdSetFragmentShadingRateKHR)trace_vkGetDeviceProcAddr(d,vrs);
    assert(bool(rate)==(mode!=4));
    if(rate){
        VkExtent2D size{2,2};VkFragmentShadingRateCombinerOpKHR ops[2]{};
        rate({},&size,ops);
    }
    VkPhysicalDeviceVulkan13Features v13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    v13.synchronization2=VK_TRUE;
    const char* ext="VK_KHR_fragment_shading_rate";
    VkDeviceCreateInfo enabled{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&v13};
    enabled.enabledExtensionCount=1;enabled.ppEnabledExtensionNames=&ext;
    rx_dispatch::configure(d,enabled,false);
    assert(!rx_dispatch::resolve(d,vrs,nullptr));
    for(auto name:{"vkCmdPipelineBarrier2KHR","vkCmdSetEvent2KHR","vkCmdResetEvent2KHR",
                   "vkCmdWaitEvents2KHR","vkCmdWriteTimestamp2KHR","vkQueueSubmit2KHR"}){
        assert(rx_dispatch::resolve(d,name,native)==native);
        assert(bool(trace_vkGetDeviceProcAddr(d,name))==(mode!=4));
    }
    rx_dispatch::release(d);
    assert(!rx_dispatch::resolve(d,"vkCmdSetEvent2KHR",nullptr));
    auto get=(PFN_vkGetSwapchainImagesKHR)trace_vkGetDeviceProcAddr(d,"vkGetSwapchainImagesKHR");
    assert(get && !trace_vkGetDeviceProcAddr(d,"vkCreateImage"));
    VkSwapchainCreateInfoKHR sc{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    sc.imageExtent={1920,1080};sc.presentMode=VK_PRESENT_MODE_FIFO_KHR;
    VkSwapchainKHR swap{};
    assert(startup_vkCreateSwapchainKHR(d,&sc,nullptr,&swap)==VK_SUCCESS);
    get(d,swap,&count,nullptr);
    return 1;
}
