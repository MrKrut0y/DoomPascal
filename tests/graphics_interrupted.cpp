// No real device: terminate this test process with a mock Vulkan call in flight.
// A later call on another thread completes first, so the last log line is not
// the call which was interrupted.
#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1
#include "../src/proxy.cpp"
#include "fake_pipeline_cache.hpp"
#include "shaders.inc"
#include <cassert>
#include <thread>

static std::atomic<bool> inside{};
extern "C" {
VKAPI_ATTR VkResult VKAPI_CALL vkCreateShaderModule(VkDevice,const VkShaderModuleCreateInfo*,
        const VkAllocationCallbacks*,VkShaderModule* out){
    *out=(VkShaderModule)42;
    return VK_SUCCESS;
}
VKAPI_ATTR VkResult VKAPI_CALL vkCreateGraphicsPipelines(VkDevice,VkPipelineCache,uint32_t,
        const VkGraphicsPipelineCreateInfo* info,const VkAllocationCallbacks*,VkPipeline*){
    switch(info->subpass){
    case 0:return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    case 1:return VK_PIPELINE_COMPILE_REQUIRED;
    case 2:inside=true;Sleep(INFINITE);break;
    }
    return VK_SUCCESS;
}
}

int main(){
    assert(capture());
    VkDevice d=(VkDevice)1;
    VkPipelineShaderStageCreateInfo stage{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};
    stage.stage=VK_SHADER_STAGE_VERTEX_BIT;stage.pName="main";
    VkGraphicsPipelineCreateInfo ci{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    ci.stageCount=1;ci.pStages=&stage;
    auto create=[&](unsigned subpass){
        auto info=ci;info.subpass=subpass;
        VkPipeline out{};
        return trace_vkCreateGraphicsPipelines(d,VK_NULL_HANDLE,1,&info,nullptr,&out);
    };
    assert(create(0)==VK_ERROR_FEATURE_NOT_PRESENT);
    VkShaderModuleCreateInfo shaderInfo{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    shaderInfo.pCode=vert;shaderInfo.codeSize=sizeof(vert);
    assert(trace_vkCreateShaderModule(d,&shaderInfo,nullptr,&stage.module)==VK_SUCCESS);
    assert(create(0)==VK_ERROR_OUT_OF_DEVICE_MEMORY);
    assert(create(1)==VK_PIPELINE_COMPILE_REQUIRED);
    std::thread blocked([&]{create(2);});
    while(!inside)std::this_thread::yield();
    assert(create(3)==VK_SUCCESS);
    ExitProcess(0);
}
