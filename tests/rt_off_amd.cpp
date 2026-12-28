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
template<class T> static const T* node(const void* p,VkStructureType tag){
    auto value=static_cast<const T*>(p);
    assert(value && value->sType==tag);
    return value;
}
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
        auto f=node<VkPhysicalDeviceFeatures2>(ci.pNext,r.f.sType);
        auto a=node<VkPhysicalDeviceVulkan11Features>(f->pNext,r.a.sType);
        auto b=node<VkPhysicalDeviceVulkan12Features>(a->pNext,r.b.sType);
        auto c=node<VkPhysicalDeviceVulkan13Features>(b->pNext,r.c.sType);
        auto mem=node<VkDeviceMemoryOverallocationCreateInfoAMD>(c->pNext,r.policy.sType);
        assert(f!=&r.f && b!=&r.b && mem!=&r.policy && !mem->pNext);
        assert(mem->overallocationBehavior==policy);
        assert(b->shaderFloat16==lab::nativeLibrary && b->shaderInt8 && b->bufferDeviceAddress && b->runtimeDescriptorArray);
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
    ci.pNext=&r.policy;
    assert(d.prepare(ci) && r.policy.pNext==&ray);
    auto mem=node<VkDeviceMemoryOverallocationCreateInfoAMD>(ci.pNext,r.policy.sType);
    auto cm=node<VkPhysicalDeviceCoherentMemoryFeaturesAMD>(mem->pNext,coherent.sType);
    auto el=node<VkPhysicalDeviceShaderEarlyAndLateFragmentTestsFeaturesAMD>(cm->pNext,tests.sType);
    auto al=node<VkPhysicalDeviceAntiLagFeaturesAMD>(el->pNext,lag.sType);
    assert(cm->deviceCoherentMemory && el->shaderEarlyAndLateFragmentTests && al->antiLag && !al->pNext);
    auto duplicate=r.policy;
    duplicate.pNext=nullptr;
    r.policy.pNext=&duplicate;
    ci=r.ci;
    assert(!lab::Device{}.prepare(ci));
    VkBaseInStructure unknown{VK_STRUCTURE_TYPE_MAX_ENUM,nullptr};
    r.policy.pNext=&unknown;
    ci=r.ci;
    assert(!lab::Device{}.prepare(ci));
    assert(ci.pNext==r.ci.pNext);
    VkDevicePrivateDataCreateInfo priv{VK_STRUCTURE_TYPE_DEVICE_PRIVATE_DATA_CREATE_INFO,nullptr,2};
    auto more=priv;more.pNext=&priv;
    ci.pNext=&more;
    lab::Device repeated;
    assert(repeated.prepare(ci));
    auto first=node<VkDevicePrivateDataCreateInfo>(ci.pNext,priv.sType);
    assert(node<VkDevicePrivateDataCreateInfo>(first->pNext,priv.sType)->privateDataSlotRequestCount==2);
    priv.pNext=&more;
    ci.pNext=&priv;
    assert(!lab::Device{}.prepare(ci));
    // Preserve non-RT requests on both sides of dropped RT structures, including
    // Vulkan 1.4 and the newer NVIDIA features that were previously unrecognized.
    VkPhysicalDeviceMemoryPriorityFeaturesEXT pri{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PRIORITY_FEATURES_EXT,nullptr,VK_TRUE};
    VkPhysicalDeviceRayTracingMotionBlurFeaturesNV motion{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_MOTION_BLUR_FEATURES_NV,&pri,VK_TRUE};
    VkPhysicalDeviceClusterAccelerationStructureFeaturesNV cluster{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_CLUSTER_ACCELERATION_STRUCTURE_FEATURES_NV,&motion,VK_TRUE};
    VkPhysicalDeviceVulkan14Features v14{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_4_FEATURES,&cluster};
    v14.pushDescriptor=VK_TRUE;
    const char* mixed[]={"VK_NV_ray_tracing_motion_blur","VK_EXT_memory_priority","VK_NV_cluster_acceleration_structure"};
    ci.pNext=&v14;ci.ppEnabledExtensionNames=mixed;ci.enabledExtensionCount=3;
    lab::Device filtered;
    assert(filtered.prepare(ci) && ci.enabledExtensionCount==1 && ci.ppEnabledExtensionNames[0]==mixed[1]);
    auto copied=node<VkPhysicalDeviceVulkan14Features>(ci.pNext,v14.sType);
    assert(copied->pushDescriptor && node<VkPhysicalDeviceMemoryPriorityFeaturesEXT>(copied->pNext,pri.sType)->memoryPriority);
    assert(v14.pNext==&cluster && cluster.pNext==&motion && motion.pNext==&pri);
    // The beta struct is in vk.xml, but unavailable in the pinned non-beta headers.
    VkBaseInStructure beta{VkStructureType(1000307003),nullptr};
    ci.pNext=&beta;
    assert(!lab::Device{}.prepare(ci));
    assert(!strcmp(lab::deviceInfo(beta.sType).name,"VkPhysicalDeviceCudaKernelLaunchFeaturesNV"));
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
        if(result==0){
            // Request one driver-reported flag at a time. Older boards may
            // expose the extension name but not every optional feature.
            auto probe=[&](auto feature,auto field,const char* name,bool needsPriority=false){
                if(!has(list.data(),n,name))return;
                if(needsPriority && !has(list.data(),n,"VK_EXT_memory_priority"))return;
                auto supported=feature;
                VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&supported};
                vkGetPhysicalDeviceFeatures2(gpu,&query);
                feature.*field=supported.*field;
                std::vector<const char*> names(rx470,rx470+12);
                names.push_back(name);
                if(needsPriority)names.push_back("VK_EXT_memory_priority");
                Request extra;
                auto& ci=extra.ci;
                ci.queueCreateInfoCount=1;ci.pQueueCreateInfos=&queue;
                extra.policy.pNext=&feature;
                ci.enabledExtensionCount=uint32_t(names.size());ci.ppEnabledExtensionNames=names.data();
                VkDevice d{};
                auto rc=create(gpu,&ci,nullptr,&d);
                printf("%s flag=%u result=%d\n",name,unsigned(feature.*field),int(rc));
                if(rc==VK_SUCCESS)destroy(d,nullptr);else result=1;
            };
            probe(VkPhysicalDeviceMemoryPriorityFeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PRIORITY_FEATURES_EXT},
                  &VkPhysicalDeviceMemoryPriorityFeaturesEXT::memoryPriority,"VK_EXT_memory_priority");
            probe(VkPhysicalDevicePageableDeviceLocalMemoryFeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PAGEABLE_DEVICE_LOCAL_MEMORY_FEATURES_EXT},
                  &VkPhysicalDevicePageableDeviceLocalMemoryFeaturesEXT::pageableDeviceLocalMemory,"VK_EXT_pageable_device_local_memory",true);
            probe(VkPhysicalDeviceShaderAtomicFloatFeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_ATOMIC_FLOAT_FEATURES_EXT},
                  &VkPhysicalDeviceShaderAtomicFloatFeaturesEXT::shaderBufferFloat32Atomics,"VK_EXT_shader_atomic_float");
            probe(VkPhysicalDeviceCustomBorderColorFeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_CUSTOM_BORDER_COLOR_FEATURES_EXT},
                  &VkPhysicalDeviceCustomBorderColorFeaturesEXT::customBorderColors,"VK_EXT_custom_border_color");
            probe(VkPhysicalDeviceRobustness2FeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ROBUSTNESS_2_FEATURES_EXT},
                  &VkPhysicalDeviceRobustness2FeaturesEXT::robustImageAccess2,"VK_EXT_robustness2");
            probe(VkPhysicalDeviceVertexInputDynamicStateFeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VERTEX_INPUT_DYNAMIC_STATE_FEATURES_EXT},
                  &VkPhysicalDeviceVertexInputDynamicStateFeaturesEXT::vertexInputDynamicState,"VK_EXT_vertex_input_dynamic_state");
            probe(VkPhysicalDeviceExtendedDynamicState3FeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTENDED_DYNAMIC_STATE_3_FEATURES_EXT},
                  &VkPhysicalDeviceExtendedDynamicState3FeaturesEXT::extendedDynamicState3PolygonMode,"VK_EXT_extended_dynamic_state3");
            probe(VkPhysicalDeviceIndexTypeUint8FeaturesEXT{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_INDEX_TYPE_UINT8_FEATURES_EXT},
                  &VkPhysicalDeviceIndexTypeUint8FeaturesEXT::indexTypeUint8,"VK_EXT_index_type_uint8");
        }
        break;
    }
    vkDestroyInstance(instance,nullptr);
    return result;
}
int main(int argc,char** argv){
    if(argc>1 && !strcmp(argv[1],"--live"))return live();
    regression();
}
