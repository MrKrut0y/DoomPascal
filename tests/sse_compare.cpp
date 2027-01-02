// Compare -I../cpu-lab9/src and -Isrc with and without -DEXTENDED_GAPS.
// The same instruction stream is visible to both versions. If the handler
// returns early, run the remaining SSE natively and trap at the next FMA.
#define WIN32_LEAN_AND_MEAN
#include "cpu_lab.hpp"
#include <cassert>
#include <chrono>
#include <cstdio>
using namespace cpu_lab;
extern "C" char begin_test,second_test,third_test,start1[],start2[],start3[],
                gap1[],gap2[],replay1[],replay2[],done[];
extern "C" void exercise(float*,float*);
#ifdef EXTENDED_GAPS
#define GAP1 "movdqa %xmm3,%xmm2\npshufd $27,%xmm2,%xmm2\nmulps %xmm4,%xmm2\n"
#define GAP2 "movups (%rcx),%xmm5\nmovaps %xmm5,%xmm1\nmovss %xmm2,%xmm1\naddss %xmm5,%xmm1\naddps %xmm2,%xmm5\nmovss %xmm1,%xmm5\n"
#else
#define GAP1 "movaps %xmm3,%xmm2\nshufps $27,%xmm2,%xmm2\nmulps %xmm4,%xmm2\n"
#define GAP2 "movups (%rcx),%xmm5\naddps %xmm2,%xmm5\n"
#endif
asm(".text\n.p2align 8\nexercise:\n"
    "vmovups (%rcx),%ymm3\nvmovups 32(%rcx),%ymm4\n"
    "begin_test: ud2\n"
    "start1: vfmadd231ps %xmm4,%xmm4,%xmm3\n"
    "gap1: " GAP1
    "start2: vfmadd231ps %xmm2,%xmm4,%xmm3\n"
    "gap2: " GAP2
    "start3: vfmadd213ps (%rcx),%xmm5,%xmm3\n"
    "done: vmovups %ymm3,(%rdx)\nvzeroupper\nret\n"
    "replay1: " GAP1 "second_test: ud2\n"
    "replay2: " GAP2 "third_test: ud2\n");
static LONG CALLBACK fixture(EXCEPTION_POINTERS* e){
    auto rec=*e->ExceptionRecord;
    auto addr=rec.ExceptionAddress;
    if(rec.ExceptionCode!=EXCEPTION_ILLEGAL_INSTRUCTION ||
       (addr!=&begin_test && addr!=&second_test && addr!=&third_test))
        return EXCEPTION_CONTINUE_SEARCH;
    rec.ExceptionAddress=addr==&begin_test?start1:addr==&second_test?start2:start3;
    auto& rip=e->ContextRecord->Rip;
    rip=uintptr_t(rec.ExceptionAddress);
    EXCEPTION_POINTERS event{&rec,e->ContextRecord};
    assert(on_fault(&event)==EXCEPTION_CONTINUE_EXECUTION);
    if(rip==uintptr_t(gap1))rip=uintptr_t(replay1);
    else if(rip==uintptr_t(gap2))rip=uintptr_t(replay2);
    else assert(rip==uintptr_t(done));
    return EXCEPTION_CONTINUE_EXECUTION;
}
int main(){
    LONG64 report[field_count]{};
    counters=report;image=GetModuleHandleW(nullptr);batch_fma=true;
    auto h=AddVectoredExceptionHandler(1,fixture);assert(h);
    for(unsigned t=0;t<4096;++t){
        float data[16]{},out[8]{},a[4]{};
        for(unsigned j=0;j<4;++j){
            data[j]=float(1+(t+j)%8);
            data[j+8]=float(1+(t*3+j)%5);
            a[j]=data[j]+data[j+8]*data[j+8];
        }
        exercise(data,out);
        for(unsigned j=0;j<4;++j){
            float b=a[3-j]*data[j+8];
            assert(out[j]==(a[j]+b*data[j+8])*(data[j]+b)+data[j]);
            assert(out[j+4]==0);
        }
    }
    RemoveVectoredExceptionHandler(h);
    assert(report[fmas]==12288 && !report[bad_context] && !report[unknown]);
#ifdef EXPECT_EXTENDED
    assert(report[exceptions]==4096 && report[extended_links]==8192);
#endif
    std::printf("PASS FMA=%lld calls=%lld grouped=%lld\n",report[fmas],report[exceptions],report[batched]);
#ifdef CPU_BENCH
    h=AddVectoredExceptionHandler(1,fixture);assert(h);
    float v[16]={1,2,3,4,0,0,0,0,2,2,2,2},out[8]{};
    for(int i=0;i<5;i++){
        LONG64 ticks0=report[ticks],s0=report[timed],m0=report[math_ticks];
        auto start=std::chrono::steady_clock::now();
        for(unsigned j=0;j<60000;j++)exercise(v,out);
        auto dt=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
        LARGE_INTEGER freq{};QueryPerformanceFrequency(&freq);
        double unit=1e6/(freq.QuadPart*(report[timed]-s0));
        assert(out[0]==(5+16*2)*17+1);
        std::printf("us/chain %.5f handler %.5f math %.5f\n",dt/60000,
                    (report[ticks]-ticks0)*unit,(report[math_ticks]-m0)*unit);
    }
    RemoveVectoredExceptionHandler(h);
#endif
}
