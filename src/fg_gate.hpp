#pragma once
#include <cstdint>
namespace fg4 {
struct Sample {
    uint64_t now, id, presents, rebuilds;
    uintptr_t chain, context;
    uint32_t lastInput;
    bool enabled, foreground, toggle;
};
enum Phase { Unseen, NativeOff, Manual, Background, Stabilizing, Live };
struct Gate {
    bool initialized=false, manual=false, activity=false;
    Phase phase=Unseen;
    uint64_t since=0, lastProgress=0, lastID=0, lastPresent=0;
    uint32_t firstInput=0, good=0;
    Sample prev{};
    bool apply(const Sample& s) {
        if(s.foreground && s.toggle) manual=!manual;
        const bool changed=!initialized || prev.chain!=s.chain || prev.context!=s.context ||
            prev.rebuilds!=s.rebuilds || s.now-lastProgress>500;
        // A reconfiguration can see the present before the new ID or vice versa.
        // Consume each only once, without requiring both to change on the same call.
        const bool progress=initialized && s.id>lastID && s.presents>lastPresent;
        const bool gap=initialized && (s.id<prev.id || s.id-prev.id>1 || s.presents<prev.presents);
        initialized=true;
        prev=s;
        Phase reason=manual ? Manual : !s.enabled ? NativeOff : !s.foreground ? Background : Stabilizing;
        if(reason!=Stabilizing || changed || gap || (phase!=Stabilizing && phase!=Live)){
            since=lastProgress=s.now;lastID=s.id;lastPresent=s.presents;
            good=0; activity=false; firstInput=s.lastInput;
            phase=reason;
        }else{
            if(progress){
                lastProgress=s.now;lastID=s.id;lastPresent=s.presents;
            }
            if(phase==Stabilizing){
                if(s.lastInput && s.lastInput!=firstInput)activity=true;
                if(progress && good<32)++good;
                if(progress && good==32 && activity && s.now-since>=1500)phase=Live;
            }
        }
        // Never enable generation on a frame the game asked to skip.
        return phase==Live && s.enabled;
    }
};
}
