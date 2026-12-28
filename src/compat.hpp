#pragma once
#include <vulkan/vulkan_core.h>
#include <cstring>
#include <vector>

namespace compat {
struct Info {
    VkPhysicalDeviceProperties props{};
    bool queried=false, pipeline=false, accel=false, deferred=false, address=false;
    bool query=false, fp16=false, mesh=false, swap=false;
    const char* status() const {
        if(!queried)return "probe_failed";
        if(props.vendorID!=0x10de && props.vendorID!=0x1002)return "unsupported_vendor";
        const bool amdIntegrated=props.vendorID==0x1002 && props.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
        if(props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU && !amdIntegrated)return "not_discrete";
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
        if(props.vendorID==0x1002)return "need_ray_query";
        return "candidate";
    }
    bool raster() const {return !std::strcmp(status(),"rt_off");}
    bool native() const {return !std::strcmp(status(),"rt_performance");}
    bool nativeOff() const {return native() && props.apiVersion>=VK_API_VERSION_1_3;}
    bool pascalOff() const {return eligible() && props.apiVersion>=VK_API_VERSION_1_3;}
    bool eligible() const {return !std::strcmp(status(),"candidate");}
};

// Only call original loader functions here, never the extension wrappers.
inline Info inspect(VkPhysicalDevice gpu,PFN_vkGetPhysicalDeviceProperties properties,
                    PFN_vkEnumerateDeviceExtensionProperties extensions,
                    PFN_vkGetPhysicalDeviceFeatures2 features) noexcept {
    Info i{};
    try {
        properties(gpu,&i.props);
        if(i.props.apiVersion<VK_API_VERSION_1_2){i.queried=true;return i;}
        uint32_t n=0;
        if(extensions(gpu,nullptr,&n,nullptr)!=VK_SUCCESS || n>65536)return i;
        std::vector<VkExtensionProperties> list(n+1);
        if(extensions(gpu,nullptr,&n,list.data())!=VK_SUCCESS)return i;
        auto has=[&](const char* name){
            for(uint32_t k=0;k<n;k++)if(!std::strcmp(list[k].extensionName,name))return true;
            return false;
        };
        i.deferred=has("VK_KHR_deferred_host_operations");
        i.swap=has("VK_KHR_swapchain");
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
        features(gpu,&f);
        i.pipeline=rt.rayTracingPipeline;
        i.accel=as.accelerationStructure;
        i.address=v.bufferDeviceAddress;
        i.fp16=v.shaderFloat16;
        i.query=rq.rayQuery;
        i.mesh=mesh.meshShader;
        i.queried=true;
    }catch(...){i.queried=false;}
    return i;
}
}
