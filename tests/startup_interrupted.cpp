// Issue #12 regression, mock Windows driver. No window, hardware or game needed.
#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1
#define NATIVE_OFF 1
#include "../src/proxy.cpp"
#include <cassert>
#include <cstdlib>
#ifdef CPU_RX_INTEGRATION_TEST
// Reuse the standalone test's AVX2/FMA markers only in this mock game.
#define main standalone_cpu_test
#include "cpu_test.cpp"
#undef main
static void checkCpuDuringStartup(){
    auto shared=rtstats::counters();
    assert(shared && cpu_lab::detect()==cpu_lab::native);
    auto data=shared+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords+rtstats::logWords;
    cpu_lab::image=GetModuleHandleW(nullptr);
    cpu_lab::counters=data;
    cpu_lab::batch_fma=true;
    auto test=AddVectoredExceptionHandler(1,bridge);
    assert(test);
    TestVec input[3]{},output[2]{},ref[2]{};
    input[0].fill(0x3f800000);
    input[1].fill(0x40000000);
    input[2].fill(0x40000000);
    input[1][6]=input[0][6];
    run_compare(input,input+1,ref,0);
    run_compare(input,input+1,output,1);
    assert(output[0]==ref[0] && output[1]==ref[1]);
    run_sse(input,ref,0);
    run_sse(input,output,1);
    assert(output[0]==ref[0] && output[1]==ref[1]);
    assert(RemoveVectoredExceptionHandler(test));
    cpu_lab::counters=nullptr;
}
#endif
static uint32_t device;

extern "C" {
void VKAPI_CALL vkGetPhysicalDeviceMemoryProperties2(VkPhysicalDevice, VkPhysicalDeviceMemoryProperties2* p){p->memoryProperties={};}
void VKAPI_CALL vkGetPhysicalDeviceProperties(VkPhysicalDevice, VkPhysicalDeviceProperties* p){
    *p={};p->vendorID=0x1002;p->deviceID=device;
    p->deviceType=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;p->apiVersion=VK_API_VERSION_1_3;
}
VkResult VKAPI_CALL vkEnumerateDeviceExtensionProperties(VkPhysicalDevice,const char*,uint32_t* n,VkExtensionProperties* out){
    if(out){
        assert(*n>=3);
        strcpy(out[0].extensionName,"VK_KHR_pipeline_library");
        strcpy(out[1].extensionName,"VK_KHR_swapchain");
        strcpy(out[2].extensionName,"VK_AMD_gcn_shader");
    }
    *n=3;return VK_SUCCESS;
}
void VKAPI_CALL vkGetPhysicalDeviceFormatProperties2(VkPhysicalDevice,VkFormat,VkFormatProperties2 *p){
    p->formatProperties.bufferFeatures=VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT;
    static_cast<VkFormatProperties3*>(p->pNext)->bufferFeatures=VK_FORMAT_FEATURE_2_VERTEX_BUFFER_BIT;
}
void VKAPI_CALL vkGetPhysicalDeviceFeatures2(VkPhysicalDevice,VkPhysicalDeviceFeatures2* f){
    auto v=static_cast<VkPhysicalDeviceVulkan12Features*>(f->pNext);
    if(v->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES){
        static_cast<VkPhysicalDeviceVulkan13Features*>(f->pNext)->synchronization2=VK_TRUE;
        return;
    }
    assert(v->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES);
    v->shaderFloat16=v->bufferDeviceAddress=VK_TRUE;
}
VkResult VKAPI_CALL vkCreateDevice(VkPhysicalDevice,const VkDeviceCreateInfo* ci,const VkAllocationCallbacks*,VkDevice* d){
    auto v=static_cast<const VkPhysicalDeviceVulkan12Features*>(ci->pNext);
    assert(v->shaderFloat16 && v->pNext);
    assert(static_cast<const VkPhysicalDeviceVulkan13Features*>(v->pNext)->synchronization2);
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
    if(!strcmp(key,"vkCreateSwapchainKHR"))return (PFN_vkVoidFunction)vkCreateSwapchainKHR;
    if(!strcmp(key,"vkGetSwapchainImagesKHR"))return (PFN_vkVoidFunction)vkGetSwapchainImagesKHR;
    return nullptr;
}
}
int main(int argc,char** argv){
    assert(argc==2);
    device=std::strtoul(argv[1],nullptr,16);
    assert(capture());
    auto gpu=(VkPhysicalDevice)1;
    VkExtensionProperties list[12]{};uint32_t count=12;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,list)==VK_SUCCESS);
    assert(!has(list,count,"VK_NV_mesh_shader"));
    assert(!has(list,count,"VK_AMD_gcn_shader") && has(list,count,"VK_KHR_swapchain"));
    VkPhysicalDeviceProperties props{};
    trace_vkGetPhysicalDeviceProperties(gpu,&props);
    assert(props.vendorID==0 && props.deviceID==device);
    VkFormatProperties3 ext{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3};
    VkFormatProperties2 fmt{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2,&ext};
    auto khr=(PFN_vkGetPhysicalDeviceFormatProperties2)redirect("vkGetPhysicalDeviceFormatProperties2KHR",
                (PFN_vkVoidFunction)vkGetPhysicalDeviceFormatProperties2);
    assert(khr==trace_vkGetPhysicalDeviceFormatProperties2);
    khr(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    assert(fmt.formatProperties.bufferFeatures==(VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT |
           VK_FORMAT_FEATURE_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR));
    assert(ext.bufferFeatures==(VK_FORMAT_FEATURE_2_VERTEX_BUFFER_BIT |
           VK_FORMAT_FEATURE_2_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR));
    khr(gpu,VK_FORMAT_R16G16B16A16_SFLOAT,&fmt);
    assert(fmt.formatProperties.bufferFeatures==VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT);
    auto id=device;
    for(auto other:{0x15e7,0x67df,0x73bf}){
        device=other;
        khr(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
        assert(fmt.formatProperties.bufferFeatures==VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT);
        assert(ext.bufferFeatures==VK_FORMAT_FEATURE_2_VERTEX_BUFFER_BIT);
        trace_vkGetPhysicalDeviceProperties(gpu,&props);
        assert(props.vendorID==0x1002);
    }
    device=id;
    VkPhysicalDeviceVulkan13Features v13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    v.shaderFloat16=VK_TRUE;v.pNext=&v13;
    VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&v};
    const char* names[]={"VK_KHR_swapchain","VK_KHR_ray_query"};
    ci.enabledExtensionCount=2;ci.ppEnabledExtensionNames=names;
    VkDevice d{};
    assert(startup_vkCreateDevice(gpu,&ci,nullptr,&d)==VK_SUCCESS);
    assert(v.shaderFloat16 && ci.enabledExtensionCount==2 && !v13.synchronization2);
    assert(rx5000::syncDevice.load()==d);
#ifdef CPU_RX_INTEGRATION_TEST
    checkCpuDuringStartup();
#endif
    auto get=(PFN_vkGetSwapchainImagesKHR)trace_vkGetDeviceProcAddr(d,"vkGetSwapchainImagesKHR");
    assert(get && !trace_vkGetDeviceProcAddr(d,"vkCreateImage"));
    VkSwapchainCreateInfoKHR sc{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    sc.imageExtent={1920,1080};sc.presentMode=VK_PRESENT_MODE_FIFO_KHR;
    VkSwapchainKHR swap{};
    assert(startup_vkCreateSwapchainKHR(d,&sc,nullptr,&swap)==VK_SUCCESS);
    get(d,swap,&count,nullptr);
    return 1;
}
