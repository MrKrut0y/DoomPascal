#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cassert>
#include <cstdio>
using namespace cpu_lab;
int main(){
    if(detect()==missing_avx)return 2;
    CONTEXT c{};
    c.ContextFlags=CONTEXT_FULL;
    M128A high[16]{};
    ChainState chain{high};
    Sample sample;
    c.MxCsr=c.FltSave.MxCsr=0x1f80;
    alignas(4096) float values[2048]{};
    Plan p{};
    p.steps=8;
    for(unsigned i=0;i<8;i++){
        auto& o=p.step[i].op;
        o.kind=Kind::fma;o.code=0xa8;o.size=6;o.memory=true;
        o.bytes=o.width=16;o.base=1;o.disp=16*i;o.dst=i;o.lhs=10;
    }
    auto reset=[&](float* src){
        c.Rip=4096;c.Rcx=uintptr_t(src);
        for(unsigned j=0;j<32;j++)src[j]=float(j+3);
    };
    auto check=[&](float* src){
        reset(src);
        assert(replay(c,chain,&sample,p)==8 && c.Rip==4096+48);
        assert(!std::memcmp(src,c.FltSave.XmmRegisters,128));
    };
    compile_blocks(p);
    assert(p.step[0].run==8 && p.step[0].loads==8);
    check(values+1);
    assert(sample.compiled==8 && sample.saved_reads==7);
    check(values+1020);
    assert(sample.compiled==8 && sample.saved_reads==7);
    c.Rcx=0;
    auto pc=c.Rip;
    assert(!replay(c,chain,&sample,p) && c.Rip==pc);
    c.MxCsr=0x1f00;
    reset(values);
    assert(!replay(c,chain,&sample,p) && c.Rip==4096);
    c.MxCsr=0x3f80;
    check(values);
    assert(sample.compiled==8 && sample.saved_reads==7);
    c.MxCsr=0x1f80;
    // A readable first vector, followed by an inaccessible page. Commit
    // precisely the first instruction and leave the second for the CPU.
    auto mem=static_cast<char*>(VirtualAlloc(nullptr,8192,MEM_RESERVE,PAGE_NOACCESS));
    assert(mem && VirtualAlloc(mem,4096,MEM_COMMIT,PAGE_READWRITE));
    c.Rcx=uintptr_t(mem+4080);c.Rip=4096;
    assert(replay(c,chain,&sample,p)==1 && c.Rip==4102);
    ReadWindow w{};
    unsigned char out[16]{};
    c.Rsp=0;
    assert(w.load(c,uintptr_t(mem+10),out,16) && w.checked==1);
    mem[10]=37;
    assert(w.load(c,uintptr_t(mem+10),out,16) && w.quick==1 && out[0]==37);
    assert(!w.load(c,uintptr_t(mem+4090),out,16));
    // A validated page may become unreadable. Check the SEH boundary.
    DWORD oldProtect;
    assert(VirtualProtect(mem,4096,PAGE_NOACCESS,&oldProtect));
    out[0]=29;
    assert(!w.load(c,uintptr_t(mem+10),out,16) && out[0]==29);
    assert(!w.load(c,UINTPTR_MAX-8,out,16));
    assert(VirtualFree(mem,0,MEM_RELEASE));
    for(unsigned i=0;i<5;i++){
        auto old=p.step[1];
        auto& s=p.step[1];
        if(i==0)s.op.disp=0;
        if(i==1)s.op.base=16;
        if(i==2)s.op.index=7;
        if(i==3)s.count=1;
        if(i==4)s.op.code=0xb9;
        compile_blocks(p);
        assert(!p.step[0].run);
        p.step[1]=old;
    }
    std::puts("PASS blocks, checked loads, page boundaries, fault position, MXCSR and incompatible layouts");
}
