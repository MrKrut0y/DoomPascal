#pragma once
#include <vector>
#include <cstdint>
#include <cstddef>

namespace native_rt {
// OpRayQueryInitializeKHR (4473) operand 4 is a 32-bit cull mask.
// Reuse an existing global uint32 zero. Do not change OpTraceRayKHR,
// specialization constants, FP16, execution modes or the module interface.
struct Result { unsigned sites=0; bool skipped=false; };
inline Result reduce(const uint32_t* w, size_t bytes, std::vector<uint32_t>& out){
    if(!w || bytes<20 || bytes%4 || bytes>4194304 || w[0]!=0x07230203 || w[4])return {};
    const size_t end=bytes/4;
    bool query=false;
    uint32_t type=0,zero=0;
    unsigned edits=0;
    for(size_t i=5;i<end;){
        unsigned n=w[i]>>16,op=w[i]&65535;
        if(!n || n>end-i)return {0,true};
        if(op==17 && n==2 && w[i+1]==4472)query=true;
        if(op==14 && !query)return {};
        if(op==21 && n==4 && w[i+2]==32 && !w[i+3])type=w[i+1];
        if(op==43 && n==4 && type && w[i+1]==type && !w[i+3])zero=w[i+2];
        if(op==4473){
            if(!query || n!=9 || !zero || zero>=w[3])return {0,true};
            if(w[i+4]!=zero){
                if(!edits)out.assign(w,w+end);
                out[i+4]=zero;
                ++edits;
            }
        }
        i+=n;
    }
    return {edits,false};
}
}
