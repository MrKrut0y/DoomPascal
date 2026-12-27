#pragma once
#include <cstdint>
#include <vector>

namespace rtprobe {
// SPIR-V 1.6 OpTraceRayKHR (4445), operand 3 = Cull Mask.
// Use only an existing unsigned 32-bit zero. Leave module size, IDs, layout,
// SBT selection, payload and the miss shader untouched.
inline unsigned mask(const uint32_t* code, size_t bytes, std::vector<uint32_t>& candidate){
    if(bytes<20 || bytes%4 || bytes>4194304 || code[0]!=0x07230203)return 0;
    const size_t end=bytes/4;
    uint32_t uintType=0, zero=0;
    bool raygen=false;
    unsigned changes=0;
    for(size_t i=5;i<end;){
        unsigned n=code[i]>>16,op=code[i]&65535;
        if(!n || n>end-i)return 0;
        if(op==15){ // OpEntryPoint
            if(n<4 || code[i+1]!=5313)return 0;
            raygen=true;
        }else if(op==21 && n==4 && code[i+2]==32 && code[i+3]==0){
            uintType=code[i+1];
        }else if(op==43 && n==4 && uintType && code[i+1]==uintType && !code[i+3]){
            zero=code[i+2];
        }else if(op==4445){
            if(n!=12 || !raygen || !zero || zero>=code[3])return 0;
            if(code[i+3]!=zero){
                if(!changes)candidate.assign(code,code+end);
                candidate[i+3]=zero;
                ++changes;
            }
        }
        i+=n;
    }
    return changes;
}
}
