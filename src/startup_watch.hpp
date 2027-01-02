#pragma once
#include <psapi.h>
// Windows 8+. Some MinGW builds target Windows 7 by default and hide it.
extern "C" WINBASEAPI void WINAPI GetCurrentThreadStackLimits(PULONG_PTR,PULONG_PTR);
// Only observe startup in the game. No exception is consumed or modified.
// No allocation, logging, symbol resolution or reads at the fault address in the callback.
namespace startup_watch {
inline std::atomic<unsigned> next{};
// Only keep offsets relative to known images. Never export stack contents,
// absolute addresses, arbitrary module names or paths. Resolve before arming.
struct Image {uintptr_t base=0; DWORD size=0;};
inline Image images[6]{};
inline std::atomic<bool> driverReady{false};
inline void snapshotImages(unsigned first=0,unsigned end=3){
    const wchar_t* names[]={nullptr,L"vulkan-1.dll",L"vulkan-1_real.dll",
                            L"amdvlk64.dll",L"amdvlk64a.dll",L"amdxc64.dll"};
    for(unsigned j=first;j<end;++j){
        MODULEINFO info{};
        auto mod=GetModuleHandleW(names[j]);
        if(mod && K32GetModuleInformation(GetCurrentProcess(),mod,&info,sizeof(info)))
            images[j]={reinterpret_cast<uintptr_t>(info.lpBaseOfDll),info.SizeOfImage};
    }
}
inline void driverImages(){
    static const bool ready=[]{
        snapshotImages(3,6);
        driverReady.store(true,std::memory_order_release);
        return true;
    }();
    (void)ready;
}
// A null indirect CALL on x64 may leave its return PC on the current stack.
// A tail jump may not, so this is a clue, not proof of a particular caller.
inline unsigned returnHint(const CONTEXT* ctx,LONG64& offset) noexcept {
    if(!ctx || ctx->Rip || (ctx->Rsp & 7))return 0;
    ULONG_PTR low{},high{};
    GetCurrentThreadStackLimits(&low,&high);
    if(high<sizeof(uintptr_t) || ctx->Rsp<low || ctx->Rsp>high-sizeof(uintptr_t))return 0;
    uintptr_t pc{};
    SIZE_T copied{};
    if(!ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<const void*>(ctx->Rsp),
                          &pc,sizeof(pc),&copied) || copied!=sizeof(pc))return 0;
    const unsigned count=driverReady.load(std::memory_order_acquire)?6:3;
    for(unsigned j=0;j<count;++j){
        auto image=images[j];
        if(image.base && pc>=image.base && pc-image.base<image.size){
            offset=LONG64(pc-image.base);
            return j+1;
        }
    }
    return 0;
}
inline std::atomic<volatile LONG64*> destination{nullptr};
inline std::atomic<void*> registration{nullptr};
inline LONG64 tick() noexcept {
    LARGE_INTEGER t{};
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}
inline LONG CALLBACK observe(EXCEPTION_POINTERS* info) noexcept {
    auto p=destination.load(std::memory_order_acquire);
    if(!p || !info || !info->ExceptionRecord || info->ExceptionRecord->ExceptionCode!=EXCEPTION_ACCESS_VIOLATION)
        return EXCEPTION_CONTINUE_SEARCH;
    const auto* r=info->ExceptionRecord;
    auto access=r->NumberParameters ? r->ExceptionInformation[0] : 99;
    if(InterlockedCompareExchange64(p+rtstats::watchBusy,1,0)==0){
        auto now=tick();
        if(!p[rtstats::avCount])InterlockedExchange64(p+rtstats::avFirst,now);
        InterlockedExchange64(p+rtstats::avLast,now);
        InterlockedExchange64(p+rtstats::avThread,GetCurrentThreadId());
        InterlockedExchange64(p+rtstats::avKind,access==0 || access==1 || access==8 ? LONG64(access) : 99);
        // Classify the target without reading memory or publishing addresses.
        LONG64 category=0;
        if(access==8 && r->NumberParameters>=2){
            auto target=r->ExceptionInformation[1];
            category=target==0?1:target<65536?2:3;
        }
        // Pin the first null-execute history even if other workers continue.
        if(category==1){
            auto ring=p+rtstats::labWords;
            LONG64 cutoff=next.load(std::memory_order_relaxed);
            if(InterlockedCompareExchange64(ring+lab6::frozenAtPlusOne,cutoff+1,0)==0){
                InterlockedExchange64(ring+lab6::faultTid,GetCurrentThreadId());
                InterlockedExchange64(ring+lab6::faultTime,now);
            }
        }
        InterlockedExchange64(p+rtstats::avTarget,category);
        InterlockedExchange64(p+rtstats::avAt,next.load(std::memory_order_relaxed));
        LONG64 offset=0;
        const auto savedError=GetLastError();
        auto module=category==1?returnHint(info->ContextRecord,offset):0u;
        SetLastError(savedError);
        InterlockedExchange64(p+rtstats::avModule,module);
        InterlockedExchange64(p+rtstats::avOffset,offset);
        InterlockedIncrement64(p+rtstats::avCount);
        InterlockedExchange64(p+rtstats::watchBusy,0);
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
inline void finish(){
    if(auto p=destination.exchange(nullptr))InterlockedExchange64(p+rtstats::watchEnd,tick());
    if(auto h=registration.exchange(nullptr))RemoveVectoredExceptionHandler(h);
}
struct Monitor {
    explicit Monitor(volatile LONG64* p){
        LARGE_INTEGER freq{};
        if(!QueryPerformanceFrequency(&freq) || !freq.QuadPart)return;
        InterlockedExchange64(p+rtstats::watchFreq,freq.QuadPart);
        InterlockedExchange64(p+rtstats::watchStart,tick());
        snapshotImages();
        destination.store(p,std::memory_order_release);
        auto h=AddVectoredExceptionHandler(1,observe);
        registration.store(h);
        if(h)InterlockedExchange64(p+rtstats::watchEnabled,1);
    }
    ~Monitor(){finish();}
};
inline void begin(){
    if(auto p=rtstats::counters()){
        // Construct after the shared view so its destructor runs before unmapping.
        static Monitor monitor(p+rtstats::labOffset);
        (void)monitor;
    }
}
inline LONG64 elapsedUs(){
    auto p=destination.load();
    if(!p)return 0;
    auto freq=p[rtstats::watchFreq];
    return freq ? (tick()-p[rtstats::watchStart])*1000000/freq : 0;
}
}
