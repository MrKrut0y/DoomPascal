#pragma once
// The launcher owns the mapping. A thread writes only to its own lane.
// All offsets are in 64-bit words. Commit the sequence last on each write.
namespace lab6 {
using namespace rtstats;
enum Header { frozenAtPlusOne, faultTid, lookups, lostCalls, rejectedNames,
              unused, faultTime, reserved };
enum Api {
#define DP_START_VkResult(name,target,signature,args) api_##name,
#define DP_START_void DP_START_VkResult
#include "../build/startup.inc"
#include "startup_frame.inc"
#define DP_START_value(type,name,target,signature,args) DP_START_VkResult(name,target,signature,args)
#include "startup_device.inc"
#undef DP_START_value
#undef DP_START_VkResult
#undef DP_START_void
    apiCount
};
static_assert(apiCount<=flightCounts && labWords==53);
inline volatile LONG64* buffer(){
    auto data=counters();
    return data?data+labOffset+labWords:nullptr;
}
inline LONG64 timeNow(){
    LARGE_INTEGER stamp{};
    QueryPerformanceCounter(&stamp);
    return stamp.QuadPart;
}
inline volatile LONG64* lane(volatile LONG64* base,DWORD tid){
    auto rows=base+flightHeader+flightCounts;
    for(unsigned i=0;i<flightThreads;i++){
        auto row=rows+((i+(tid>>2))%flightThreads)*flightLane;
        auto owner=*row;
        if(!owner)owner=InterlockedCompareExchange64(row,tid,0);
        if(!owner || owner==tid)return row;
    }
    return nullptr;
}
struct Entry {
    volatile LONG64 *base=nullptr,*slot=nullptr,*row=nullptr,*follow=nullptr;
    Api action{};
    // Preserve the first calls after each idle wait, even after the ring wraps.
    // Only the owning thread updates the lane. No Vulkan argument values are copied.
    volatile LONG64* window(LONG64 index){
        return row+3+flightDepth*flightEvent+(index%idleCount)*idleWords;
    }
    LONG64 id=0;
    void begin(unsigned seq,Api api){
        base=buffer();
        if(!base || base[frozenAtPlusOne])return;
        InterlockedIncrement64(base+flightHeader+api);
        row=lane(base,GetCurrentThreadId());
        if(!row){InterlockedIncrement64(base+lostCalls);return;}
        id=seq;
        auto index=InterlockedIncrement64(row+1)-1;
        action=api;
        slot=row+3+(index%flightDepth)*flightEvent;
        InterlockedExchange64(slot,0);
        slot[1]=api;
        slot[2]=timeNow();
        slot[3]=0;
        slot[4]=0;
        slot[5]=0;
        InterlockedExchange64(slot,id);
        const auto waits=row[2];
        if(waits){
            auto w=window(waits-1);
            auto n=w[5];
            if(n<idleDepth){
                follow=w+6+n*flightEvent;
                InterlockedExchange64(follow,0);
                follow[1]=api;follow[2]=slot[2];follow[3]=0;follow[4]=0;
                InterlockedExchange64(follow,id);
                InterlockedExchange64(w+5,n+1);
            }
        }
    }
    void finish(VkResult result){
        if(!slot || base[frozenAtPlusOne] || slot[0]!=id)return;
        auto stamp=timeNow();
        // A zero completion stamp means the return had not been observed.
        slot[4]=LONG64(result);
        InterlockedExchange64(slot+3,stamp);
        if(follow && follow[0]==id){
            follow[4]=LONG64(result);
            InterlockedExchange64(follow+3,stamp);
        }
        if(action==api_vkDeviceWaitIdle){
            const auto ordinal=row[2];
            auto w=window(ordinal);
            InterlockedExchange64(w,0);
            w[1]=slot[2];w[2]=stamp;w[3]=LONG64(result);w[4]=ordinal+1;w[5]=0;
            InterlockedExchange64(w,id);
            InterlockedExchange64(row+2,ordinal+1);
        }
    }
};
// Keep only Vulkan identifiers and their availability before/after routing.
// Do not include pointers or arbitrary text.
inline PFN_vkVoidFunction lookup(const char* name,bool device,PFN_vkVoidFunction raw,
                                  PFN_vkVoidFunction routed,unsigned after){
    if(!capture())return routed;
    auto p=buffer();
    if(!p || p[frozenAtPlusOne])return routed;
    size_t n=0;
    constexpr size_t maxName=(flightQuery-5)*8;
    for(;n<maxName && name[n];++n){
        const char c=name[n];
        if(!((c>='A' && c<='Z') || (c>='a' && c<='z') || (c>='0' && c<='9') || c=='_'))break;
    }
    if(n<3 || n==maxName || name[n] || name[0]!='v' || name[1]!='k'){
        InterlockedIncrement64(p+rejectedNames);return routed;
    }
    auto index=InterlockedIncrement64(p+lookups)-1;
    if(index>=flightQueries)return routed;
    auto row=p+flightHeader+flightCounts+flightThreads*flightLane+index*flightQuery;
    row[1]=GetCurrentThreadId();
    row[2]=timeNow();
    row[3]=after;
    row[4]=(device?1:0)|(raw?2:0)|(routed?4:0);
    for(size_t pos=0;pos<n;pos+=8){
        LONG64 word=0;
        memcpy(&word,name+pos,n-pos<8?n-pos:8);
        row[5+pos/8]=word;
    }
    InterlockedExchange64(row,index+1);
    return routed;
}
}
