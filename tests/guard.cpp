#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#include "../src/proxy.cpp"
#include <cassert>
// No invalid Vulkan arguments are submitted to the driver.
int main(){
    assert(capture());
    VkPipelineShaderStageCreateInfo s{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};
    s.pName="main";s.stage=VK_SHADER_STAGE_RAYGEN_BIT_KHR;
    assert(!stageInfo(s));
    uint32_t unsupported[]={0x07230203,0x10600,0,10,0,0x20011,4472};
    VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    info.pCode=unsupported;info.codeSize=sizeof(unsupported);
    s.pNext=&info;
    assert(!stageInfo(s));
    rejectedModule=true;
    VkPipeline output[2]={(VkPipeline)1,(VkPipeline)2};
    assert(stopPipelines(2,output));
    assert(!output[0]&&!output[1]);
    puts("PASS null stage, inline query, rejected batch");
}
