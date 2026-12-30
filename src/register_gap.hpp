#pragma once
#include "vector_apply.hpp"

namespace cpu_lab {
// Bounded VEX.128 work between two FMA instructions. No stores, branches,
// integer flag changes or speculative reads while decoding.
struct GapOp {
    enum Type {move,aligned_move,shuffle,permute,xor_bits,and_bits,or_bits,broadcast,mul,add,sub,
               unpack_lo,unpack_hi,blend,low_high,high_low} type{};
    Op operand{};
    unsigned size{};
};
inline bool decode_gap(const unsigned char* p,size_t n,GapOp& g) noexcept {
    if(n<4 || (p[0]!=0xc4 && p[0]!=0xc5))return false;
    const unsigned ext=p[0]==0xc4;
    if(n<4+ext)return false;
    const unsigned vex=p[1+ext],map=ext?p[1]&31:1,pp=vex&3;
    const unsigned code=p[2+ext],m=p[3+ext];
    if((vex&4) || (ext && (vex&128)))return false;
    auto& o=g.operand;
    o={};o.memory=(m>>6)!=3;o.bytes=16;
    o.dst=((m>>3)&7)|((p[1]&128)?0:8);
    o.lhs=(~(vex>>3))&15;
    unsigned b=ext && !(p[1]&32)?8:0,x=ext && !(p[1]&64)?8:0;
    o.rhs=(m&7)|b;
    bool imm=false;
    if(map==1 && !o.lhs && ((!pp && code==0x10) || (code==0x6f && pp==2)))g.type=GapOp::move;
    else if(map==1 && !o.lhs && ((!pp && code==0x28) || (code==0x6f && pp==1))){
        g.type=GapOp::aligned_move;
    }else if(map==3 && pp==1 && code==0x0c){
        g.type=GapOp::blend;imm=true;
    }else if(map==2 && pp==1 && code==0x18 && !o.lhs && o.memory){
        g.type=GapOp::broadcast;o.bytes=4;
    }else if(map==1 && !pp && code==0xc6){g.type=GapOp::shuffle;imm=true;}
    else if(!o.lhs && pp==1 && ((map==1 && code==0x70) || (map==3 && code==4))){
        g.type=GapOp::permute;imm=true;
    }else if(map==1 && !pp){
        switch(code){
        case 0x12:if(o.memory)return false;g.type=GapOp::high_low;break;
        case 0x16:if(o.memory)return false;g.type=GapOp::low_high;break;
        case 0x14:g.type=GapOp::unpack_lo;break;
        case 0x15:g.type=GapOp::unpack_hi;break;
        case 0x54:g.type=GapOp::and_bits;break;
        case 0x56:g.type=GapOp::or_bits;break;
        case 0x57:g.type=GapOp::xor_bits;break;
        case 0x58:g.type=GapOp::add;break;
        case 0x59:g.type=GapOp::mul;break;
        case 0x5c:g.type=GapOp::sub;break;
        default:return false;
        }
    }else return false;
    if(!address_tail(p,unsigned(n>15?15:n),o,ext,m>>6,m&7,b,x,imm))return false;
    g.size=o.size;
    return true;
}
inline bool run_gap(CONTEXT& c,M128A* high,const GapOp& g) noexcept {
    auto regs=c.FltSave.XmmRegisters;
    const auto& o=g.operand;
    uint32_t x[4],y[4]{},out[4];
    std::memcpy(x,regs+o.lhs,16);
    if(o.memory){
        auto addr=address(c,o);
        if(g.type==GapOp::aligned_move && (addr&15))return false;
        if(!readOperand(addr,y,o.bytes))return false;
    }else std::memcpy(y,regs+o.rhs,16);
    if(g.type==GapOp::mul || g.type==GapOp::add || g.type==GapOp::sub){
        if((c.MxCsr&0x1f80)!=0x1f80)return false;
        __m128 a,b;
        std::memcpy(&a,x,16);std::memcpy(&b,y,16);
        const auto saved=_mm_getcsr();
        _mm_setcsr(c.MxCsr);
        // Preserve operand order and the guest's MXCSR flags, DAZ and FTZ.
        if(g.type==GapOp::mul)asm volatile("mulps %1,%0":"+x"(a):"x"(b):"memory");
        else if(g.type==GapOp::add)asm volatile("addps %1,%0":"+x"(a):"x"(b):"memory");
        else asm volatile("subps %1,%0":"+x"(a):"x"(b):"memory");
        c.MxCsr=c.FltSave.MxCsr=_mm_getcsr();
        _mm_setcsr(saved);
        std::memcpy(out,&a,16);
    }else for(unsigned i=0;i<4;i++){
        auto index=(o.imm>>(2*i))&3;
        switch(g.type){
            case GapOp::move:case GapOp::aligned_move:out[i]=y[i];break;
            case GapOp::unpack_lo:out[i]=(i&1?y:x)[i/2];break;
            case GapOp::unpack_hi:out[i]=(i&1?y:x)[2+i/2];break;
            case GapOp::blend:out[i]=(o.imm&(1u<<i))?y[i]:x[i];break;
            case GapOp::low_high:out[i]=i<2?x[i]:y[i-2];break;
            case GapOp::high_low:out[i]=i<2?y[i+2]:x[i];break;
            case GapOp::broadcast:out[i]=y[0];break;
            case GapOp::xor_bits:out[i]=x[i]^y[i];break;
            case GapOp::and_bits:out[i]=x[i]&y[i];break;
            case GapOp::or_bits:out[i]=x[i]|y[i];break;
            case GapOp::shuffle:out[i]=i<2?x[index]:y[index];break;
            case GapOp::permute:out[i]=y[index];break;
            default:return false;
        }
    }
    std::memcpy(regs+o.dst,out,16);
    high[o.dst]={};
    c.Rip+=g.size;
    return true;
}
}
