// Reproduce the extension negotiation seen on RTX 3070 in issue #3.
// As in guard.cpp, run from an isolated build directory under the engine name.
// Only the following mock driver entry points are used. No game or GPU required.
// After a portable build, create build\micromap, copy the test Vulkan loader (vulkan-1_real.dll) there and run:
// g++ -std=c++17 -static -O2 -Ibuild/Vulkan-Headers-1.4.312/include tests/rt_off_micromap.cpp build/libreal.a -o build/micromap/DOOMTheDarkAges.exe
// .\build\micromap\DOOMTheDarkAges.exe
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

static const char* const names[]={
    "VK_KHR_swapchain","VK_NV_dedicated_allocation_image_aliasing",
    "VK_EXT_shader_subgroup_ballot","VK_EXT_memory_budget",
    "VK_EXT_subgroup_size_control","VK_EXT_calibrated_timestamps",
    "VK_EXT_hdr_metadata","VK_EXT_full_screen_exclusive",
    "VK_KHR_fragment_shading_rate","VK_KHR_deferred_host_operations",
    "VK_KHR_pipeline_library","VK_KHR_ray_tracing_pipeline",
    "VK_KHR_acceleration_structure","VK_KHR_ray_query",
    "VK_KHR_synchronization2","VK_EXT_opacity_micromap",
    "VK_NV_ray_tracing_invocation_reorder","VK_KHR_push_descriptor",
    "VK_NVX_binary_import","VK_NVX_image_view_handle",
    "VK_NV_low_latency","VK_KHR_get_memory_requirements2"
};
static bool enabled=false;
static bool arc=false;
static const char* const lookup="vkGetMicromapBuildSizesEXT";
static void VKAPI_CALL dummy(){}
extern "C" {
VKAPI_ATTR void VKAPI_CALL vkGetPhysicalDeviceProperties(VkPhysicalDevice,VkPhysicalDeviceProperties* p){
    *p={};p->deviceType=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
    p->apiVersion=VK_API_VERSION_1_4;p->vendorID=arc?0x8086:0x10de;p->deviceID=arc?0x56a0:0x2484;
}
VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateDeviceExtensionProperties(VkPhysicalDevice,const char*,
        uint32_t* count,VkExtensionProperties* out){
    constexpr uint32_t n=sizeof(names)/sizeof(*names);
    if(!out){*count=n;return VK_SUCCESS;}
    *count=std::min(*count,n);
    for(uint32_t i=0;i<*count;i++)strcpy(out[i].extensionName,names[i]);
    return *count<n?VK_INCOMPLETE:VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL vkGetPhysicalDeviceFeatures2(VkPhysicalDevice,VkPhysicalDeviceFeatures2* f){
    for(auto n=(VkBaseOutStructure*)f->pNext;n;n=n->pNext)switch(n->sType){
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES:{
            auto& v=*(VkPhysicalDeviceVulkan12Features*)n;
            v.shaderFloat16=v.bufferDeviceAddress=VK_TRUE;break;}
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR:
            ((VkPhysicalDeviceRayTracingPipelineFeaturesKHR*)n)->rayTracingPipeline=VK_TRUE;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR:
            ((VkPhysicalDeviceAccelerationStructureFeaturesKHR*)n)->accelerationStructure=VK_TRUE;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR:
            ((VkPhysicalDeviceRayQueryFeaturesKHR*)n)->rayQuery=VK_TRUE;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_FEATURES_EXT:{
            auto& v=*(VkPhysicalDeviceOpacityMicromapFeaturesEXT*)n;
            v.micromap=v.micromapCaptureReplay=v.micromapHostCommands=VK_TRUE;break;}
        default:break;
    }
}
VKAPI_ATTR VkResult VKAPI_CALL vkCreateDevice(VkPhysicalDevice,const VkDeviceCreateInfo* ci,
        const VkAllocationCallbacks*,VkDevice* out){
    bool swap=false,hdr=false;
    for(unsigned i=0;i<ci->enabledExtensionCount;i++){
        const char* name=ci->ppEnabledExtensionNames[i];
        swap|=!strcmp(name,"VK_KHR_swapchain");hdr|=!strcmp(name,"VK_EXT_hdr_metadata");
        enabled|=!strcmp(name,"VK_EXT_opacity_micromap");
    }
    assert(swap && hdr && !enabled && ci->enabledExtensionCount==16);
    *out=(VkDevice)1;
    return VK_SUCCESS;
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice,const char* n){
    return !strcmp(n,lookup) && !enabled ? nullptr : dummy;
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance,const char*){return dummy;}
}
int main(int argc,char** argv){
    arc=argc==2 && !strcmp(argv[1],"--arc");
    assert(capture());
    auto gpu=(VkPhysicalDevice)1;
    assert(testGPU(gpu));
    uint32_t n=0;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,nullptr)==VK_SUCCESS && n>1);
    std::vector<VkExtensionProperties> list(n);
    uint32_t shortCount=n-1;
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&shortCount,list.data())==VK_INCOMPLETE);
    assert(shortCount==n-1);
    assert(trace_vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,list.data())==VK_SUCCESS && n==list.size());
    std::vector<const char*> requested;
    for(const auto& e:list)requested.push_back(e.extensionName);
    VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    ci.enabledExtensionCount=n;ci.ppEnabledExtensionNames=requested.data();
    VkDevice d{};
    assert(trace_vkCreateDevice(gpu,&ci,nullptr,&d)==VK_SUCCESS);
    assert(trace_vkGetDeviceProcAddr(d,"vkSetHdrMetadataEXT")==dummy);
    if(has(list.data(),n,"VK_EXT_opacity_micromap") && !trace_vkGetDeviceProcAddr(d,lookup)){
        puts("FAIL: advertised opacity micromaps but vkGetMicromapBuildSizesEXT is missing");
        return 10;
    }
    assert(n==21 && !has(list.data(),n,"VK_EXT_opacity_micromap"));
    assert(has(list.data(),n,"VK_KHR_ray_query") && has(list.data(),n,"VK_KHR_pipeline_library"));
    assert(!trace_vkGetInstanceProcAddr(VK_NULL_HANDLE,lookup));
    assert(!trace_vkGetDeviceProcAddr(d,lookup));
    VkPhysicalDeviceFeatures2 f{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
    VkPhysicalDeviceOpacityMicromapFeaturesEXT m{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_FEATURES_EXT};
    VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    f.pNext=&m;m.pNext=&v;
    trace_vkGetPhysicalDeviceFeatures2(gpu,&f);
    assert(!m.micromap && !m.micromapCaptureReplay && !m.micromapHostCommands);
    assert(m.pNext==&v && v.shaderFloat16 && v.bufferDeviceAddress);
    VkPhysicalDeviceOpacityMicromapPropertiesEXT props{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_PROPERTIES_EXT};
    props.maxOpacity2StateSubdivisionLevel=props.maxOpacity4StateSubdivisionLevel=12;
    lab::features(&props);
    assert(!props.maxOpacity2StateSubdivisionLevel && !props.maxOpacity4StateSubdivisionLevel);
    puts("PASS: no micromap request, HDR, pipeline library and native FP16 preserved");
}
