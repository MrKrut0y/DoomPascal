// Compile twice with -I../cpu-lab10/src and -Isrc. UD2 markers stand in for
// missing FMA3 on a machine that has hardware FMA3 for a bitwise reference.
#define WIN32_LEAN_AND_MEAN
#include "cpu_lab.hpp"
#include <cassert>
#include <chrono>
#include <cstdio>
#include <random>
using namespace cpu_lab;
extern "C" void compute(const void*,void*,int,int);
extern "C" unsigned char start0[],start1[],resume1[],a0[],a1[],b1[],gap1[],native_gap[],end0[],end1[];
#define HEAD "vfmadd231ps %xmm2,%xmm1,%xmm0\n" \
             "vfmadd213ps 96(%rcx),%xmm0,%xmm1\n" \
             "vfmadd231ps %xmm1,%xmm2,%xmm0\n"
#define TAIL "vfmadd132ps 112(%rcx),%xmm1,%xmm0\n" \
             "vfmadd231ps %xmm0,%xmm0,%xmm0\n"
#define GAP "vmaxps %xmm2,%xmm0,%xmm0\n"
asm(".text\n.p2align 9\ncompute:\n"
    "vmovups (%rcx),%ymm0\nvmovups 32(%rcx),%ymm1\nvmovups 64(%rcx),%ymm2\n"
    "test %r8d,%r8d\njnz 1f\ntest %r9d,%r9d\njz a0\nstart0: ud2\na0:\n"
    HEAD TAIL "end0: jmp 2f\n"
    "1: test %r9d,%r9d\njz a1\nstart1: ud2\na1:\n"
    HEAD "gap1:\n" GAP "b1:\n" TAIL
    "end1:\n2: vmovups %ymm0,(%rdx)\nvmovups %ymm1,32(%rdx)\n"
    "vmovups %ymm2,64(%rdx)\nvstmxcsr 96(%rdx)\nvzeroupper\nret\n"
    "native_gap:\n" GAP "resume1: ud2\n");
static LONG CALLBACK marker(EXCEPTION_POINTERS* e){
    auto pc=e->ExceptionRecord->ExceptionAddress;
    if(pc!=start0 && pc!=start1 && pc!=resume1)return EXCEPTION_CONTINUE_SEARCH;
    auto rec=*e->ExceptionRecord;
    rec.ExceptionAddress=pc==start0?a0:pc==start1?a1:b1;
    auto& rip=e->ContextRecord->Rip;
    rip=uintptr_t(rec.ExceptionAddress);
    EXCEPTION_POINTERS mock{&rec,e->ContextRecord};
    auto result=on_fault(&mock);
    assert(result==EXCEPTION_CONTINUE_EXECUTION);
    if(rip==uintptr_t(gap1))rip=uintptr_t(native_gap);
    else assert(rip==uintptr_t(pc==start0?end0:end1));
    return result;
}
int main(int argc,char**){
    if(!__builtin_cpu_supports("fma"))return 2;
    const unsigned saved=_mm_getcsr();
    LONG64 stats[field_count]{};
    image=GetModuleHandleW(nullptr);counters=stats;batch_fma=true;
    auto h=AddVectoredExceptionHandler(1,marker);assert(h);
    alignas(4096) uint32_t data[32];
    uint32_t expected[25],out[25];
    std::mt19937 rnd(20);
    for(unsigned i=0;i<(argc>1?1000u:50000u);i++){
        for(auto& x:data){
            x=rnd();
            if(argc>1 || (i&2))x=(x&0x807fffff)|((110+rnd()%34)<<23);
        }
        unsigned csr=0x1f80|((i%8>=4)?((i>>3&3)<<13):0)|((i>>1&1)<<6)|((i>>2&1)<<15)|(i>>6&63);
        _mm_setcsr(csr);compute(data,expected,i&1,0);
        _mm_setcsr(csr);compute(data,out,i&1,1);
        if(std::memcmp(out,expected,sizeof out)){
            for(int j=0;j<25;j++)if(out[j]!=expected[j])
                std::printf("mismatch at %u slot %d: %08x vs %08x csr=%x\n",i,j,out[j],expected[j],csr);
            for(auto x:data)std::printf("%08x ",x);
            return 3;
        }
    }
    _mm_setcsr(saved);
    for(auto& x:data)x=0x3f101010;
    for(int variant=0;variant<2;variant++){
        auto count=stats[exceptions],ops=stats[fmas];
        auto start=std::chrono::steady_clock::now();
        for(int i=0;i<20000;i++)compute(data,out,variant,1);
        auto dt=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
        assert(stats[fmas]-ops==100000 && !stats[unknown] && !stats[bad_context]);
        std::printf("%d %lld %.4f\n",variant,stats[exceptions]-count,dt/20000);
    }
#ifdef PREVIEW
    assert(stats[block_ops] && stats[merged_reads] && stats[new_links]);
    std::printf("samples %lld %lld %lld\n",stats[block_ops],stats[merged_reads],stats[new_links]);
#endif
    RemoveVectoredExceptionHandler(h);
}
