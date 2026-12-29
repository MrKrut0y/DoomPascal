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
static bool fail=false;
static int destroyed=0, calls=0;
static VkShaderModule v=(VkShaderModule)1,f=(VkShaderModule)2,t=(VkShaderModule)3;
extern "C" {
VkResult VKAPI_CALL vkCreateShaderModule(VkDevice,const VkShaderModuleCreateInfo* info,const VkAllocationCallbacks*,VkShaderModule* out){
    assert(info->codeSize==sizeof(rx_target::discard) && info->pCode==rx_target::discard);
    if(fail)return VK_ERROR_OUT_OF_HOST_MEMORY;
    *out=t;return VK_SUCCESS;
}
void VKAPI_CALL vkDestroyShaderModule(VkDevice,VkShaderModule m,const VkAllocationCallbacks*){
    if(m==t)destroyed++;
}
VkResult VKAPI_CALL vkCreateGraphicsPipelines(VkDevice,VkPipelineCache,uint32_t n,const VkGraphicsPipelineCreateInfo* i,const VkAllocationCallbacks*,VkPipeline*){
    unsigned mode=rtstats::labMode();
    assert(n==1 && i->pStages[0].module==v);
    assert(i->flags==((mode==1 && calls<2)?VK_PIPELINE_CREATE_DISABLE_OPTIMIZATION_BIT:0));
    assert(i->pStages[1].module==((mode==2 && !fail && calls<2)?t:f));
    calls++;
    return calls==1 ? VK_ERROR_DEVICE_LOST : VK_SUCCESS;
}
}
int main(){
    using namespace rx_target;
    static_assert(role(0xb05bc80f,76532)==vertex && role(0x4633a8cd,210108)==fragment);
    static_assert(role(0xb05bc80f,76536)==other && role(0x4633a8ce,210108)==other);
    static_assert(role(0x6261a817,308)==other && role(0xdceed8a2,320)==other);
    VkDevice d=(VkDevice)12;
    VkPipelineShaderStageCreateInfo s[2]{};
    for(auto& x:s){x.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;x.pName="main";}
    s[0].stage=VK_SHADER_STAGE_VERTEX_BIT;s[0].module=v;
    s[1].stage=VK_SHADER_STAGE_FRAGMENT_BIT;s[1].module=f;
    remember(d,v,0xb05bc80f,76532);remember(d,f,0x4633a8cd,210108);
    assert(pair(d,s) && !pair((VkDevice)13,s));
    VkPipelineRenderingCreateInfo ri{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
    VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    rs.frontFace=VK_FRONT_FACE_CLOCKWISE;rs.cullMode=VK_CULL_MODE_BACK_BIT;
    VkGraphicsPipelineCreateInfo ci{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    ci.stageCount=2;ci.pStages=s;ci.pNext=&ri;ci.pRasterizationState=&rs;
    assert(matches(ci));
    s[1].pName="other";assert(!matches(ci));s[1].pName="main";
    VkPipeline out{};
    auto run=[&](){return trace_vkCreateGraphicsPipelines(d,VK_NULL_HANDLE,1,&ci,nullptr,&out);};
    assert(run()==VK_ERROR_DEVICE_LOST);
    assert(destroyed==int(rtstats::labMode()==2));
    fail=true;assert(run()==VK_SUCCESS);
    assert(!ci.flags && ci.pStages==s && s[1].module==f);
    trace_vkDestroyShaderModule(d,f,nullptr);
    assert(!pair(d,s));assert(run()==VK_SUCCESS);
    remember(d,f,0x4633a8cd,210108);assert(pair(d,s));forget(d);assert(!pair(d,s));
    assert(calls==3 && destroyed==int(rtstats::labMode()==2));
}
