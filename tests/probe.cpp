#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <cstdio>
#include <cassert>
#include <cstring>
#include <vector>
int main(int argc,char **argv){
    assert(argc==2 || argc==3 || argc==5);
    if(argc==5){assert(!strcmp(argv[3],"+r_allowRayTracingOnOlderGPUs") && !strcmp(argv[4],"1"));argc=3;}
    auto h=LoadLibraryW(L"vulkan-1.dll");assert(h);
#define LOAD(fn) auto fn=(PFN_##fn)GetProcAddress(h,#fn);assert(fn)
    LOAD(vkCreateInstance);LOAD(vkDestroyInstance);LOAD(vkGetInstanceProcAddr);
    LOAD(vkEnumeratePhysicalDevices);LOAD(vkGetPhysicalDeviceProperties);
    LOAD(vkGetPhysicalDeviceFeatures2);LOAD(vkGetPhysicalDeviceFormatProperties2);
    LOAD(vkEnumerateDeviceExtensionProperties);LOAD(vkCreateDevice);LOAD(vkDestroyDevice);
    LOAD(vkGetDeviceProcAddr);LOAD(vkGetPhysicalDeviceQueueFamilyProperties);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};app.apiVersion=VK_API_VERSION_1_2;
    VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};ci.pApplicationInfo=&app;
    VkInstance inst;auto status=vkCreateInstance(&ci,nullptr,&inst);
    printf("instance=%d\n",status);assert(status==VK_SUCCESS);
    uint32_t num=0;assert(vkEnumeratePhysicalDevices(inst,&num,nullptr)==VK_SUCCESS && num);
    std::vector<VkPhysicalDevice> devices(num);assert(!vkEnumeratePhysicalDevices(inst,&num,devices.data()));
    auto gpu=devices.front();VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(gpu,&props);
    printf("%s %x:%x\n",props.deviceName,props.vendorID,props.deviceID);
    assert(props.vendorID==0x10de && props.deviceID==0x1b06);
    auto enumerate=(PFN_vkEnumerateDeviceExtensionProperties)vkGetInstanceProcAddr(inst,"vkEnumerateDeviceExtensionProperties");
    assert(enumerate && !vkGetInstanceProcAddr(inst,"vkNonexistentDoomTest"));
    uint32_t n=0;assert(!enumerate(gpu,nullptr,&n,nullptr));
    std::vector<VkExtensionProperties> list(n);
    uint32_t shortN=n-1;assert(enumerate(gpu,nullptr,&shortN,list.data())==VK_INCOMPLETE && shortN==n-1);
    shortN=0;assert(enumerate(gpu,nullptr,&shortN,list.data())==VK_INCOMPLETE && shortN==0);
    uint32_t m=n;assert(!vkEnumerateDeviceExtensionProperties(gpu,nullptr,&m,list.data()) && m==n);
    bool rq=false,mesh=false;
    for(auto &e:list){rq|=!strcmp(e.extensionName,"VK_KHR_ray_query");mesh|=!strcmp(e.extensionName,"VK_NV_mesh_shader");}
    VkFormatProperties2 fmt{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2};
    vkGetPhysicalDeviceFormatProperties2(gpu,VK_FORMAT_R16G16B16A16_UNORM,&fmt);
    VkPhysicalDeviceVulkan12Features f12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    VkPhysicalDeviceVulkan11Features f11{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES,&f12};
    VkPhysicalDeviceFeatures2 f{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&f11};vkGetPhysicalDeviceFeatures2(gpu,&f);
    assert(f12.shaderFloat16==unsigned(argc==3));
    printf("extensions=%u rq=%d mesh=%d fp16=%u buffer=%08x\n",n,rq,mesh,f12.shaderFloat16,fmt.formatProperties.bufferFeatures);
    bool pipeline=argc==3 && !strcmp(argv[2],"pipeline");
    assert(int(rq)==atoi(argv[1]) && mesh==(rq && !pipeline));
    uint32_t nq=0;vkGetPhysicalDeviceQueueFamilyProperties(gpu,&nq,nullptr);assert(nq);
    float priority=1;
    VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    q.queueCount=1;q.pQueuePriorities=&priority;
    VkDeviceCreateInfo dev{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};dev.queueCreateInfoCount=1;dev.pQueueCreateInfos=&q;
    VkPhysicalDeviceRayQueryFeaturesKHR query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR as{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR};
    VkPhysicalDeviceRayTracingPipelineFeaturesKHR rt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR};
    const char *exts[]={"VK_KHR_deferred_host_operations","VK_KHR_acceleration_structure","VK_KHR_ray_tracing_pipeline","VK_KHR_ray_query"};
    if(argc==3){
        f11={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES,&f12};
        f12={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
        f12.shaderFloat16=VK_TRUE;
        dev.pNext=&f11;
        if(pipeline || !strcmp(argv[2],"meshcheck")){
            dev.enabledExtensionCount=4;dev.ppEnabledExtensionNames=exts;
            f12.bufferDeviceAddress=VK_TRUE;f12.pNext=&as;
            as.accelerationStructure=VK_TRUE;as.pNext=&query;
            query.rayQuery=VK_TRUE;query.pNext=&rt;rt.rayTracingPipeline=VK_TRUE;
        }
    }
    VkDevice d;assert(vkCreateDevice(gpu,&dev,nullptr,&d)==VK_SUCCESS);
    if(argc==3)assert(f12.shaderFloat16==VK_TRUE);
    if(pipeline || (argc==3 && !strcmp(argv[2],"meshcheck"))){
        assert(as.pNext==&query && query.pNext==&rt && query.rayQuery==VK_TRUE);
        assert(vkGetDeviceProcAddr(d,"vkGetAccelerationStructureBuildSizesKHR"));
        assert(vkGetDeviceProcAddr(d,"vkCreateRayTracingPipelinesKHR"));
    }
    assert(vkGetDeviceProcAddr(d,"vkCreateShaderModule"));
    assert(!vkGetDeviceProcAddr(d,"vkNonexistentDoomTest"));
    vkDestroyDevice(d,nullptr);vkDestroyInstance(inst,nullptr);
    puts("PASS");
}
