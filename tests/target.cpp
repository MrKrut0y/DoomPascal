#define LIVE 1
#define PORTABLE 1
#define CAPTURE 1
#define LAUNCHER_TEST 1
#define PIPELINE_TEST 1
#define MESH_CHECK 1
#define AMD_RASTER 1

#include "../src/proxy.cpp"
#include "fake_pipeline_cache.hpp"
#include <cassert>
#include <thread>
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
VkResult VKAPI_CALL vkCreateGraphicsPipelines(VkDevice,VkPipelineCache cache,uint32_t n,const VkGraphicsPipelineCreateInfo* i,const VkAllocationCallbacks*,VkPipeline*){
    unsigned mode=rtstats::labMode();
    assert(n==1 && i->pStages[0].module==v);
    assert(i->flags==0);
    assert(cache==fakeCache);
    assert(i->pStages[1].module==f);
    calls++;
    return calls==1 ? VK_ERROR_DEVICE_LOST : VK_SUCCESS;
}
}
int main(){
    using namespace rx_target;
    startup_watch::begin();
    EXCEPTION_RECORD event{};
    EXCEPTION_POINTERS info{&event,nullptr};
    event.ExceptionCode=EXCEPTION_BREAKPOINT;
    assert(startup_watch::observe(&info)==EXCEPTION_CONTINUE_SEARCH);
    event.ExceptionCode=EXCEPTION_ACCESS_VIOLATION;
    event.NumberParameters=2;event.ExceptionInformation[0]=1;
    assert(startup_watch::observe(&info)==EXCEPTION_CONTINUE_SEARCH);
    Sleep(2);
    event.ExceptionInformation[0]=8;
    event.ExceptionInformation[1]=0;
    CONTEXT ctx{};
    info.ContextRecord=&ctx;
    LONG64 disp=0;
    ctx.Rsp=8;
    assert(!startup_watch::returnHint(&ctx,disp));
    uintptr_t slot=reinterpret_cast<uintptr_t>(&main);
    ctx.Rsp=reinterpret_cast<uintptr_t>(&slot);
    assert(startup_watch::returnHint(&ctx,disp)==1 && disp>0);
    SetLastError(123);
    // Start past the old text-log limit. Neither saturation of the reserved
    // log budget nor activity on another thread may erase this lane.
    startup_watch::next=startup_trace::limit;
    startup_trace::important=startup_trace::reserve;
    for(int i=0;i<120000;i++){
        startup_trace::Call c("vkResetFences",lab6::api_vkResetFences);
        c.finish("vkResetFences",VK_SUCCESS);
    }
    startup_trace::Call idle("vkDeviceWaitIdle",lab6::api_vkDeviceWaitIdle);
    idle.finish("vkDeviceWaitIdle",VK_SUCCESS);
    for(unsigned n=0;n<10;++n){
        startup_trace::Call value("vkGetBufferDeviceAddress",lab6::api_vkGetBufferDeviceAddress);
        value.finish("vkGetBufferDeviceAddress",VK_SUCCESS);
        startup_trace::Call idle2("vkDeviceWaitIdle",lab6::api_vkDeviceWaitIdle);
        idle2.finish("vkDeviceWaitIdle",VK_SUCCESS);
    }
    std::thread worker([]{
        for(int i=0;i<3000;i++){
            startup_trace::Call c("vkCreateImage",lab6::api_vkCreateImage);
            c.finish("vkCreateImage",VK_SUCCESS);
        }
    });
    worker.join();
    auto available=reinterpret_cast<PFN_vkVoidFunction>(vkCreateDevice);
    for(int k=0;k<3200;++k)
        assert(lab6::lookup("vkTestAvailable",true,available,available,startup_watch::next)==available);
    assert(lab6::lookup("vkTestAvailable",true,available,available,startup_watch::next)==available);
    assert(!lab6::lookup("vkTestHidden",false,available,nullptr,startup_watch::next));
    assert(!lab6::lookup("vkInvalid/path",true,nullptr,nullptr,startup_watch::next));
    assert(lab6::lookup("vkTestBridge",true,nullptr,available,startup_watch::next)==available);
    startup_trace::Call pending("vkResetCommandPool",lab6::api_vkResetCommandPool);
    SetLastError(123);
    assert(startup_watch::observe(&info)==EXCEPTION_CONTINUE_SEARCH);
    assert(GetLastError()==123);
    pending.finish("vkResetCommandPool",VK_SUCCESS);
    startup_trace::Call later("vkAcquireNextImageKHR",lab6::api_vkAcquireNextImageKHR);
    later.finish("vkAcquireNextImageKHR",VK_SUCCESS);
    startup_watch::finish();
    assert(startup_watch::observe(&info)==EXCEPTION_CONTINUE_SEARCH);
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
    rs.frontFace=VK_FRONT_FACE_COUNTER_CLOCKWISE;assert(matches(ci));
    rs.cullMode=VK_CULL_MODE_NONE;assert(matches(ci));
    rs.rasterizerDiscardEnable=VK_TRUE;assert(!matches(ci));rs.rasterizerDiscardEnable=VK_FALSE;
    s[1].pName="other";assert(!matches(ci));s[1].pName="main";
    VkPipeline out{};
    auto run=[&](){return trace_vkCreateGraphicsPipelines(d,VK_NULL_HANDLE,1,&ci,nullptr,&out);};
    assert(run()==VK_ERROR_DEVICE_LOST);
    assert(destroyed==0);
    fail=true;assert(run()==VK_SUCCESS);
    assert(!ci.flags && ci.pStages==s && s[1].module==f);
    trace_vkDestroyShaderModule(d,f,nullptr);
    assert(!pair(d,s));assert(run()==VK_SUCCESS);
    remember(d,f,0x4633a8cd,210108);assert(pair(d,s));forget(d);assert(!pair(d,s));
    struct Key {uint32_t vhash,bytes,fhash,size;};
    for(auto k:{Key{0x8c3b884c,113348,0x98f131a8,13792},Key{0x866dd28a,94464,0x98cd0d1d,608260},
                Key{0x30eae1fa,80272,0xbaf273dd,211780},Key{0xdb32f829,68512,0x1958aa11,44084},
                Key{0x9415039a,320,0x30065163,320},Key{0xbc3db760,320,0x0fe4dd0a,320},
                Key{0xd30680e7,320,0x6238148b,320}}){
        remember(d,v,k.vhash,k.bytes);remember(d,f,0x4633a8cd,210108);
        assert(!pair(d,s));forget(d,f);remember(d,f,k.fhash,k.size);
        assert(pair(d,s));forget(d);
    }
    remember(d,v,0x9415039a,320);remember(d,f,0x30065163,320,true);
    assert(!pair(d,s));forget(d);
    assert(calls==3 && destroyed==0 && cachesMade==1);
}