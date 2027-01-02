#pragma once
#include <vulkan/vulkan_core.h>
#include <cstring>
#include <vector>

namespace compat {
struct Info {
    VkPhysicalDeviceProperties props{};
    bool queried=false, pipeline=false, accel=false, deferred=false, address=false;
    bool query=false, fp16=false, mesh=false, swap=false, pipelineLibrary=false, memoryBudget=false, shadingRate=false;
    const char* status() const {
        if(!queried)return "probe_failed";
        const bool nvidia=props.vendorID==0x10de;
        if(!nvidia && props.vendorID!=0x1002 && props.vendorID!=0x8086)return "unsupported_vendor";
        const bool integrated=!nvidia && props.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
        if(props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU && !integrated)return "not_discrete";
        if(props.apiVersion<VK_API_VERSION_1_2)return "need_vulkan_1_2";
        if(!pipeline && !query){
            if(props.apiVersion<VK_API_VERSION_1_3)return "need_vulkan_1_3";
            if(!address)return "need_buffer_device_address";
            if(!swap)return "need_swapchain";
            return "rt_off";
        }
        if(!pipeline)return "need_ray_tracing_pipeline";
        if(!accel)return "need_acceleration_structure";
        if(!deferred)return "need_deferred_host_operations";
        if(!address)return "need_buffer_device_address";
        if(!swap)return "need_swapchain";
        if(query)return fp16?"rt_performance":"need_native_fp16";
        if(!nvidia)return "need_ray_query";
        return "candidate";
    }
    bool raster() const {return !std::strcmp(status(),"rt_off");}
    bool native() const {return !std::strcmp(status(),"rt_performance");}
    bool nativeOff() const {return native() && props.apiVersion>=VK_API_VERSION_1_3;}
    // Windows RX 5000. The native path forwards pipeline_library to the driver.
    bool polarisOff() const {
        if(props.vendorID!=0x1002 || props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ||
           (props.deviceID!=0x67df && props.deviceID!=0x6fdf) || !raster())return false;
        char name[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE]{};
        for(size_t i=0;i+1<sizeof(name) && props.deviceName[i];++i){
            char c=props.deviceName[i];
            name[i]=(c>='a' && c<='z')?char(c-'a'+'A'):c;
        }
        if(std::strstr(name," PRO ") || std::strstr(name,"TDC-"))return false;
        auto rx=std::strstr(name,"RX");
        if(!rx)return false;
        rx+=2;
        while(*rx==' ')++rx;
        for(auto model:{"470","480","570","580"}){
            if(!std::strncmp(rx,model,3) && (rx[3]==0 || rx[3]==' ' || rx[3]=='/'))return true;
        }
        return false;
    }
    bool rx5000Off() const {
        if(props.vendorID!=0x1002 || props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ||
           !fp16 || !pipelineLibrary || !raster())return false;
        switch(props.deviceID){
        case 0x731e: case 0x731f: // RX 5600 / 5700, including mobile and OEM
        case 0x7340:             // RX 5300 / 5500
            break;
        default:return false;
        }
        // Some PCI IDs are shared with Radeon Pro or TDC boards.
        char name[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE]{};
        for(size_t i=0;i+1<sizeof(name) && props.deviceName[i];++i){
            const char c=props.deviceName[i];
            name[i]=(c>='a' && c<='z')?char(c-'a'+'A'):c;
        }
        return !std::strstr(name," PRO ") && !std::strstr(name,"TDC-");
    }
    bool pascalOff() const {return eligible() && props.apiVersion>=VK_API_VERSION_1_3;}
    bool eligible() const {return !std::strcmp(status(),"candidate");}
};

// Only call original loader functions here, never the extension wrappers.
struct Probe {
    void (*stage)(const char*);
    VkResult result=VK_SUCCESS;
    const char* error=nullptr;
};
inline Info inspect(VkPhysicalDevice gpu,PFN_vkGetPhysicalDeviceProperties properties,
                    PFN_vkEnumerateDeviceExtensionProperties extensions,
                    PFN_vkGetPhysicalDeviceFeatures2 features,Probe* probe=nullptr) noexcept {
    Info i{};
    try {
        if(probe)probe->stage("vkGetPhysicalDeviceProperties");
        properties(gpu,&i.props);
        if(i.props.apiVersion<VK_API_VERSION_1_2){i.queried=true;return i;}
        uint32_t n=0;
        if(probe)probe->stage("vkEnumerateDeviceExtensionProperties");
        auto r=extensions(gpu,nullptr,&n,nullptr);
        if(r!=VK_SUCCESS || n>65536){
            if(probe){probe->result=r;probe->error=r!=VK_SUCCESS?"extension_count":"extension_limit";}
            return i;
        }
        std::vector<VkExtensionProperties> list(n+1);
        r=extensions(gpu,nullptr,&n,list.data());
        if(r!=VK_SUCCESS || n>list.size()){
            if(probe){probe->result=r;probe->error="extension_list";}
            return i;
        }
        auto has=[&](const char* name){
            for(uint32_t k=0;k<n;k++)if(!std::strcmp(list[k].extensionName,name))return true;
            return false;
        };
        i.deferred=has("VK_KHR_deferred_host_operations");
        i.swap=has("VK_KHR_swapchain");
        i.memoryBudget=has("VK_EXT_memory_budget");
        i.pipelineLibrary=has("VK_KHR_pipeline_library");
        i.shadingRate=has("VK_KHR_fragment_shading_rate");
        VkPhysicalDeviceFeatures2 f{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
        VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
        VkPhysicalDeviceRayTracingPipelineFeaturesKHR rt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR};
        VkPhysicalDeviceAccelerationStructureFeaturesKHR as{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR};
        VkPhysicalDeviceRayQueryFeaturesKHR rq{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR};
        VkPhysicalDeviceMeshShaderFeaturesNV mesh{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MESH_SHADER_FEATURES_NV};
        auto append=[&](auto &node){node.pNext=f.pNext;f.pNext=&node;};
        append(v);
        if(has("VK_KHR_ray_tracing_pipeline"))append(rt);
        if(has("VK_KHR_acceleration_structure"))append(as);
        if(has("VK_KHR_ray_query"))append(rq);
        if(has("VK_NV_mesh_shader"))append(mesh);
        if(probe)probe->stage("vkGetPhysicalDeviceFeatures2");
        features(gpu,&f);
        i.pipeline=rt.rayTracingPipeline;
        i.accel=as.accelerationStructure;
        i.address=v.bufferDeviceAddress;
        i.fp16=v.shaderFloat16;
        i.query=rq.rayQuery;
        i.mesh=mesh.meshShader;
        i.queried=true;
    }catch(...){i.queried=false;if(probe)probe->error="inspect_exception";}
    return i;
}
}
