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
        assert(*n>=2);
        strcpy(out[0].extensionName,"VK_KHR_pipeline_library");
        strcpy(out[1].extensionName,"VK_KHR_swapchain");
    }
    *n=2;return VK_SUCCESS;
}
void VKAPI_CALL vkGetPhysicalDeviceFeatures2(VkPhysicalDevice,VkPhysicalDeviceFeatures2* f){
    auto v=static_cast<VkPhysicalDeviceVulkan12Features*>(f->pNext);
    assert(v->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES);
    v->shaderFloat16=VK_FALSE;v->bufferDeviceAddress=VK_TRUE;
}
void VKAPI_CALL vkGetPhysicalDeviceFormatProperties2(VkPhysicalDevice,VkFormat,VkFormatProperties2* p){
    p->formatProperties.bufferFeatures=0x58;
}
VkResult VKAPI_CALL vkCreateDevice(VkPhysicalDevice,const VkDeviceCreateInfo* ci,const VkAllocationCallbacks*,VkDevice* d){
    auto v=static_cast<const VkPhysicalDeviceVulkan12Features*>(ci->pNext);
    assert(bool(v->shaderFloat16)!=rtstats::widenHalf() && !v->pNext);
    assert(ci->enabledExtensionCount==1 && !strcmp(ci->ppEnabledExtensionNames[0],"VK_KHR_swapchain"));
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
    bool expected=bool(std::atoi(argv[3]));
    device=std::strtoul(argv[1],nullptr,16);
    auto gpu=(VkPhysicalDevice)1;
    assert(testGPU(gpu)==expected);
    VkFormatProperties2 fmt{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2};
    trace_vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R8_UNORM,&fmt);
    assert(fmt.formatProperties.bufferFeatures==0x58);
    trace_vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    if(launcher()){
        assert(fmt.formatProperties.bufferFeatures==(expected ? 0x20000058u : 0x58u));
        return 0;
    }
    assert(capture() && fmt.formatProperties.bufferFeatures==0x58);
    VkExtensionProperties list[12]{};uint32_t count=12;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,list)==VK_SUCCESS);
    assert(!has(list,count,"VK_NV_mesh_shader"));
    VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&v};
    trace_vkGetPhysicalDeviceFeatures2(gpu,&query);
    assert(v.shaderFloat16 && v.bufferDeviceAddress);
    VkPhysicalDeviceShaderFloat16Int8Features alt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES};
    alt.shaderFloat16=VK_TRUE;alt.shaderInt8=VK_TRUE;
    VkDeviceCreateInfo altCI{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&alt};
    lab::Device copy;assert(copy.prepare(altCI));
    auto masked=static_cast<const VkPhysicalDeviceShaderFloat16Int8Features*>(altCI.pNext);
    assert(!masked->shaderFloat16 && masked->shaderInt8 && alt.shaderFloat16);
    VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&v};
    const char* names[]={"VK_KHR_swapchain","VK_KHR_ray_query","VK_KHR_pipeline_library"};
    ci.enabledExtensionCount=3;ci.ppEnabledExtensionNames=names;
    VkDevice d{};
    assert(startup_vkCreateDevice(gpu,&ci,nullptr,&d)==VK_SUCCESS);
    assert(v.shaderFloat16 && ci.enabledExtensionCount==3);
    const auto mode=rtstats::labMode();
    constexpr auto vrs="vkCmdSetFragmentShadingRateKHR";
    auto native=(PFN_vkVoidFunction)vkCreateDevice;
    assert(rx_dispatch::resolve(d,vrs,native)==native);
    assert(!rx_dispatch::resolve((VkDevice)47,vrs,nullptr));
    assert(!rx_dispatch::resolve(d,"vkCmdPipelineBarrier2KHR",nullptr)); // sync2 off
    assert(!rx_dispatch::resolve(d,"vkNotACommand",nullptr));
    auto rate=(PFN_vkCmdSetFragmentShadingRateKHR)trace_vkGetDeviceProcAddr(d,vrs);
    assert(bool(rate)==(mode==1 || mode==2));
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
        assert(bool(trace_vkGetDeviceProcAddr(d,name))==(mode==1 || mode==3));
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
