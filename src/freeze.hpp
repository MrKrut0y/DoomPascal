#pragma once
// Every slot is a single atomic snapshot. No allocations or locks in the call path.
namespace freeze {
enum class Api {
#define DP_START_VkResult(name,target,signature,args) name,
#define DP_START_void DP_START_VkResult
#ifdef DP_NATIVE
#include "../build/native_calls.inc"
#else
#include "../build/startup.inc"
#endif
#undef DP_START_VkResult
#undef DP_START_void
vkQueueSubmit2KHR, count
};
constexpr int slots=256, max_api=80, stride=8;
static_assert(int(Api::count)<=max_api);
static_assert(slots+max_api*stride+1+6+1==rtstats::labWords);
// Bounded history of selected completions. No handles, game data or file I/O.
// The first observed DEVICE_LOST is published separately and freezes this ring.
inline void diagnostic(volatile LONG64* h,Api api,VkResult result,ULONGLONG now,ULONGLONG elapsed) noexcept {
    if(result==VK_ERROR_DEVICE_LOST){
        if(InterlockedCompareExchange64(h,-1,0)==0){
            h[1]=now; h[2]=int(api); h[3]=GetCurrentThreadId(); h[4]=elapsed;
            InterlockedExchange64(h,1);
        }
        if(api==Api::vkGetQueryPoolResults && InterlockedIncrement64(h+5)>4){
            // Return the original error unchanged. Never delay successful or pending queries.
            InterlockedIncrement64(h+6);
            Sleep(5);
        }
        return;
    }
    if(result>=0 && elapsed<100 && api!=Api::vkQueueSubmit && api!=Api::vkQueueSubmit2 &&
       api!=Api::vkQueueSubmit2KHR && api!=Api::vkQueuePresentKHR &&
       api!=Api::vkAcquireNextImageKHR && api!=Api::vkAcquireNextImage2KHR)return;
    if(h[0])return;
    const LONG64 seq=InterlockedIncrement64(h+7);
    auto p=h+8+((seq-1)%64)*6;
    // Drop a sample instead of waiting for a writer that was preempted.
    const LONG64 prev=p[0];
    if(prev<0 || prev>=seq || InterlockedCompareExchange64(p,-seq,prev)!=prev)return;
    p[1]=now;p[2]=int(api);p[3]=GetCurrentThreadId();p[4]=elapsed;p[5]=LONG64(result);
    InterlockedExchange64(p,seq);
}
struct Call {
    volatile LONG64 *slot=nullptr,*row=nullptr;
    volatile LONG64 *loss=nullptr;
    Api id;
    ULONGLONG started=0;
    explicit Call(Api api) noexcept : id(api) {
        auto data=rtstats::counters();
        if(!data || !(data[rtstats::count+3]&rtstats::diagnostics))return;
        auto base=data+rtstats::freezeOffset;
        loss=base+rtstats::labWords+rtstats::guardWords;
        row=base+slots+int(api)*stride;
        const auto tid=GetCurrentThreadId();
        if(api==Api::vkQueuePresentKHR)
            InterlockedExchange64(base+rtstats::labWords-1,tid);
        started=GetTickCount64();
        const LONG64 value=LONG64((ULONGLONG(tid)<<32)|((started&0xffffff)<<8)|(int(api)+1));
        for(unsigned i=0;i<slots;i++){
            auto candidate=base+(((tid>>2)+i)&(slots-1));
            if(InterlockedCompareExchange64(candidate,value,0)==0){slot=candidate;return;}
        }
        InterlockedIncrement64(base+slots+max_api*stride);
    }
    void finish(VkResult result) noexcept {
        if(!row)return;
        auto now=GetTickCount64();
        if(slot)InterlockedExchange64(slot,0);
        InterlockedIncrement64(row);
        InterlockedExchange64(row+1,now);
        if(result==VK_NOT_READY)InterlockedIncrement64(row+2);
        else if(result==VK_TIMEOUT)InterlockedIncrement64(row+3);
        else if(result<0){
            InterlockedIncrement64(row+4);
            InterlockedExchange64(row+5,LONG64(result));
            InterlockedExchange64(row+6,now);
        }
        if(now-started>=100)InterlockedIncrement64(row+7);
        diagnostic(loss,id,result,now,now-started);
    }
};
template<bool Device> struct Alias {
    inline static std::atomic<PFN_vkQueueSubmit2KHR> original{};
    static VkResult VKAPI_CALL submit(VkQueue q,uint32_t n,const VkSubmitInfo2* info,VkFence f){
        Call call(Api::vkQueueSubmit2KHR);
        auto result=original.load()(q,n,info,f);
        call.finish(result);
        return result;
    }
    static PFN_vkVoidFunction route(const char* name,PFN_vkVoidFunction fn){
        if(!fn || strcmp(name,"vkQueueSubmit2KHR") || !capture() || !rtstats::option(rtstats::diagnostics))return fn;
        auto target=reinterpret_cast<PFN_vkQueueSubmit2KHR>(fn);
        PFN_vkQueueSubmit2KHR empty=nullptr;
        if(target==submit || (!original.compare_exchange_strong(empty,target) && empty!=target))return fn;
        return reinterpret_cast<PFN_vkVoidFunction>(submit);
    }
};
}
