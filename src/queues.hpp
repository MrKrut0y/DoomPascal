#pragma once
#include <type_traits>

// Opt-in, single-device tests. Keep the original dispatch pointers for each
// entry point. The ordinary profiles do not install any of these hooks.
namespace queues {
inline LONG64 mode(){
    auto p=rtstats::counters();
    return p ? p[rtstats::count] : 0;
}

inline bool usesMarker(LONG64 m){return m>=rtstats::fence && m<=rtstats::onImage;}
inline bool tracksImages(LONG64 m){return m==rtstats::acquire || m==rtstats::onImage;}
inline std::atomic<VkSemaphore> pending[32]{};
inline void remember(VkDevice d,VkSemaphore s,VkResult result){
    if(d!=display::logical.load() || (result!=VK_SUCCESS && result!=VK_SUBOPTIMAL_KHR))return;
    rtstats::add(rtstats::acquireCalls);
    if(s)for(auto& slot:pending){
        VkSemaphore empty{};
        if(slot.compare_exchange_strong(empty,s) || empty==s)return;
    }
    rtstats::add(rtstats::syncSkipped);
}
inline bool take(VkSemaphore s){
    if(s)for(auto& slot:pending){
        if(slot.load()!=s)continue;
        if(slot.compare_exchange_strong(s,VK_NULL_HANDLE))return true;
        return false;
    }
    return false;
}

// Only change the first wait on a semaphore from a successful image acquire.
// Preserve other waits (including timeline waits), signals, extensions and fences.
template<class Info,class Wait,class Fn>
VkResult widen(Fn fn,VkQueue q,uint32_t count,const Info* src,VkFence f){
    constexpr bool legacy=std::is_same_v<Info,VkSubmitInfo>;
    rtstats::add(legacy?rtstats::submits:rtstats::submits2);
    Info copies[8];
    Wait waits[64];
    uint32_t offset=0;
    bool changed=false;
    for(uint32_t i=0;i<count;++i){
        auto& b=src[i];
        uint32_t n;
        if constexpr(legacy)n=b.waitSemaphoreCount;
        else n=b.waitSemaphoreInfoCount;
        bool copied=false;
        for(uint32_t j=0;j<n;++j){
            VkSemaphore s;
            if constexpr(legacy)s=b.pWaitSemaphores[j];
            else s=b.pWaitSemaphoreInfos[j].semaphore;
            if(!take(s))continue;
            rtstats::add(rtstats::acquireWaits);
            if(count>8 || n>64-offset){rtstats::add(rtstats::syncSkipped);continue;}
            if constexpr(legacy){
                if(b.pWaitDstStageMask[j]&VK_PIPELINE_STAGE_ALL_COMMANDS_BIT)continue;
            }else if(b.pWaitSemaphoreInfos[j].stageMask&VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT)continue;
            if(!changed){std::copy_n(src,count,copies);changed=true;}
            if(!copied){
                if constexpr(legacy){
                    std::copy_n(b.pWaitDstStageMask,n,waits+offset);
                    copies[i].pWaitDstStageMask=waits+offset;
                }else{
                    std::copy_n(b.pWaitSemaphoreInfos,n,waits+offset);
                    copies[i].pWaitSemaphoreInfos=waits+offset;
                }
                copied=true;
            }
            if constexpr(legacy)waits[offset+j]=VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
            else waits[offset+j].stageMask=VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT;
            rtstats::add(rtstats::widened);
        }
        if(copied)offset+=n;
    }
    return fn(q,count,changed?copies:src,f);
}

// The fence belongs to this probe. Only submit it to a known queue on the
// tested device on which the game has already successfully submitted commands.
struct Queue {
    std::atomic<VkQueue> handle{};
    std::atomic<bool> submitted{};
    VkFence marker{};
    bool disabled=false, timedOut=false, outstanding=false;
    VkSwapchainKHR chain{};
};
inline Queue slots[16];
inline void track(VkDevice d,VkQueue q){
    if(!q || d!=display::logical.load())return;
    for(auto& slot:slots){
        VkQueue empty{};
        if(slot.handle.compare_exchange_strong(empty,q) || empty==q)return;
    }
}
inline Queue* find(VkQueue q){
    for(auto& slot:slots)if(slot.handle.load()==q)return &slot;
    return nullptr;
}
// Queue submissions on a given queue are externally synchronized. Image
// acquisition can happen on another thread. Never block on a host-side lock.
inline SRWLOCK imageLock=SRWLOCK_INIT;
struct ImageGuard {
    bool needed,ok;
    explicit ImageGuard(bool active):needed(active),ok(!active || TryAcquireSRWLockExclusive(&imageLock)){}
    ~ImageGuard(){if(needed && ok)ReleaseSRWLockExclusive(&imageLock);}
    ImageGuard(const ImageGuard&)=delete;
    ImageGuard& operator=(const ImageGuard&)=delete;
};
inline void stop(Queue* slot,VkResult r){
    record("queue marker result=%d",r);
    if(r==VK_TIMEOUT)slot->timedOut=true;
    else slot->disabled=true;
    rtstats::add(r==VK_TIMEOUT?rtstats::fenceTimeouts:rtstats::syncSkipped);
}
inline bool complete(VkDevice d,Queue* slot){
    if(!slot->outstanding)return true;
    auto marker=slot->marker;
    if(slot->timedOut){
        auto status=vkGetFenceStatus(d,marker);
        if(status==VK_NOT_READY){rtstats::add(rtstats::syncSkipped);return false;}
        if(status!=VK_SUCCESS){stop(slot,status);return false;}
        slot->timedOut=false;
    }else{
        LARGE_INTEGER start,end,freq;
        QueryPerformanceFrequency(&freq);
        QueryPerformanceCounter(&start);
        auto r=vkWaitForFences(d,1,&marker,VK_TRUE,50000000);
        QueryPerformanceCounter(&end);
        rtstats::add(rtstats::fenceUs,(end.QuadPart-start.QuadPart)*1000000/freq.QuadPart);
        if(r!=VK_SUCCESS){stop(slot,r);return false;}
        rtstats::add(rtstats::fenceDone);
    }
    slot->outstanding=false;
    return true;
}
inline void beforeSubmit(VkQueue q){
    auto slot=find(q);
    if(!slot || slot->disabled || !slot->outstanding || slot->timedOut)return;
    rtstats::add(rtstats::atSubmit);
    complete(display::logical.load(),slot);
}
inline void acquired(VkDevice d,VkSwapchainKHR c,VkSemaphore sem,VkResult r){
    if(mode()==rtstats::acquire){remember(d,sem,r);return;}
    if(d!=display::logical.load() || (r!=VK_SUCCESS && r!=VK_SUBOPTIMAL_KHR))return;
    rtstats::add(rtstats::acquireCalls);
    ImageGuard guard(true);
    if(!guard.ok){rtstats::add(rtstats::syncSkipped);return;}
    for(auto& slot:slots)if(slot.chain==c && slot.outstanding && !slot.disabled && !slot.timedOut){
        rtstats::add(rtstats::atImage);
        complete(d,&slot);
    }
}
inline void after(VkQueue q,const VkPresentInfoKHR* info){
    auto d=display::logical.load();
    auto slot=find(q);
    auto m=mode();
    ImageGuard guard(m==rtstats::onImage);
    if(!guard.ok || !d || !slot || !slot->submitted.load() || slot->disabled ||
       (m==rtstats::onImage && info->swapchainCount!=1)){
        rtstats::add(rtstats::syncSkipped);
        return;
    }
    if(slot->outstanding && (m==rtstats::onSubmit || m==rtstats::onImage))
        rtstats::add(rtstats::lateWait);
    if(!complete(d,slot))return;
    auto& marker=slot->marker;
    VkFenceCreateInfo ci{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fresh{};
    VkResult r=marker?vkResetFences(d,1,&marker):vkCreateFence(d,&ci,nullptr,&fresh);
    if(r!=VK_SUCCESS){stop(slot,r);return;}
    if(!marker)marker=fresh;
    r=vkQueueSubmit(q,0,nullptr,marker);
    if(r!=VK_SUCCESS){stop(slot,r);return;}
    slot->outstanding=true;
    if(m==rtstats::onImage)slot->chain=info->pSwapchains[0];
    if(m==rtstats::fence)complete(d,slot);
}

template<int Source> struct Hooks {
    inline static std::atomic<PFN_vkAcquireNextImageKHR> next{Source==2 ? &vkAcquireNextImageKHR : nullptr};
    inline static std::atomic<PFN_vkAcquireNextImage2KHR> next2{Source==2 ? &vkAcquireNextImage2KHR : nullptr};
    inline static std::atomic<PFN_vkDestroySemaphore> destroySem{Source==2 ? &vkDestroySemaphore : nullptr};
    inline static std::atomic<PFN_vkQueueSubmit> submit{Source==2 ? &vkQueueSubmit : nullptr};
    inline static std::atomic<PFN_vkQueueSubmit2> submit2{Source==2 ? &vkQueueSubmit2 : nullptr},submitKHR{};
    inline static std::atomic<PFN_vkGetDeviceQueue> get{Source==2 ? &vkGetDeviceQueue : nullptr};
    inline static std::atomic<PFN_vkGetDeviceQueue2> get2{Source==2 ? &vkGetDeviceQueue2 : nullptr};
    inline static std::atomic<PFN_vkDestroyDevice> destroy{Source==2 ? &vkDestroyDevice : nullptr};
    static VkResult VKAPI_CALL image(VkDevice d,VkSwapchainKHR c,uint64_t t,VkSemaphore s,VkFence f,uint32_t* i){
        auto r=next.load()(d,c,t,s,f,i);acquired(d,c,s,r);return r;
    }
    static VkResult VKAPI_CALL image2(VkDevice d,const VkAcquireNextImageInfoKHR* info,uint32_t* i){
        auto r=next2.load()(d,info,i);acquired(d,info->swapchain,info->semaphore,r);return r;
    }
    static void VKAPI_CALL drop(VkDevice d,VkSemaphore s,const VkAllocationCallbacks* a){
        if(d==display::logical.load())take(s);
        destroySem.load()(d,s,a);
    }
    static void VKAPI_CALL queue(VkDevice d,uint32_t family,uint32_t index,VkQueue* q){
        get.load()(d,family,index,q);track(d,*q);
    }
    static void VKAPI_CALL queue2(VkDevice d,const VkDeviceQueueInfo2* info,VkQueue* q){
        get2.load()(d,info,q);if(!info->flags)track(d,*q);
    }
    static void VKAPI_CALL release(VkDevice d,const VkAllocationCallbacks* a){
        if(d==display::logical.load()){
            for(auto& slot:slots){
                if(slot.marker)vkDestroyFence(d,slot.marker,nullptr);
                slot.marker=VK_NULL_HANDLE;slot.disabled=false;slot.timedOut=false;
                slot.outstanding=false;slot.chain=VK_NULL_HANDLE;
                slot.submitted=false;slot.handle=VK_NULL_HANDLE;
            }
            display::logical=VK_NULL_HANDLE;
        }
        destroy.load()(d,a);
    }
    template<class Info,class Wait,class Fn>
    static VkResult forward(Fn fn,VkQueue q,uint32_t n,const Info* batches,VkFence f){
        if(mode()==rtstats::acquire)return widen<Info,Wait>(fn,q,n,batches,f);
        if(mode()==rtstats::onSubmit && n)beforeSubmit(q);
        auto r=fn(q,n,batches,f);
        rtstats::add(std::is_same_v<Info,VkSubmitInfo>?rtstats::submits:rtstats::submits2);
        if(r==VK_SUCCESS && n)if(auto slot=find(q))slot->submitted=true;
        return r;
    }
    static VkResult VKAPI_CALL send(VkQueue q,uint32_t n,const VkSubmitInfo* b,VkFence f){
        return forward<VkSubmitInfo,VkPipelineStageFlags>(submit.load(),q,n,b,f);
    }
    template<bool Alias>
    static VkResult VKAPI_CALL send2(VkQueue q,uint32_t n,const VkSubmitInfo2* b,VkFence f){
        return forward<VkSubmitInfo2,VkSemaphoreSubmitInfo>(Alias?submitKHR.load():submit2.load(),q,n,b,f);
    }
};
template<bool Device> PFN_vkVoidFunction route(const char* name,PFN_vkVoidFunction real){
    if(!real)return real;
    using H=Hooks<int(Device)>;
    auto m=mode();
#define HOOK(n,slot,fn) if(!strcmp(name,#n))return rtstats::Dispatch<Device>::save(H::slot,H::fn,real)
    if(tracksImages(m)){
        HOOK(vkAcquireNextImageKHR,next,image);
        HOOK(vkAcquireNextImage2KHR,next2,image2);
    }
    if(m==rtstats::acquire){
        HOOK(vkDestroySemaphore,destroySem,drop);
    }else if(usesMarker(m)){
        HOOK(vkGetDeviceQueue,get,queue);
        HOOK(vkGetDeviceQueue2,get2,queue2);
        HOOK(vkDestroyDevice,destroy,release);
    }else return real;
    HOOK(vkQueueSubmit,submit,send);
    HOOK(vkQueueSubmit2,submit2,template send2<false>);
    HOOK(vkQueueSubmit2KHR,submitKHR,template send2<true>);
#undef HOOK
    return real;
}
}
