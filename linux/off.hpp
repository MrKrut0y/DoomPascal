#pragma once
#include <cstdarg>
// Route commands through the next layer for this particular device. A GIPA
// pointer may also be called with a different GPU, so check at invocation.
namespace dp {
template<class Fn,class First,class...Args>
auto next(const char* name,First first,Args...args){
    auto state=lookup(devices,first);
    auto fn=state.get?reinterpret_cast<Fn>(state.get(state.handle,name)):nullptr;
    if(!fn){fprintf(stderr,"DoomPascal: missing device command %s\n",name);_exit(73);}
    return fn(first,args...);
}
template<auto Fn>struct Route;
template<class R,class First,class...Args,R(*Fn)(First,Args...)>
struct Route<Fn>{
    template<const char* Name>
    static R call(First first,Args...args){
        if(lookup(devices,first).mode==off)return Fn(first,args...);
        return next<decltype(Fn)>(Name,first,args...);
    }
};
}
namespace rtstats {
enum Counter {trace,blas,tlas,asIndirect,other,rayModules,count};
inline std::atomic<unsigned long long> totals[count]{};
inline void add(Counter c){++totals[c];}
}
static void record(const char* text,...){
    va_list args;va_start(args,text);vfprintf(stderr,text,args);va_end(args);fputc('\n',stderr);
}
#define ExitProcess(code) _exit(code)
#include "../src/amd.hpp"
#undef ExitProcess
