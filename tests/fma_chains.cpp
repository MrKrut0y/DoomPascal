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
    "sequence: .rept 34\nvfmadd231ps %xmm0,%xmm0,%xmm0\n.endr\n"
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
    test(sequence,90,18);
    test(sequence,170,31);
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
    // Legacy SSE never clears the high half. Distinguish MOVSS reg and mem.
    unsigned char scalar[]={0xf3,0x45,0x0f,0x10,0xc1};
    auto xmm=c.FltSave.XmmRegisters;
    high[8].Low=123;
    xmm[8].High=456;xmm[9].Low=42;
    assert(decode_gap(scalar,sizeof scalar,gap) && run_gap(c,high,gap));
    assert(high[8].Low==123 && xmm[8].High==456 && xmm[8].Low==42);
    unsigned char load[]={0xf3,0x47,0x0f,0x10,0x44,0x8a,0x04};
    c.R10=uintptr_t(data);c.R9=2;data[12]=27;
    for(unsigned i=0;i<sizeof load;++i)assert(!decode_gap(load,i,gap));
    assert(decode_gap(load,sizeof load,gap) && run_gap(c,high,gap));
    assert(high[8].Low==123 && xmm[8].High==0 && xmm[8].Low==27);
    unsigned char aligned_sse[]={0x0f,0x28,0x18};
    c.Rax=uintptr_t(data+1);before=c.Rip;
    assert(decode_gap(aligned_sse,3,gap) && !run_gap(c,high,gap) && c.Rip==before);
    const unsigned char store[]={0x0f,0x11,0x18},branch[]={0x75,0x00,0x00};
    assert(!decode_gap(store,3,gap) && !decode_gap(branch,3,gap));
    const unsigned char shuffle[]={0x0f,0xc6,0xc1};
    assert(!decode_gap(shuffle,3,gap));
    const unsigned char tail[]={0x0f,0x28,0xc1,0x0f,0x11,0x18,0xc4,0xe2,0x59,0xb8,0xdc};
    ChainState chain{high};
    c.Rip=uintptr_t(tail);xmm[0].Low=1;xmm[1].Low=2;
    assert(!adjacent(c,sizeof tail,nullptr,&chain) && c.Rip==uintptr_t(tail) && xmm[0].Low==1);
    const unsigned char unsafe[]={0x0f,0x10,0x18,0xc4,0xe2,0x59,0xb8,0xdc};
    c.Rip=uintptr_t(unsafe);c.Rax=0;
    assert(!adjacent(c,sizeof unsafe,nullptr,&chain) && c.Rip==uintptr_t(unsafe) && !chain.sse_links);
    // A replay must read new data even when the code is unchanged.
    alignas(16) unsigned char fixture[]={0x0f,0x10,0x18,0xc4,0xe2,0x59,0xb8,0xdc};
    auto addr=uintptr_t(fixture);
    image=GetModuleHandleW(nullptr);
    Sample sampled;
    xmm[4]={};
    for(unsigned i=1;i<=2;++i){
        c.Rax=uintptr_t(data);c.Rip=addr;
        float value=float(i);
        std::memcpy(data,&value,4);
        assert(adjacent(c,sizeof fixture,&sampled,&chain,true)==1);
        assert(!std::memcmp(xmm+3,&value,4) && c.Rip==addr+sizeof fixture);
    }
    assert(sampled.plans==1);
    c.Rip=addr;c.Rax=0;
    assert(!adjacent(c,sizeof fixture,&sampled,&chain,true) && c.Rip==addr && sampled.plans==2);
    c.Rax=uintptr_t(data);
    assert(!adjacent(c,7,&sampled,&chain,true) && c.Rip==addr);
    fixture[3]=0x90;
    assert(!adjacent(c,sizeof fixture,&sampled,&chain,true) && c.Rip==addr && sampled.plans==2);
    c.Rip=uintptr_t(finish);
    return EXCEPTION_CONTINUE_EXECUTION;
}
int main(){
    assert(detect()!=missing_avx);
    auto h=AddVectoredExceptionHandler(1,probe);
    assert(h);check_chain();RemoveVectoredExceptionHandler(h);
    std::puts("PASS disabled, limit, boundary, truncated, non-FMA, single step, invalid operand, replay, changed bytes and fresh data");
}
