#pragma once
#include <windows.h>
#include "vector_op.hpp"
namespace cpu_lab {
// A gap may contain at most two VEX.128 register-only instructions with
// no arithmetic flags, memory access or control flow. No native code is emitted.
struct GapOp {
    enum Type {move,shuffle,permute,xor_bits} type;
    unsigned dst,lhs,rhs,imm,size;
};
inline bool decode_gap(const unsigned char* p,size_t n,GapOp& g) noexcept {
    if(n<4 || (p[0]!=0xc4 && p[0]!=0xc5))return false;
    const unsigned ext=p[0]==0xc4;
    if(n<4+ext)return false;
    const unsigned vex=p[1+ext],map=ext?p[1]&31:1,pp=vex&3;
    const unsigned code=p[2+ext],m=p[3+ext];
    if((m&0xc0)!=0xc0 || (vex&4) || (ext && (vex&128)))return false;
    g.size=4+ext;g.imm=0;
    g.dst=((m>>3)&7)|((p[1]&128)?0:8);
    g.lhs=(~(vex>>3))&15;
    g.rhs=(m&7)|((ext && !(p[1]&32))?8:0);
    if(map==1 && !g.lhs && ((!pp && (code==0x10 || code==0x28)) ||
                             (code==0x6f && (pp==1 || pp==2)))){
        g.type=GapOp::move;return true;
    }
    if(map==1 && !pp && code==0x57){g.type=GapOp::xor_bits;return true;}
    if(n<=g.size)return false;
    if(map==1 && !pp && code==0xc6)g.type=GapOp::shuffle;
    else if(!g.lhs && pp==1 && ((map==1 && code==0x70) || (map==3 && code==4)))
        g.type=GapOp::permute;
    else return false;
    g.imm=p[g.size++];return true;
}
inline void run_gap(CONTEXT& c,M128A* high,const GapOp& g) noexcept {
    auto regs=c.FltSave.XmmRegisters;
    uint32_t x[4],y[4],out[4];
    std::memcpy(x,regs+g.lhs,16);
    std::memcpy(y,regs+g.rhs,16);
    for(unsigned i=0;i<4;i++){
        auto index=(g.imm>>(2*i))&3;
        switch(g.type){
            case GapOp::move:out[i]=y[i];break;
            case GapOp::xor_bits:out[i]=x[i]^y[i];break;
            case GapOp::shuffle:out[i]=i<2?x[index]:y[index];break;
            case GapOp::permute:out[i]=y[index];break;
        }
    }
    std::memcpy(regs+g.dst,out,16);
    high[g.dst]={};
    c.Rip+=g.size;
}
}
