#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cassert>
#include <cstdio>
#include <thread>
#include <vector>
using namespace cpu_lab;
alignas(4096) static unsigned char fixture[512*1024]{};
static const unsigned char bytes[]={0xc4,0xe2,0x59,0xa8,0x1c,0x01};
int main(){
    auto owner=GetModuleHandleW(nullptr);
    Op op{};
    assert(decode(bytes,sizeof bytes,op));
    auto p=fixture;
    memcpy(p,bytes,6);
    for(DWORD mode:{PAGE_EXECUTE_READWRITE,PAGE_READONLY,PAGE_EXECUTE_WRITECOPY,PAGE_EXECUTE_READ|PAGE_GUARD}){
        remember(p,owner,mode,bytes,op);assert(!lookup(p,owner));
    }
    memcpy(p+4091,bytes,6);assert(remember(p+4091,owner,PAGE_EXECUTE_READ,bytes,op,5)==Fill::boundary);
    assert(!lookup(p+4091,owner));
    assert(remember(p+4091,owner,PAGE_EXECUTE_READ,bytes,op,6)==Fill::split);
    assert(lookup(p+4091,owner));
    p[4096]^=1;assert(!lookup(p+4091,owner));p[4096]^=1;
    assert(lookup(p+4091,owner));
    remember(p,owner,PAGE_EXECUTE_READ,bytes,op);
    assert(lookup(p,owner) && !lookup(p,GetModuleHandleW(L"kernel32.dll")));
    for(unsigned j=0;j<6;++j){p[j]^=1;assert(!lookup(p,owner));p[j]^=1;}
    for(int n=0;n<512;++n)memcpy(p+8192+n*8,bytes,6);
    std::vector<std::thread> threads;
    std::atomic<unsigned> start{0};
    for(int i=0;i<8;i++)threads.emplace_back([&](){
        start.fetch_add(1);while(start.load()!=8)std::this_thread::yield();
        for(unsigned i=0;i<50000;++i){
            auto q=p+8192+8*(i%512);
            remember(q,owner,PAGE_EXECUTE_READ,bytes,op);
            auto cached=lookup(q,owner);
            if(cached)assert(cached->kind==Kind::fma && cached->code==0xa8 && cached->size==6 && cached->lhs==4);
        }
    });
    for(auto& t:threads)t.join();
    for(unsigned j=0;j<65536;++j){
        auto q=p+j*8;
        if(j==511 || (j>=1 && j<1024))continue;
        memcpy(q,bytes,6);remember(q,owner,PAGE_EXECUTE_READ,bytes,op);
    }
    assert(lookup(p,owner));
    assert(remember(p,owner,PAGE_EXECUTE_READ,bytes,op)==Fill::existing);
    assert(remember(p,owner,PAGE_EXECUTE_READ,bytes,Op{})==Fill::ineligible);
    auto changed=op;changed.size--;
    assert(remember(p,owner,PAGE_EXECUTE_READ,bytes,changed)==Fill::changed);
    unsigned misses=0;
    for(unsigned j=1024;j<65536;++j)if(!lookup(p+j*8,owner))++misses;
    assert(misses>10000);
    std::printf("Cache stress: %u hits out of 64512 sites\n",64512-misses);
    std::puts("PASS changed bytes, image, protections, page end, eight concurrent threads, saturation");
}
