// Compare identical synthetic exceptions using either Lab 4 or Lab 5 headers.
#define WIN32_LEAN_AND_MEAN
#include "cpu_lab.hpp"
#include <chrono>
#include <cstdio>
#include <cassert>
using namespace cpu_lab;
extern "C" void run(const float*,float*);
extern "C" char marker[],first[];
asm(".text\n.p2align 7\nrun:\n"
    "vmovups (%rcx),%xmm3\nvmovups 16(%rcx),%xmm4\nvmovups 32(%rcx),%xmm2\n"
    "marker: ud2\nfirst: .rept 4\nvfmadd231ps %xmm2,%xmm4,%xmm3\n.endr\n"
    "vmovups %xmm3,(%rdx)\nret\n");
static LONG CALLBACK test(EXCEPTION_POINTERS* p){
    if(p->ExceptionRecord->ExceptionAddress!=marker)return EXCEPTION_CONTINUE_SEARCH;
    auto record=*p->ExceptionRecord;record.ExceptionAddress=first;
    EXCEPTION_POINTERS mock{&record,p->ContextRecord};
    mock.ContextRecord->Rip=uintptr_t(first);return on_fault(&mock);
}
int main(){
    if(detect()==missing_avx)return 2;
    LONG64 stats[field_count]{};
    image=GetModuleHandleW(nullptr);counters=stats;batch_fma=true;
    auto h=AddVectoredExceptionHandler(1,test);assert(h);
    float v[12]={1,2,-3,4,5,6,7,8,1.003f,-0.02f,0.4f,3},out[4]{};
    using namespace std::chrono;
    for(int k=0;k<4;++k){
        auto start=steady_clock::now();
        for(int i=0;i<12000;++i)run(v,out);
        auto time=duration<double,std::micro>(steady_clock::now()-start).count();
        assert(out[3]==100 && stats[fmas]==48000*(k+1) && stats[exceptions]==12000*(k+1));
        if(k)std::printf("%.4f\n",time/48000);
    }
    RemoveVectoredExceptionHandler(h);
}
