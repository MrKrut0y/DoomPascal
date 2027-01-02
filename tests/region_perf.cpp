// Isolate the cost of querying the start of a long, contiguous read-only mapping.
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <chrono>
#include <algorithm>
int main(){
    using namespace std::chrono;
    constexpr size_t size=128u<<20;
    auto bytes=static_cast<char*>(VirtualAlloc(nullptr,size,MEM_RESERVE|MEM_COMMIT,PAGE_READONLY));
    assert(bytes);
    for(size_t n:{size_t(4096),size_t(1<<20),size_t(16<<20),size}){
        double times[5];
        MEMORY_BASIC_INFORMATION info{};
        for(auto& t:times){
            auto start=steady_clock::now();
            for(int i=0;i<200;++i)assert(VirtualQuery(bytes+size-n,&info,sizeof(info)));
            t=duration<double,std::micro>(steady_clock::now()-start).count()/200;
        }
        std::sort(times,times+5);
        std::printf("VirtualQuery %zu KiB: %.3f us\n",size_t(info.RegionSize/1024),times[2]);
    }
    VirtualFree(bytes,0,MEM_RELEASE);
}
