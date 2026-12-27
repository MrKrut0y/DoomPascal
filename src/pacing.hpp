#pragma once
#include <windows.h>
#include <atomic>

namespace pacing {
// Snapshot the per-run limit once. An unexpected value defaults to 90 Hz.
inline LONGLONG interval(LONGLONG frequency,LONGLONG rate){
    if(rate!=60 && rate!=75 && rate!=90)rate=90;
    return (frequency+rate-1)/rate;
}
inline LONGLONG delay100ns(LONGLONG previous,LONGLONG now,LONGLONG frequency,LONGLONG rate=90){
    if(previous<=0 || now<previous || frequency<=0)return 0;
    const auto remaining=interval(frequency,rate)-(now-previous);
    return remaining>0 ? remaining*10000000/frequency : 0;
}
// Keep the cadence after a slightly late wake-up. A stall resets it, so
// longer frames cannot cause a burst of presents.
inline LONGLONG anchor(LONGLONG target,LONGLONG actual,LONGLONG frequency){
    return actual>=target && actual-target<=frequency/500 ? target : actual;
}

class Limiter {
    const LONGLONG rate;
    LARGE_INTEGER frequency{};
    LONGLONG previous=0;
    HANDLE timer=nullptr;
    std::atomic_flag busy=ATOMIC_FLAG_INIT;
public:
    explicit Limiter(LONGLONG fps=90):rate(fps){
        constexpr DWORD highResolution=0x00000002;
        if(QueryPerformanceFrequency(&frequency))
            timer=CreateWaitableTimerExW(nullptr,nullptr,highResolution,TIMER_MODIFY_STATE|SYNCHRONIZE);
    }
    ~Limiter(){if(timer)CloseHandle(timer);}
    // Single presenter expected. Never queue unrelated threads behind a sleep.
    LONGLONG waitUs(){
        if(busy.test_and_set())return 0;
        LONGLONG elapsed=0;
        LARGE_INTEGER start{},end{},due{};
        if(timer && QueryPerformanceCounter(&start)){
            due.QuadPart=-delay100ns(previous,start.QuadPart,frequency.QuadPart,rate);
            const auto target=previous+interval(frequency.QuadPart,rate);
            previous=start.QuadPart;
            if(due.QuadPart<0){
                if(!SetWaitableTimer(timer,&due,0,nullptr,nullptr,FALSE)
                   || WaitForSingleObject(timer,25)!=WAIT_OBJECT_0){
                    CloseHandle(timer);
                    timer=nullptr;
                }else if(QueryPerformanceCounter(&end)){
                    previous=anchor(target,end.QuadPart,frequency.QuadPart);
                    elapsed=(end.QuadPart-start.QuadPart)*1000000/frequency.QuadPart;
                }
            }
        }
        busy.clear();
        return elapsed;
    }
};
}
