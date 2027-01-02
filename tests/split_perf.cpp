// Build against each set of headers with -I src. Synthetic Windows exceptions only.
#define WIN32_LEAN_AND_MEAN
#include "cpu_lab.hpp"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdio>
using namespace cpu_lab;
extern "C" char marker7[],split7[];
extern "C" void run_split(float*);
asm(".text\n.p2align 12\n.fill 4088,1,0x90\n"
    "run_split: vxorps %xmm0,%xmm0,%xmm0\n"
    "marker7: ud2\nsplit7: vfmadd231ps %xmm0,%xmm0,%xmm0\n"
#ifdef CHAIN_SPLIT
    "vfmadd231ps %xmm0,%xmm0,%xmm0\n"
#endif
    "vmovups %xmm0,(%rcx)\nret\n");
static LONG CALLBACK test(EXCEPTION_POINTERS* p){
    if(p->ExceptionRecord->ExceptionAddress!=marker7)return EXCEPTION_CONTINUE_SEARCH;
    auto record=*p->ExceptionRecord;record.ExceptionAddress=split7;
    EXCEPTION_POINTERS mock{&record,p->ContextRecord};
    mock.ContextRecord->Rip=uintptr_t(split7);
    return on_fault(&mock);
}
int main(){
    if(detect()==missing_avx)return 2;
    assert(page_left(uintptr_t(split7))<5);
    LONG64 stats[field_count]{};
    image=GetModuleHandleW(nullptr);counters=stats;batch_fma=true;
    auto h=AddVectoredExceptionHandler(1,test);assert(h);
    double samples[5];
    float v[4]={1,2,3,4};
    using namespace std::chrono;
    for(auto& us:samples){
        auto start=steady_clock::now();
        for(int i=0;i<10000;++i)run_split(v);
        us=duration<double,std::micro>(steady_clock::now()-start).count()/10000;
    }
    RemoveVectoredExceptionHandler(h);
    std::sort(samples,samples+5);
    assert(!stats[unknown] && !stats[bad_context]);
#ifdef CHAIN_SPLIT
    if(stats[fmas]!=100000 || stats[batched]!=50000){
        std::printf("FAIL grouped %lld of 50000 split pairs\n",stats[batched]);
        return 3;
    }
#else
    assert(stats[fmas]==50000);
#endif
    for(float x:v)assert(x==0);
    std::printf("PASS split FMA: %lld cache hits in 50000 calls, median %.3f us/op\n",
        stats[cache_hits],samples[2]);
}
