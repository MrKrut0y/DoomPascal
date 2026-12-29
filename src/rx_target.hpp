#pragma once
namespace rx_target {
constexpr uint32_t discard[]={
#include "../build/discard.inc"
};
inline void bump(rtstats::LabWord index){
    if(auto p=rtstats::counters())InterlockedIncrement64(p+rtstats::labOffset+index);
}
enum Role { other, vertex, fragment, v2,f2,v3,f3,v4,f4,v5,f5,v6,f6,v7,f7,v8,f8 };
constexpr Role role(uint32_t hash,size_t bytes){
#ifdef RX_LAB_LOCAL_PROBE
    if(hash==0x6261a817 && bytes==308)return vertex;
    if(hash==0xdceed8a2 && bytes==320)return fragment;
#endif
    if(hash==0xb05bc80f && bytes==76532)return vertex;
    if(hash==0x4633a8cd && bytes==210108)return fragment;
    if(hash==0x8c3b884c && bytes==113348)return v2;
    if(hash==0x98f131a8 && bytes==13792)return f2;
    if(hash==0x866dd28a && bytes==94464)return v3;
    if(hash==0x98cd0d1d && bytes==608260)return f3;
    if(hash==0x30eae1fa && bytes==80272)return v4;
    if(hash==0xbaf273dd && bytes==211780)return f4;
    if(hash==0xdb32f829 && bytes==68512)return v5;
    if(hash==0x1958aa11 && bytes==44084)return f5;
    // Three more complete pairs recur in the Lab 2 JSON reports. They
    // contain both source IDs, but no byte sizes. Require unconverted modules,
    // both stage identities and the same dynamic rendering state.
    if(hash==0x9415039a)return v6;
    if(hash==0x30065163)return f6;
    if(hash==0xbc3db760)return v7;
    if(hash==0x0fe4dd0a)return f7;
    if(hash==0xd30680e7)return v8;
    if(hash==0x6238148b)return f8;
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
inline void remember(VkDevice d,VkShaderModule m,uint32_t hash,size_t size,bool converted=false){
    auto stage=role(hash,size);
    if(stage==other || !m || (converted && stage>=v6))return;
    AcquireSRWLockExclusive(&lock);
    for(auto& e:modules)if(!e.device){e={d,m,stage};break;}
    ReleaseSRWLockExclusive(&lock);
}
inline bool pair(VkDevice d,const VkPipelineShaderStageCreateInfo* s){
    if(s[0].stage!=VK_SHADER_STAGE_VERTEX_BIT || s[1].stage!=VK_SHADER_STAGE_FRAGMENT_BIT)return false;
    Role v=other,f=other;
    AcquireSRWLockShared(&lock);
    for(auto& e:modules)if(e.device==d){
        if(e.module==s[0].module)v=e.stage;
        if(e.module==s[1].module)f=e.stage;
    }
    ReleaseSRWLockShared(&lock);
    return (v==vertex && f==fragment) || (v==v2 && f==f2) || (v==v3 && f==f3) ||
           (v==v4 && f==f4) || (v==v5 && f==f5) || (v==v6 && f==f6) ||
           (v==v7 && f==f7) || (v==v8 && f==f8);
}
inline bool matches(const VkGraphicsPipelineCreateInfo& ci){
    if(ci.flags || ci.renderPass || ci.subpass || !ci.pNext ||
       static_cast<const VkBaseInStructure*>(ci.pNext)->sType!=VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO)return false;
    auto rs=ci.pRasterizationState;
    if(!rs || rs->polygonMode!=VK_POLYGON_MODE_FILL || rs->rasterizerDiscardEnable)return false;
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
    if(!call.id || n!=1 || i->stageCount!=2 || !i->pStages ||
       i->pStages[0].stage!=VK_SHADER_STAGE_VERTEX_BIT || i->pStages[1].stage!=VK_SHADER_STAGE_FRAGMENT_BIT)return original();
    const bool known=pair(d,i->pStages);
    auto mode=rtstats::labMode();
    if(known)bump(rtstats::pairSeen);
    else if(mode!=1)return original();
    if(auto p=rtstats::counters();p && p[rtstats::present])return original();
    auto mark=[&](const char* name){record("gfx target id=%llu action=%s",call.id,name);};
    if(c || !matches(*i)){mark("different_state");return original();}
    bump(rtstats::eligible);
    auto copy=*i;
    VkPipelineShaderStageCreateInfo stages[]={i->pStages[0],i->pStages[1]};
    VkShaderModule temp=VK_NULL_HANDLE;
    if(mode==1){
        copy.flags|=VK_PIPELINE_CREATE_DISABLE_OPTIMIZATION_BIT;
        bump(rtstats::applied);
        mark(known?"no_opt":"no_opt_extra");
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
