#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cassert>
#include <cstdio>
#include <random>
using namespace cpu_lab;

// Use a single live lane to check its individual sticky flags. Force exact
// hardware instructions, including immediate vs MXCSR-directed rounding.
static unsigned long long checks;
static void check(uint32_t input,unsigned rc,uint32_t base,bool expand=false){
    auto v=_mm_cvtsi32_si128(int(input));
    const unsigned saved=_mm_getcsr();
    _mm_setcsr(base);
    if(expand)asm volatile("vcvtph2ps %0,%0":"+x"(v)::"memory");
    else switch(rc){
        case 0:asm volatile("vcvtps2ph $0,%0,%0":"+x"(v)::"memory");break;
        case 1:asm volatile("vcvtps2ph $1,%0,%0":"+x"(v)::"memory");break;
        case 2:asm volatile("vcvtps2ph $2,%0,%0":"+x"(v)::"memory");break;
        case 3:asm volatile("vcvtps2ph $3,%0,%0":"+x"(v)::"memory");break;
        default:asm volatile("vcvtps2ph $255,%0,%0":"+x"(v)::"memory");break;
    }
    const auto flags=_mm_getcsr();
    _mm_setcsr(saved);
    const uint32_t expected=_mm_cvtsi128_si32(v);
    uint32_t csr=base;
    auto got=expand?expand_half(uint16_t(input),csr):pack_half(input,rc<4?rc:(base>>13)&3,csr);
    if(got!=expected || csr!=flags){
        std::printf("FAIL expand=%d input=%08x rc=%u base=%x result=%x/%x flags=%x/%x\n",
                    expand,input,rc,base,got,expected,csr,flags);
        std::exit(1);
    }
    ++checks;
}
int main(){
    if(!__builtin_cpu_supports("f16c"))return 2;
    std::mt19937 rnd(2600);
    for(unsigned mode=0;mode<4;mode++){
        unsigned csr=0x1f80|(mode<<13);
        for(unsigned h=0;h<65536;h++)check(h,0,csr|((mode&1)*64)|((mode>>1)*32768),true);
        for(unsigned sign:{0u,0x80000000u}){
            for(unsigned x=0x387fa000;x<=0x38800003;x++)check(sign|x,mode,csr);
            for(unsigned x=0x477fc000;x<=0x47800003;x++)check(sign|x,mode,csr);
            for(unsigned x:{0u,1u,0x7fffffu,0x800000u,0x32ffffffu,0x33000000u,
                            0x33000001u,0x337fffffu,0x33800000u,0x7f800000u,0x7fbfffffu,0x7fffffffu})
                for(unsigned bits:{0u,64u,32768u,32832u})check(sign|x,4,csr|bits);
        }
        for(unsigned i=0;i<250000;i++){
            uint32_t x=rnd(),state=csr|((i&1)<<6)|((i&2)<<14);
            if(i%7==0)state|=rnd()&63;
            check(x,4,state);
            check(x,(mode+1)%4,state);
        }
    }
    std::printf("PASS %llu hardware comparisons including flags and all 65536 half inputs\n",checks);
    unsigned char orig[]={0xc4,0xe3,0x79,0x1d,0xc0,0x00};
    Op op{};
    for(unsigned n=0;n<6;n++)assert(!decode(orig,n,op));
    for(unsigned bit:{1u,2u,8u,16u,32u,64u,128u}){
        orig[2]^=bit;assert(!decode(orig,6,op));orig[2]^=bit;
    }
    CONTEXT c{};
    M128A hi[16]{};
    c.Rip=4096;c.MxCsr=0x1f80;
    auto mem=static_cast<unsigned char*>(VirtualAlloc(nullptr,8192,MEM_RESERVE,PAGE_NOACCESS));
    assert(mem && VirtualAlloc(mem,4096,MEM_COMMIT,PAGE_READWRITE));
    // Address with base, index, scale and displacement, followed by imm8.
    unsigned char dst[]={0xc4,0xe3,0x7d,0x1d,0x44,0x91,0x03,0xff};
    assert(decode(dst,sizeof dst,op) && op.memory && op.imm==255 && op.size==8);
    c.Rcx=uintptr_t(mem);c.Rdx=3;
    std::memset(mem,0xa5,4096);
    assert(convert_half(c,op,hi,XSTATE_MASK_AVX));
    for(int i=0;i<4096;i++)assert(mem[i]==(i>=15 && i<31?0:0xa5));
    auto pc=c.Rip;
    c.Rcx+=4073;
    assert(!convert_half(c,op,hi,XSTATE_MASK_AVX) && c.Rip==pc && mem[4095]==0xa5);
    c.Rcx=uintptr_t(mem);c.Rdx=32;
    c.MxCsr=0x1f00;
    assert(!convert_half(c,op,hi,XSTATE_MASK_AVX) && c.Rip==pc && mem[131]==0xa5);
    c.MxCsr=0x1f80;
    DWORD old{};
    assert(VirtualProtect(mem,4096,PAGE_READONLY,&old));
    assert(!convert_half(c,op,hi,XSTATE_MASK_AVX) && c.Rip==pc && mem[131]==0xa5);
    unsigned char src[]={0xc4,0xe2,0x79,0x13,0x01};
    assert(decode(src,sizeof src,op) && op.kind==Kind::ph2ps && op.bytes==8);
    c.Rcx=uintptr_t(mem+4089);
    assert(!convert_half(c,op,hi,XSTATE_MASK_AVX) && c.Rip==pc);
    c.Rcx=uintptr_t(mem+4088);
    assert(convert_half(c,op,hi,XSTATE_MASK_AVX) && c.Rip==pc+sizeof src);
    assert(VirtualFree(mem,0,MEM_RELEASE));
    std::puts("PASS invalid encodings, indexed store, page bounds, read-only and unmasked FP");
}
