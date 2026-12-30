// Exercise the chain limits in a real Windows exception context.
#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cassert>
#include <cstdio>
using namespace cpu_lab;
extern "C" char entry_point,sequence[],finish[],bad_read[];
extern "C" void check_chain();
asm(".text\ncheck_chain:\n"
    "vxorps %xmm0,%xmm0,%xmm0\n"
    "entry_point: ud2\n"
    "sequence: .rept 18\nvfmadd231ps %xmm0,%xmm0,%xmm0\n.endr\n"
    "finish: ret\n"
    "bad_read: vfmadd231ps (%rax),%xmm0,%xmm0\nret\n");
static LONG CALLBACK probe(EXCEPTION_POINTERS* e){
    if(e->ExceptionRecord->ExceptionAddress!=&entry_point)return EXCEPTION_CONTINUE_SEARCH;
    auto& c=*e->ContextRecord;
    auto test=[&](char* code,unsigned size,unsigned expected){
        c.Rip=uintptr_t(code);
        assert(adjacent(c,size)==expected);
        assert(c.Rip==uintptr_t(code)+expected*5);
    };
    test(sequence,90,0);
    batch_fma=true;
    test(sequence,90,15);
    test(sequence,14,2);
    test(sequence,4,0);
    test(sequence+80,11,2);
    c.EFlags|=0x100;test(sequence,10,0);c.EFlags&=~0x100u;
    c.Rax=0;test(bad_read,5,0);
    const unsigned char aligned[]={0xc5,0xf8,0x28,0x18}; // vmovaps xmm3,[rax]
    GapOp gap;
    assert(decode_gap(aligned,4,gap));
    alignas(16) char data[32]{};
    M128A high[16]{};
    auto before=c.Rip;
    c.Rax=uintptr_t(data+1);
    assert(!run_gap(c,high,gap) && c.Rip==before);
    c.Rax=uintptr_t(data);
    assert(run_gap(c,high,gap) && c.Rip==before+4);
    c.Rip=uintptr_t(finish);
    return EXCEPTION_CONTINUE_EXECUTION;
}
int main(){
    assert(detect()!=missing_avx);
    auto h=AddVectoredExceptionHandler(1,probe);
    assert(h);check_chain();RemoveVectoredExceptionHandler(h);
    std::puts("PASS disabled, limit, boundary, truncated, non-FMA, single step and invalid operand");
}
