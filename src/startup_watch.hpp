#pragma once
// Only observe startup in the game. No exception is consumed or modified.
// The callback never allocates, logs, queries modules or reads a fault address.
namespace startup_watch {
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
        InterlockedExchange64(p+rtstats::avTarget,category);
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
