// Compare the interpreted operations with their native AVX/SSE results.
#define WIN32_LEAN_AND_MEAN
#include "../src/register_gap.hpp"
#include <cassert>
#include <cstdio>
#include <random>
using namespace cpu_lab;
extern "C" void hardware(const void*,void*);
extern "C" unsigned char begin_gap[],end_gap[];
asm(".text\nhardware:\n"
    "vmovups (%rcx),%ymm0\nvmovups 32(%rcx),%ymm1\nvmovups 64(%rcx),%ymm2\n"
    "vmovups 96(%rcx),%ymm3\nvmovups 128(%rcx),%ymm4\nvmovups 160(%rcx),%ymm5\n"
    "begin_gap:\n"
    "movsldup %xmm1,%xmm0\nmovshdup %xmm2,%xmm3\n"
    "mulss %xmm0,%xmm3\nsubss 4(%rcx),%xmm3\naddss %xmm3,%xmm0\n"
    "vmovss %xmm0,%xmm2,%xmm1\nvmulss %xmm3,%xmm1,%xmm1\n"
    "vsubss 12(%rcx),%xmm1,%xmm1\nvaddss %xmm0,%xmm1,%xmm1\n"
    "movdqu 4(%rcx),%xmm2\npshufd $27,%xmm2,%xmm2\n"
    "pxor %xmm1,%xmm2\npandn %xmm3,%xmm2\npor %xmm1,%xmm2\npand %xmm0,%xmm2\n"
    "vmovsldup %xmm2,%xmm4\nvmovshdup %xmm1,%xmm5\n"
    "vpandn %xmm4,%xmm5,%xmm4\nvpor %xmm2,%xmm4,%xmm4\n"
    "vpxor %xmm0,%xmm4,%xmm4\nvpand %xmm1,%xmm4,%xmm4\n"
    "end_gap:\n"
    "vmovups %ymm0,(%rdx)\nvmovups %ymm1,32(%rdx)\nvmovups %ymm2,64(%rdx)\n"
    "vmovups %ymm3,96(%rdx)\nvmovups %ymm4,128(%rdx)\nvmovups %ymm5,160(%rdx)\nvzeroupper\nret\n");
int main(){
    alignas(32) unsigned char in[192],out[192];
    std::mt19937 gen(10);
    for(unsigned i=0;i<4096;i++){
        for(auto& val:in)val=gen();
        CONTEXT ctx{};
        M128A high[16]{};
        auto regs=ctx.FltSave.XmmRegisters;
        for(int j=0;j<6;j++){
            std::memcpy(regs+j,in+j*32,16);
            std::memcpy(high+j,in+j*32+16,16);
        }
        ctx.Rcx=uintptr_t(in);
        ctx.Rip=uintptr_t(begin_gap);
        ctx.MxCsr=0x1f80|((i%4)<<13);
        auto orig=_mm_getcsr();
        _mm_setcsr(ctx.MxCsr);
        hardware(in,out);
        auto flags=_mm_getcsr();
        _mm_setcsr(orig);
        while(ctx.Rip<uintptr_t(end_gap)){
            auto p=reinterpret_cast<unsigned char*>(ctx.Rip);
            GapOp g{};
            assert(decode_gap(p,uintptr_t(end_gap)-ctx.Rip,g));
            for(unsigned n=0;n<g.size;n++)assert(!decode_gap(p,n,g));
            assert(decode_gap(p,uintptr_t(end_gap)-ctx.Rip,g));
            assert(run_gap(ctx,high,g));
        }
        assert(ctx.Rip==uintptr_t(end_gap) && ctx.MxCsr==flags);
        for(int j=0;j<6;j++){
            assert(!std::memcmp(regs+j,out+j*32,16));
            assert(!std::memcmp(high+j,out+j*32+16,16));
        }
    }
    GapOp g{};
    const unsigned char store[]={0xc5,0xf8,0x11,0x18},rev[]={0x0f,0x29,0xd1};
    assert(!decode_gap(store,sizeof(store),g));
    assert(decode_gap(rev,sizeof(rev),g) && g.operand.dst==1 && g.operand.rhs==2);
    std::puts("PASS 4096 native vs emulated SSE/AVX sequences, upper halves, MXCSR, truncation and store rejection");
}
