#define WIN32_LEAN_AND_MEAN
#define DOOM_COUNTERS_ONLY
#include <windows.h>
inline bool capture(){return false;}
#include "../src/rtstats.hpp"
#include <cassert>
#include <cstdio>
int main(){
    using namespace cpu_lab;
    LONG64 report[field_count]{};
    for(int ms:{-1,0,49,50,99,100,249,250,499,500,999,1000})
        rtstats::record_interval(report,ms*10000,10000000);
    for(int i=0;i<5;i++)assert(report[present_gaps_50+i]==9-2*i);
    assert(report[gap_ticks]==3746LL*10000);
    std::puts("PASS present gap thresholds and accumulated duration");
}
