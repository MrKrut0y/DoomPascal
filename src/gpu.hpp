#pragma once
#include <unordered_map>

// Private timestamp pools for primary, non-simultaneous command buffers.
// All added work is opt-in. Never submit a profiling command buffer or wait
// for a result. Read the old recording only when the app recycles it.
namespace rtstats::gpu {
constexpr unsigned capacity=256;
constexpr unsigned stride=13;
struct Slot {
    VkCommandPool owner{};
    VkQueryPool pool{};
    uint32_t used=0;
    Kind kinds[capacity]{};
    uint16_t shader[capacity]{},current=0;
    uint32_t phase=0;
    bool selected=false, submitted=false, open=false;
};
struct Lock {
    inline static SRWLOCK lock=SRWLOCK_INIT;
    bool write;
    explicit Lock(bool w):write(w){if(w)AcquireSRWLockExclusive(&lock);else AcquireSRWLockShared(&lock);}
    ~Lock(){if(write)ReleaseSRWLockExclusive(&lock);else ReleaseSRWLockShared(&lock);}
    Lock(const Lock&)=delete;
};
inline std::unordered_map<VkCommandPool,bool> allowed;
inline std::unordered_map<VkCommandBuffer,Slot> slots;
inline std::unordered_map<VkShaderModule,uint16_t> modules;
inline std::unordered_map<VkPipeline,uint16_t> pipelines;
inline std::unordered_map<uint64_t,uint16_t> identities;
inline double nsPerTick=0;
inline size_t poolCount=0;
inline bool enabled(){
    auto p=counters();
    return p && p[count+3]==4 && p[count+1]==1;
}
inline volatile LONG64* row(unsigned i){return counters()+count+4+i*shaderWords;}
// Short local ID of the original module. Different specializations of the
// same SPIR-V are grouped together. No shader bytes or handles leave the process.
inline uint64_t identity(const VkShaderModuleCreateInfo* ci){
    uint64_t tag=14695981039346656037ull;
    for(size_t i=0;i<ci->codeSize/4;++i)tag=(tag^ci->pCode[i])*1099511628211ull;
    return tag;
}
inline void module(VkDevice d,VkShaderModule mod,uint64_t tag,bool translated){
    if(!enabled() || d!=display::logical.load())return;
    Lock lock(true);
    try{
        auto& id=identities[tag];
        if(!id && identities.size()<shaderRows){
            id=uint16_t(identities.size());
            row(id)[0]=LONG64(tag);
            row(id)[1]=translated;
        }
        modules[mod]=id;
    }catch(...){add(gpuSkipped);}
}
inline void createdPipelines(VkDevice d,uint32_t n,const VkComputePipelineCreateInfo* info,const VkPipeline* out){
    if(!enabled() || d!=display::logical.load())return;
    Lock lock(true);
    try{
        for(uint32_t i=0;i<n;++i)if(out[i]){
            auto mod=modules.find(info[i].stage.module);
            pipelines[out[i]]=mod==modules.end()?0:mod->second;
        }
    }catch(...){add(gpuSkipped);}
}
inline void bind(VkCommandBuffer cb,VkPipeline pipeline){
    if(!enabled())return;
    Lock lock(false);
    auto it=slots.find(cb);
    if(it==slots.end() || !it->second.selected)return;
    auto p=pipelines.find(pipeline);
    it->second.current=p==pipelines.end()?0:p->second;
}
inline void created(VkDevice d,const VkCommandPoolCreateInfo* ci,VkCommandPool owner){
    if(!enabled() || d!=display::logical.load() || (ci->flags&VK_COMMAND_POOL_CREATE_PROTECTED_BIT))return;
    auto gpu=display::physical.load();
    if(!gpu)return;
    VkQueueFamilyProperties props[32]{};
    uint32_t n=32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,props);
    if(ci->queueFamilyIndex>=n)return;
    auto& q=props[ci->queueFamilyIndex];
    if(q.timestampValidBits!=64 || !(q.queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_COMPUTE_BIT)))return;
    VkPhysicalDeviceProperties device{};
    vkGetPhysicalDeviceProperties(gpu,&device);
    if(!device.limits.timestampComputeAndGraphics || !(device.limits.timestampPeriod>0))return;
    Lock lock(true);
    if(!nsPerTick)nsPerTick=device.limits.timestampPeriod;
    try{allowed.emplace(owner,true);}catch(...){add(gpuSkipped);}
}
inline void allocated(VkDevice d,const VkCommandBufferAllocateInfo* ci,const VkCommandBuffer* buffers){
    if(!enabled() || d!=display::logical.load() || ci->level!=VK_COMMAND_BUFFER_LEVEL_PRIMARY)return;
    Lock lock(true);
    if(!allowed.count(ci->commandPool))return;
    try{
        for(uint32_t i=0;i<ci->commandBufferCount;++i){
            if(slots.size()>=4096){add(gpuSkipped);return;}
            slots[buffers[i]].owner=ci->commandPool;
        }
    }catch(...){add(gpuSkipped);}
}
// References remain valid across rehash. Buffer lifetime and recording are
// externally synchronized by the application. Never retain pointers past a call.
inline Slot* lookup(VkCommandBuffer cb){
    Lock lock(false);
    auto it=slots.find(cb);
    return it==slots.end()?nullptr:&it->second;
}
inline void collect(VkDevice d,Slot& s){
    if(!s.pool || !s.used || !s.submitted)return;
    uint64_t times[2*capacity];
    auto r=vkGetQueryPoolResults(d,s.pool,0,s.used*2,sizeof(times),times,
                                 sizeof(uint64_t),VK_QUERY_RESULT_64_BIT);
    if(r!=VK_SUCCESS){add(gpuSkipped,s.used);return;}
    LONG64 totals[kindCount]{},hits[kindCount]{};
    for(unsigned i=0;i<s.used;++i){
        auto a=times[2*i],b=times[2*i+1];
        if(b<a || (b-a)*nsPerTick>1000000000.0){add(gpuSkipped);continue;}
        auto k=s.kinds[i];
        auto ns=LONG64((b-a)*nsPerTick+0.5);
        if(k==compute){
            auto dst=row(s.shader[i]);
            InterlockedIncrement64(dst+2);
            InterlockedExchangeAdd64(dst+3,ns);
        }
        totals[k]+=ns;
        ++hits[k];
    }
    for(unsigned k=0;k<kindCount;++k)if(hits[k]){
        add(Counter(gpuGraphicsNs+k),totals[k]);
        add(Counter(gpuGraphicsCalls+k),hits[k]);
    }
}
inline void begin(VkCommandBuffer cb,const VkCommandBufferBeginInfo* ci){
    if(!enabled())return;
    auto s=lookup(cb);
    if(!s)return;
    collect(display::logical.load(),*s);
    s->used=0;s->submitted=false;s->open=false;
    s->current=0;
    s->phase=uint32_t(counters()[present]/stride)%8;
    s->selected=!(ci->flags&(VK_COMMAND_BUFFER_USAGE_SIMULTANEOUS_USE_BIT|
                               VK_COMMAND_BUFFER_USAGE_RENDER_PASS_CONTINUE_BIT)) &&
                counters()[present]%stride==0;
}
inline void submitted(VkCommandBuffer cb){
    auto s=lookup(cb);
    if(s && s->used)s->submitted=true;
}
inline void submitting(uint32_t n,const VkSubmitInfo* b){
    if(enabled())for(uint32_t i=0;i<n;++i)for(uint32_t j=0;j<b[i].commandBufferCount;++j)
        submitted(b[i].pCommandBuffers[j]);
}
inline void submitting(uint32_t n,const VkSubmitInfo2* b){
    if(enabled())for(uint32_t i=0;i<n;++i)for(uint32_t j=0;j<b[i].commandBufferInfoCount;++j)
        submitted(b[i].pCommandBufferInfos[j].commandBuffer);
}
inline bool start(VkCommandBuffer cb,Kind kind){
    if(!enabled())return false;
    auto s=lookup(cb);
    if(!s || !s->selected || s->open)return false;
    if(kind==compute){
        add(gpuComputeEligible);
        if((s->phase++%8)!=0)return false;
    }
    if(s->used>=capacity){add(gpuSkipped);return false;}
    if(!s->pool){
        VkQueryPoolCreateInfo ci{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
        ci.queryType=VK_QUERY_TYPE_TIMESTAMP;
        ci.queryCount=2*capacity;
        VkQueryPool pool{};
        Lock lock(true);
        if(poolCount>=512 || vkCreateQueryPool(display::logical.load(),&ci,nullptr,&pool)!=VK_SUCCESS){
            add(gpuSkipped);s->selected=false;return false;
        }
        ++poolCount;s->pool=pool;
    }
    if(!s->used)vkCmdResetQueryPool(cb,s->pool,0,2*capacity);
    s->shader[s->used]=s->current;
    s->kinds[s->used]=kind;
    vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,s->pool,2*s->used);
    s->open=true;
    return true;
}
inline void finish(VkCommandBuffer cb,Kind kind){
    if(!enabled())return;
    auto s=lookup(cb);
    if(!s || !s->open || s->kinds[s->used]!=kind)return;
    vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,s->pool,2*s->used+1);
    ++s->used;s->open=false;
}
inline void drop(VkDevice d,Slot& s){
    if(s.pool){
        collect(d,s);
        vkDestroyQueryPool(d,s.pool,nullptr);
        --poolCount;
    }
}
inline void freeing(VkDevice d,uint32_t n,const VkCommandBuffer* list){
    if(!enabled() || d!=display::logical.load())return;
    Lock lock(true);
    for(uint32_t i=0;i<n;++i){
        auto it=slots.find(list[i]);
        if(it!=slots.end()){drop(d,it->second);slots.erase(it);}
    }
}
inline void release(VkDevice d,VkCommandPool pool){
    if(!enabled() || d!=display::logical.load())return;
    Lock lock(true);
    for(auto it=slots.begin();it!=slots.end();){
        if(!pool || it->second.owner==pool){drop(d,it->second);it=slots.erase(it);}
        else ++it;
    }
    if(pool)allowed.erase(pool);
    else{allowed.clear();modules.clear();pipelines.clear();nsPerTick=0;}
}
}
namespace gpustats=rtstats::gpu;
