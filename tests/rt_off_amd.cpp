// Issue #11. Build like rt_off_micromap.cpp, with and without -DNATIVE_OFF=1.
// Optional live check on a Vulkan 1.3 Radeon: place amd.dll beside the test
// DOOMTheDarkAges.exe and pass --live +r_allowRayTracingOnOlderGPUs 1.
#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1
#include "../src/proxy.cpp"
#include <cassert>

static const char* const rx470[]={
    "VK_KHR_swapchain","VK_AMD_shader_trinary_minmax","VK_AMD_gcn_shader",
    "VK_AMD_shader_explicit_vertex_parameter","VK_EXT_shader_subgroup_ballot",
    "VK_EXT_memory_budget","VK_EXT_subgroup_size_control","VK_EXT_calibrated_timestamps",
    "VK_EXT_hdr_metadata","VK_AMD_memory_overallocation_behavior",
    "VK_EXT_full_screen_exclusive","VK_KHR_get_memory_requirements2"
};
struct Request {
    VkDeviceMemoryOverallocationCreateInfoAMD policy{VK_STRUCTURE_TYPE_DEVICE_MEMORY_OVERALLOCATION_CREATE_INFO_AMD};
    VkPhysicalDeviceVulkan13Features c{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,&policy};
    VkPhysicalDeviceVulkan12Features b{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,&c};
    VkPhysicalDeviceVulkan11Features a{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES,&b};
    VkPhysicalDeviceFeatures2 f{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&a};
    VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&f};
    Request(){
        ci.enabledExtensionCount=sizeof(rx470)/sizeof(*rx470);
        ci.ppEnabledExtensionNames=rx470;
        b.shaderFloat16=b.shaderInt8=b.runtimeDescriptorArray=b.bufferDeviceAddress=VK_TRUE;
    }
};
static void regression(){
    static_assert(VK_STRUCTURE_TYPE_DEVICE_MEMORY_OVERALLOCATION_CREATE_INFO_AMD==1000189000);
    for(auto policy:{VK_MEMORY_OVERALLOCATION_BEHAVIOR_DEFAULT_AMD,
                     VK_MEMORY_OVERALLOCATION_BEHAVIOR_ALLOWED_AMD,
                     VK_MEMORY_OVERALLOCATION_BEHAVIOR_DISALLOWED_AMD}){
        Request r;
        r.policy.overallocationBehavior=policy;
        auto ci=r.ci;
        lab::Device d;
        assert(d.prepare(ci) && ci.enabledExtensionCount==12);
        for(unsigned i=0;i<12;i++)assert(!strcmp(ci.ppEnabledExtensionNames[i],rx470[i]));
        assert(ci.pNext==&d.f && d.f.pNext==&d.a && d.a.pNext==&d.b && d.b.pNext==&d.c);
        assert(d.c.pNext==&d.overallocation && !d.overallocation.pNext);
        assert(d.overallocation.overallocationBehavior==policy);
        assert(d.b.shaderFloat16==lab::nativeLibrary && d.b.shaderInt8 && d.b.bufferDeviceAddress && d.b.runtimeDescriptorArray);
        assert(r.ci.pNext==&r.f && r.b.shaderFloat16 && r.c.pNext==&r.policy);
    }
    Request r;
    VkPhysicalDeviceAntiLagFeaturesAMD lag{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ANTI_LAG_FEATURES_AMD,nullptr,VK_TRUE};
    VkPhysicalDeviceShaderEarlyAndLateFragmentTestsFeaturesAMD tests{
        VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_EARLY_AND_LATE_FRAGMENT_TESTS_FEATURES_AMD,&lag,VK_TRUE};
    VkPhysicalDeviceCoherentMemoryFeaturesAMD coherent{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COHERENT_MEMORY_FEATURES_AMD,&tests,VK_TRUE};
    VkPhysicalDeviceRayQueryFeaturesKHR ray{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR,&coherent,VK_TRUE};
    r.policy.pNext=&ray;
    auto ci=r.ci;
    lab::Device d;
    assert(d.prepare(ci) && r.policy.pNext==&ray && d.overallocation.pNext==&d.coherent);
    assert(d.coherent.deviceCoherentMemory && d.coherent.pNext==&d.earlyLate);
    assert(d.earlyLate.shaderEarlyAndLateFragmentTests && d.earlyLate.pNext==&d.antiLag);
    assert(d.antiLag.antiLag && !d.antiLag.pNext);
    auto duplicate=r.policy;
    duplicate.pNext=nullptr;
    r.policy.pNext=&duplicate;
    ci=r.ci;
    assert(!lab::Device{}.prepare(ci));
    VkBaseInStructure unknown{VK_STRUCTURE_TYPE_MAX_ENUM,nullptr};
    r.policy.pNext=&unknown;
    ci=r.ci;
    assert(!lab::Device{}.prepare(ci));
    puts("PASS: RX 470 request, all AMD policies, feature chain and rejection checks");
}

