#include "../src/packed_fma.hpp"
#include <immintrin.h>
#include <random>
#include <cassert>
#include <cstdio>
#include <chrono>
using namespace cpu_lab;
__attribute__((target("fma"),noinline))
static void hw(Vec& d,const Vec& a,const Vec& b){
    __m128 x,y,z;
    memcpy(&x,a.v,16);memcpy(&y,b.v,16);memcpy(&z,d.v,16);
    auto v=_mm_fmadd_ps(x,y,z);
    memcpy(d.v,&v,16);
}
int main(){
    if(!__builtin_cpu_supports("fma"))return 2;
    auto orig=_mm_getcsr();
    std::mt19937 r(5195);
    Op op{};op.code=0xb8;op.width=op.bytes=16;
    Vec a{},b{},d{};
    unsigned used=0;
    for(unsigned t=0;t<500000;++t){
        for(auto v:{&a,&b,&d})for(unsigned j=0;j<4;++j){
            uint32_t x=r();
            if(t&1)x=(x&0x807fffff)|((110+r()%34)<<23);
            if(t%11==0 && j==0)x=0;
            v->put(j,x);
        }
        unsigned base=0x1f80|((t&2)<<5)|((t&4)<<13);
        unsigned csr=base;
        Vec got=d,expected=d;
        _mm_setcsr(base);
        hw(expected,a,b);
        unsigned flags=_mm_getcsr();
        _mm_setcsr(0x9fe0);
        bool fast=packed231(got,a,b,csr);
        assert(_mm_getcsr()==0x9fe0);
        if(!fast)muladd<uint32_t>(op,got,a,b,csr);
        used+=fast;
        for(unsigned code:{0x98u,0xa8u}){
            Vec check=code==0x98?a:b;
            Vec original=check;
            unsigned flags2=base;
            bool ok=packed_add(code,check,code==0x98?d:a,code==0x98?b:d,flags2);
            assert(_mm_getcsr()==0x9fe0);
            if(ok){
                assert(!memcmp(expected.v,check.v,16) && flags==flags2);
            }else assert(!memcmp(original.v,check.v,16) && flags2==base);
        }
        if(memcmp(expected.v,got.v,16) || (fast && flags!=csr)){
            std::printf("FAIL t=%u fast=%d flags=%x vs %x\n",t,int(fast),flags,csr);return 1;
        }
    }
    assert(used>200000);
    unsigned csr=0x1f80;
    a={};b={};d={};
    a.put(0,1.f);b.put(0,0x1p-24f);d.put(0,1.f);
    assert(!packed231(d,a,b,csr));
    for(auto mode:{0x3f80u,0x5f80u,0x7f80u,0u})assert(!packed231(d,a,b,mode));
    _mm_setcsr(orig);
    std::printf("PASS 2000000 lanes vs hardware, %u fast vectors, flags and midpoint fallback\n",used);
    for(auto v:{&a,&b,&d})for(unsigned j=0;j<4;++j)v->put(j,0.75f+(r()%1000)*0.001f);
    volatile uint32_t check=0;
    for(bool fast:{false,true}){
        auto start=std::chrono::steady_clock::now();
        for(unsigned i=0;i<500000;i++){
            Vec out=d;
            out.put(0,0x3f800000u+i);
            if(!fast||!packed231(out,a,b,csr))muladd<uint32_t>(op,out,a,b,csr);
            check^=out.get<uint32_t>(i&3);
        }
        std::printf("%s %.2f ns/vector checksum=%u\n",fast?"packed":"reference",std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count()/500000,check);
    }
}
