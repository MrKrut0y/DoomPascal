#include "../src/compat.hpp"
#include <cassert>
#include <cstdio>
static uint32_t device=0x1b06,vendor=0x10de;
static bool pipeline=true,accel=true,bda=true,native=false,fail=false;
static bool fp16=false,discrete=true;
static uint32_t api=VK_API_VERSION_1_3;
static const char *skip="";
static void VKAPI_CALL props(VkPhysicalDevice,VkPhysicalDeviceProperties* p){
    p->apiVersion=api;
    p->deviceType=discrete?VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU:VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    p->deviceID=device;p->vendorID=vendor;
}
static VkResult VKAPI_CALL extensions(VkPhysicalDevice,const char*,uint32_t *n,VkExtensionProperties *out){
    if(fail)return VK_ERROR_INITIALIZATION_FAILED;
    uint32_t written=0;
    for(auto name:{"VK_KHR_acceleration_structure","VK_KHR_ray_tracing_pipeline",
        "VK_KHR_swapchain","VK_KHR_deferred_host_operations","VK_KHR_ray_query","VK_KHR_pipeline_library"}){
        if(!std::strcmp(name,skip))continue;
        if(out){assert(written<*n);std::strcpy(out[written].extensionName,name);}
        ++written;
    }
    *n=written;return VK_SUCCESS;
}
static void VKAPI_CALL features(VkPhysicalDevice,VkPhysicalDeviceFeatures2 *p){
    for(auto n=(VkBaseOutStructure*)p->pNext;n;n=n->pNext){
        switch(n->sType){
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES:
            ((VkPhysicalDeviceVulkan12Features*)n)->bufferDeviceAddress=bda;
            ((VkPhysicalDeviceVulkan12Features*)n)->shaderFloat16=fp16;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR:
            ((VkPhysicalDeviceAccelerationStructureFeaturesKHR*)n)->accelerationStructure=accel;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR:
            ((VkPhysicalDeviceRayTracingPipelineFeaturesKHR*)n)->rayTracingPipeline=pipeline;break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR:
            ((VkPhysicalDeviceRayQueryFeaturesKHR*)n)->rayQuery=native;break;
        default:assert(false);
        }
    }
}
int main(){
    auto check=[](){return compat::inspect(VK_NULL_HANDLE,props,extensions,features);};
    for(auto id:{0x1b06,0x1b80,0x1b81,0x1c03,0x2184,0xeeee}){
        device=id;assert(check().eligible());
    }
    vendor=0x1002;assert(!check().eligible());vendor=0x10de;
    for(auto flag:{&pipeline,&accel,&bda}){
        *flag=false;assert(!check().eligible());*flag=true;
    }
    native=true;assert(!check().eligible() && !check().native());
    fp16=true;
    for(auto id:{0x10de,0x1002,0x8086}){
        vendor=id;
        assert(check().native() && check().nativeOff() && !check().eligible());
        api=VK_API_VERSION_1_2;assert(check().native() && !check().nativeOff());api=VK_API_VERSION_1_3;
        pipeline=false;assert(!check().native());pipeline=true;
        accel=false;assert(!check().native());accel=true;
        native=false;assert(!check().native());native=true;
    }
    vendor=0x1234;assert(!check().native());
    vendor=0x10de;native=false;fp16=false;
    for(auto name:{"VK_KHR_ray_tracing_pipeline","VK_KHR_acceleration_structure",
                   "VK_KHR_swapchain","VK_KHR_deferred_host_operations"}){
        skip=name;assert(!check().eligible());
    }
    skip="VK_KHR_ray_query";assert(check().eligible());
    fail=true;assert(!check().eligible());
    vendor=0x1002;pipeline=accel=native=fail=false;skip="";
    for(auto id:{0x731e,0x731f,0x7340}){
        device=id;fp16=false;
        assert(check().raster() && !check().rx5000Off());
        fp16=true;
        assert(check().rx5000Off() && !check().native() && !check().nativeOff());
        skip="VK_KHR_pipeline_library";assert(check().raster() && !check().rx5000Off());skip="";
        discrete=false;assert(!check().rx5000Off());discrete=true;
        vendor=0x10de;assert(!check().rx5000Off());vendor=0x1002;
        api=VK_API_VERSION_1_2;assert(!check().rx5000Off());api=VK_API_VERSION_1_3;
        bda=false;assert(!check().rx5000Off());bda=true;
        fail=true;assert(!check().rx5000Off());fail=false;
    }
    auto shared=check();
    for(auto id:{0x67df,0x6fdf}){
        auto polaris=shared;
        polaris.props.deviceID=id;
        for(auto name:{"Radeon RX 470 Graphics","RX480","AMD Radeon RX 570 Series","Radeon RX 580"}){
            std::strcpy(polaris.props.deviceName,name);
            assert(polaris.polarisOff());
        }
        for(auto name:{"AMD Radeon Pro RX 580","RX 5800","Radeon RX 590","TDC-150"}){
            std::strcpy(polaris.props.deviceName,name);
            assert(!polaris.polarisOff());
        }
    }
    std::strcpy(shared.props.deviceName,"AMD Radeon Pro 5500M");assert(!shared.rx5000Off());
    std::strcpy(shared.props.deviceName,"AMD Radeon RX 5500M");assert(shared.rx5000Off());
    shared.props.deviceID=0x731e;
    std::strcpy(shared.props.deviceName,"AMD TDC-150");assert(!shared.rx5000Off());
    for(auto id:{0x67df,0x687f,0x7360,0x7341,0x15e7,0x73df}){
        device=id;assert(!check().rx5000Off());
    }
    fp16=false;
    for(auto id:{0x67df,0x687f,0x731f,0x7340,0x66af}){
        device=id;
        assert(check().raster() && !check().eligible() && !check().native());
        bda=false;assert(!check().raster());bda=true;
        pipeline=true;assert(!check().raster());pipeline=false;
        skip="VK_KHR_swapchain";assert(!check().raster());skip="";
        native=true;assert(!check().raster());native=false;
        vendor=0x10de;assert(check().raster());vendor=0x1002;
    }
    // Ryzen 5 5625U and Radeon 780M reports, respectively.
    device=0x15e7;discrete=false;fp16=true;
    assert(check().raster() && !check().native());
    bda=false;assert(!check().raster());bda=true;
    skip="VK_KHR_swapchain";assert(!check().raster());skip="";
    api=VK_API_VERSION_1_2;assert(!check().raster());api=VK_API_VERSION_1_3;
    vendor=0x10de;assert(!check().raster());vendor=0x1002;
    device=0x15bf;pipeline=accel=native=true;
    assert(check().native() && check().nativeOff());
    fp16=false;assert(!check().native());fp16=true;
    auto other=check();
    for(auto kind:{VK_PHYSICAL_DEVICE_TYPE_CPU,VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU,VK_PHYSICAL_DEVICE_TYPE_OTHER}){
        other.props.deviceType=kind;assert(!other.native() && !other.raster());
    }
    vendor=0x8086;
    for(auto id:{0x56a0,0x7d55,0x9a49,0x3e92}){
        device=id;discrete=id==0x56a0;
        pipeline=accel=native=fp16=true;
        assert(check().native() && check().nativeOff() && !check().eligible());
        fp16=false;assert(!check().native());fp16=true;
        native=false;assert(!check().eligible() && !check().raster());
        pipeline=accel=false;
        for(bool half:{false,true}){
            fp16=half;
            assert(check().raster() && !check().rx5000Off() && !check().nativeOff());
            api=VK_API_VERSION_1_2;assert(!check().raster());api=VK_API_VERSION_1_3;
            bda=false;assert(!check().raster());bda=true;
            skip="VK_KHR_swapchain";assert(!check().raster());skip="";
        }
    }
    fail=true;
    compat::Probe probe{[](const char*){}};
    assert(!compat::inspect(VK_NULL_HANDLE,props,extensions,features,&probe).queried);
    assert(probe.result==VK_ERROR_INITIALIZATION_FAILED && !std::strcmp(probe.error,"extension_count"));
    fail=false;discrete=true;pipeline=accel=native=fp16=false;
    vendor=0x1234;assert(!check().raster());
    vendor=0x10de;device=0x1c82;assert(check().raster());
    api=VK_API_VERSION_1_2;assert(!check().raster());api=VK_API_VERSION_1_3;
    accel=true;assert(check().raster());
    pipeline=true;device=0x1b06;assert(check().eligible() && check().pascalOff() && !check().raster());
    api=VK_API_VERSION_1_2;assert(check().eligible() && !check().pascalOff());api=VK_API_VERSION_1_3;
    puts("PASS simulated adapter IDs, feature flags, missing extensions and probe failure");
}