static int live(){
    assert(capture());
    auto dll=LoadLibraryExW(L"amd.dll",nullptr,LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    assert(dll);
    auto create=reinterpret_cast<PFN_vkCreateDevice>(GetProcAddress(dll,"vkCreateDevice"));
    auto destroy=reinterpret_cast<PFN_vkDestroyDevice>(GetProcAddress(dll,"vkDestroyDevice"));
    assert(create && destroy);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion=VK_API_VERSION_1_3;
    const char* names[]={"VK_KHR_surface","VK_KHR_win32_surface","VK_KHR_get_surface_capabilities2"};
    VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ic.pApplicationInfo=&app;ic.enabledExtensionCount=3;ic.ppEnabledExtensionNames=names;
    VkInstance instance{};
    assert(vkCreateInstance(&ic,nullptr,&instance)==VK_SUCCESS);
    uint32_t count=16;
    VkPhysicalDevice cards[16]{};
    assert(vkEnumeratePhysicalDevices(instance,&count,cards)==VK_SUCCESS);
    int result=2;
    for(unsigned i=0;i<count;i++){
        auto gpu=cards[i];
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(gpu,&props);
        if(props.vendorID!=0x1002 || props.apiVersion<VK_API_VERSION_1_3)continue;
        printf("Radeon probe: %s driver=%u\n",props.deviceName,props.driverVersion);
        uint32_t n=0;
        assert(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,nullptr)==VK_SUCCESS);
        std::vector<VkExtensionProperties> list(n);
        assert(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,list.data())==VK_SUCCESS);
        bool all=true;
        for(auto name:rx470)if(!has(list.data(),n,name)){printf("Missing %s\n",name);all=false;}
        if(!all)continue;
        Request r;
        r.c.pNext=nullptr;
        vkGetPhysicalDeviceFeatures2(gpu,&r.f);
        if(!r.b.shaderInt8 || !r.b.runtimeDescriptorArray || !r.b.bufferDeviceAddress)continue;
        Request req;
        uint32_t nf=0;
        vkGetPhysicalDeviceQueueFamilyProperties(gpu,&nf,nullptr);
        std::vector<VkQueueFamilyProperties> families(nf);
        vkGetPhysicalDeviceQueueFamilyProperties(gpu,&nf,families.data());
        float priority=1;
        VkDeviceQueueCreateInfo queue{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        while(queue.queueFamilyIndex<nf && !(families[queue.queueFamilyIndex].queueFlags&VK_QUEUE_GRAPHICS_BIT))
            queue.queueFamilyIndex++;
        if(queue.queueFamilyIndex==nf)continue;
        queue.queueCount=1;queue.pQueuePriorities=&priority;
        req.ci.queueCreateInfoCount=1;req.ci.pQueueCreateInfos=&queue;
        VkDevice device{};
        VkResult status=create(gpu,&req.ci,nullptr,&device);
        printf("12/12 extensions supported. Proxy vkCreateDevice result=%d\n",int(status));
        if(status==VK_SUCCESS)destroy(device,nullptr);
        result=status==VK_SUCCESS?0:1;
        break;
    }
    vkDestroyInstance(instance,nullptr);
    return result;
}
int main(int argc,char** argv){
    if(argc>1 && !strcmp(argv[1],"--live"))return live();
    regression();
}
