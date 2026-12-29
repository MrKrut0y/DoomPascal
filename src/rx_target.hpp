#pragma once
namespace rx_target {
constexpr uint32_t discard[]={
#include "../build/discard.inc"
};
inline void bump(rtstats::LabWord index){
    if(auto p=rtstats::counters())InterlockedIncrement64(p+rtstats::labOffset+index);
}
enum Role { other, vertex, fragment };
constexpr Role role(uint32_t hash,size_t bytes){
#ifdef RX_LAB_LOCAL_PROBE
    if(hash==0x6261a817 && bytes==308)return vertex;
    if(hash==0xdceed8a2 && bytes==320)return fragment;
#endif
    if(hash==0xb05bc80f && bytes==76532)return vertex;
    if(hash==0x4633a8cd && bytes==210108)return fragment;
    return other;
}
struct Entry {VkDevice device; VkShaderModule module; Role stage;};
inline Entry modules[128]{};
inline SRWLOCK lock=SRWLOCK_INIT;
inline void forget(VkDevice d,VkShaderModule m=VK_NULL_HANDLE){
    AcquireSRWLockExclusive(&lock);
    for(auto& e:modules)if(e.device==d && (!m || e.module==m))e={};
    ReleaseSRWLockExclusive(&lock);
}
inline void remember(VkDevice d,VkShaderModule m,uint32_t hash,size_t size){
    auto stage=role(hash,size);
    if(stage==other || !m)return;
    AcquireSRWLockExclusive(&lock);
    for(auto& e:modules)if(!e.device){e={d,m,stage};break;}
    ReleaseSRWLockExclusive(&lock);
}
inline bool pair(VkDevice d,const VkPipelineShaderStageCreateInfo* s){
    if(s[0].stage!=VK_SHADER_STAGE_VERTEX_BIT || s[1].stage!=VK_SHADER_STAGE_FRAGMENT_BIT)return false;
    bool v=false,f=false;
    AcquireSRWLockShared(&lock);
    for(auto& e:modules)if(e.device==d){
        v|=e.stage==vertex && e.module==s[0].module;
        f|=e.stage==fragment && e.module==s[1].module;
    }
    ReleaseSRWLockShared(&lock);
    return v && f;
}
inline bool matches(const VkGraphicsPipelineCreateInfo& ci){
    if(ci.flags || ci.renderPass || ci.subpass || !ci.pNext ||
       static_cast<const VkBaseInStructure*>(ci.pNext)->sType!=VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO)return false;
    auto rs=ci.pRasterizationState;
    if(!rs || rs->polygonMode!=VK_POLYGON_MODE_FILL || rs->cullMode!=VK_CULL_MODE_BACK_BIT ||
       rs->frontFace!=VK_FRONT_FACE_CLOCKWISE || rs->rasterizerDiscardEnable)return false;
    for(unsigned k=0;k<2;k++){
        auto& s=ci.pStages[k];
        if(s.flags || !s.pName || strcmp(s.pName,"main") ||
           (s.pSpecializationInfo && (s.pSpecializationInfo->mapEntryCount || s.pSpecializationInfo->dataSize)))return false;
    }
    return true;
}
inline VkResult create(graphics_trace::Call& call,VkDevice d,VkPipelineCache c,uint32_t n,
                       const VkGraphicsPipelineCreateInfo* i,const VkAllocationCallbacks* a,VkPipeline* o){
    auto original=[&](){call.enter();return vkCreateGraphicsPipelines(d,c,n,i,a,o);};
    if(!call.id || n!=1 || i->stageCount!=2 || !pair(d,i->pStages))return original();
    bump(rtstats::pairSeen);
    auto mark=[&](const char* name){record("gfx target id=%llu action=%s",call.id,name);};
    if(c || !matches(*i)){mark("different_state");return original();}
    bump(rtstats::eligible);
    auto copy=*i;
    VkPipelineShaderStageCreateInfo stages[]={i->pStages[0],i->pStages[1]};
    VkShaderModule temp=VK_NULL_HANDLE;
    auto mode=rtstats::labMode();
    if(mode==1){
        copy.flags|=VK_PIPELINE_CREATE_DISABLE_OPTIMIZATION_BIT;
        bump(rtstats::applied);
        mark("no_opt");
    }else if(mode==2){
        mark("preparing_fragment");
        VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        info.codeSize=sizeof(discard);info.pCode=discard;
        if(vkCreateShaderModule(d,&info,a,&temp)==VK_SUCCESS){
            stages[1].module=temp;
            copy.pStages=stages;
            bump(rtstats::applied);
            mark("discard");
        }else{
            temp=VK_NULL_HANDLE;
            bump(rtstats::failedTemp);
            mark("original_after_failure");
        }
    }else mark("control");
    call.enter();
    bump(rtstats::entered);
    auto r=vkCreateGraphicsPipelines(d,c,n,&copy,a,o);
    bump(rtstats::returned);
    if(r!=VK_SUCCESS)bump(rtstats::failedPipeline);
    if(temp)vkDestroyShaderModule(d,temp,a);
    return r;
}
}
