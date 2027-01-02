#include "../src/fg_gate.hpp"
#include <cassert>
#include <cstdio>
using namespace fg4;
int main(){
    Gate g;
    Sample s{200,1,1,1,2,3,200,false,true,false};
    auto frame=[&](uint64_t dt=30){
        s.now+=dt;++s.id;++s.presents;
        return g.apply(s);
    };
    assert(!g.apply(s) && g.phase==NativeOff);
    s.enabled=true;
    assert(!frame());
    for(int i=0;i<60;i++)assert(!frame());
    // A live menu with advancing presentation alone cannot resume.
    s.lastInput++; assert(frame());
    s.enabled=false;assert(!frame() && g.phase==NativeOff);
    s.enabled=true;assert(!frame());s.lastInput++;
    for(int i=0;i<31;i++)assert(!frame(60));
    assert(frame(60));
    s.rebuilds++;assert(!frame());s.lastInput++;
    for(int i=0;i<49;i++)assert(!frame());
    assert(frame());
    s.chain++;assert(!frame());s.lastInput++;
    for(int i=0;i<55;i++){s.now+=35;++s.id;assert(!g.apply(s));}
    assert(g.good==0);s.lastInput++;
    for(int i=0;i<31;i++)assert(!frame(50));
    assert(frame());
    for(int i=0;i<18;i++){s.now+=30;++s.id;g.apply(s);}
    assert(g.phase==Stabilizing && !g.good);
    s.lastInput++;
    for(int i=0;i<32;i++){
        s.now+=25;++s.id;assert(!g.apply(s));
        s.now+=25;++s.presents;assert(g.apply(s)==(i==31));
    }
    s.toggle=true;assert(!frame() && g.phase==Manual);
    s.toggle=false;
    for(int i=0;i<90;i++)assert(!frame());
    s.toggle=true;assert(!frame());s.toggle=false;s.lastInput++;
    for(int i=0;i<49;i++)assert(!frame());
    assert(frame());
    assert(!frame(550));
    s.foreground=false;assert(!frame() && g.phase==Background);
    s.foreground=true;assert(!frame());
    s.lastInput++;for(int i=0;i<49;i++)assert(!frame());
    assert(frame());
    s.id+=2;assert(!frame());
    s.enabled=false;
    for(int i=0;i<90;i++)assert(!frame());
    puts("PASS native pauses, focus, manual hold, input, 32 samples, 1500 ms, no presents, frame gap and swapchain reset");
}
