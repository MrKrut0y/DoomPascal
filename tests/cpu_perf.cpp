// Synthetic CPU benchmark. Build with -I src (or the Lab 2 headers for comparison).
#define WIN32_LEAN_AND_MEAN
#include "cpu_lab.hpp"
#include <cstdio>
#include <algorithm>
#include <cassert>
#include <chrono>
using namespace cpu_lab;
extern "C" void probe(const float*,float*);
extern "C" char fault_site[],test_site[];
asm(".text\nprobe:\n"
    "vmovups 16(%rcx),%xmm3\nvmovups 32(%rcx),%xmm4\n"
    "fault_site: ud2\n"
    "test_site: vfmadd213ps (%rcx),%xmm4,%xmm3\n"
    "vmovups %xmm3,(%rdx)\nret\n");
static LONG CALLBACK bridge(EXCEPTION_POINTERS *p){
    if(p->ExceptionRecord->ExceptionAddress!=fault_site)return EXCEPTION_CONTINUE_SEARCH;
    auto record=*p->ExceptionRecord;
    record.ExceptionAddress=test_site;
    EXCEPTION_POINTERS test{&record,p->ContextRecord};
    test.ContextRecord->Rip=uintptr_t(test_site);
    return on_fault(&test);
}
template<class F> void bench(const char* name,unsigned n,F fn){
    using namespace std::chrono;
    double samples[5];
    for(double& x:samples){
        auto start=steady_clock::now();
        for(unsigned i=0;i<n;i++)fn(i);
        x=duration<double,std::nano>(steady_clock::now()-start).count()/n;
    }
    std::sort(samples,samples+5);
    std::printf("%s: %.1f ns/op median\n",name,samples[2]);
}
int main(){
    LONG64 stats[field_count]{};
    image=GetModuleHandleW(nullptr);counters=stats;
    if(detect()==missing_avx)return 2;
    auto h=AddVectoredExceptionHandler(1,bridge);
    assert(h);
    float v[12]={1,2,-3,4,5,6,7,8,1.003f,-0.02f,0.4f,3},result[4]{};
    Op op;assert(decode(reinterpret_cast<unsigned char*>(test_site),5,op));
    Vec a,b,d;
    memcpy(a.v,v+8,16);memcpy(b.v,v,16);
    unsigned csr=0x1f80;volatile unsigned checksum=0;
    bench("FMA213PS arithmetic x4",200000,[&](unsigned i){
        memcpy(d.v,v+4,16);d.put(1,0x3f000000u+i);
        muladd<uint32_t>(op,d,a,b,csr);checksum^=d.get<unsigned>(i&3)^csr;
    });
    bench("Memory operand only",40000,[&](unsigned i){
        assert(readOperand(uintptr_t(v),d.v,16));checksum^=d.get<unsigned>(i&3);
    });
    bench("Full synthetic Windows exception + memory FMA213PS",20000,[&](unsigned){probe(v,result);});
    assert(stats[fmas]==100000 && result[3]==28 && !stats[bad_context] && !stats[unknown]);
    RemoveVectoredExceptionHandler(h);
    std::printf("PASS checksum %u\n",checksum);
}
