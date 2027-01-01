#pragma once
#include "vector_apply.hpp"

namespace cpu_lab {
// Binary16 conversions use integer operations only. Never depend on the
// handler thread's rounding mode or hardware support for half precision.
inline uint32_t expand_half(uint16_t h,uint32_t& csr) noexcept {
    const uint32_t sign=uint32_t(h&0x8000)<<16;
    const unsigned exp=(h>>10)&31,frac=h&1023;
    if(exp==31){
        if(!frac)return sign|0x7f800000u;
        if(!(frac&512))csr|=1;
        return sign|0x7fc00000u|(frac<<13);
    }
    if(exp)return sign|((exp+112)<<23)|(frac<<13);
    if(!frac)return sign;
    // Half subnormals always become normal binary32 numbers, even with DAZ.
    const unsigned shift=__builtin_clz(frac)-21;
    return sign|((113-shift)<<23)|(((frac<<shift)&1023)<<13);
}
inline uint16_t pack_half(uint32_t x,unsigned rc,uint32_t& csr) noexcept {
    const unsigned sign=(x>>16)&0x8000,mag=x&0x7fffffffu;
    const unsigned exp=mag>>23,frac=mag&0x7fffff;
    if(exp==255){
        if(!frac)return sign|0x7c00;
        if(!(frac&0x400000))csr|=1;
        return sign|0x7e00|(frac>>13);
    }
    if(!exp){
        if(!frac || (csr&64))return sign;
        csr|=2;
    }
    const bool away=rc==(sign?1u:2u);
    unsigned result=0x7c00;
    if(exp<=142){
        // For tiny values keep a sticky bit while avoiding oversize shifts.
        const unsigned shift=exp>=113?13:exp>=101?126-exp:25;
        const unsigned sig=exp?frac|0x800000:frac;
        const unsigned midpoint=1u<<(shift-1),rem=sig&((midpoint<<1)-1);
        result=exp>=113?((exp-112)<<10)|(frac>>13):sig>>shift;
        if(rem){
            csr|=32;
            // Detect tininess at the destination precision before clamping
            // the exponent. FTZ does not flush a half-precision result.
            if(mag<(rc==0?0x387ff000u:away?0x387fe001u:0x38800000u))csr|=16;
            if(away || (!rc && (rem>midpoint || (rem==midpoint && (result&1)))))++result;
        }
    }
    if(result>=0x7c00){
        csr|=40;
        result=(!rc || away)?0x7c00:0x7bff;
    }
    return sign|result;
}

// Only the explicitly decoded m64/m128 destination of VCVTPS2PH. Refuse
// guard, executable, read-only and split regions. Never change protections.
inline bool store_half(uintptr_t addr,const Vec& data,unsigned bytes) noexcept {
    if((bytes!=8 && bytes!=16) || addr<65536 || addr+bytes<addr)return false;
    MEMORY_BASIC_INFORMATION region{};
    if(!VirtualQuery(reinterpret_cast<const void*>(addr),&region,sizeof region) ||
       region.State!=MEM_COMMIT || region.Protect!=PAGE_READWRITE ||
       addr+bytes>uintptr_t(region.BaseAddress)+region.RegionSize)return false;
    std::memcpy(reinterpret_cast<void*>(addr),data.v,bytes);
    return true;
}
inline bool convert_half(CONTEXT& c,const Op& o,M128A* high,DWORD64 mask) noexcept {
    const bool pack=o.kind==Kind::ps2ph;
    uint32_t csr=c.MxCsr;
    if((csr&0x1f80)!=0x1f80 || (o.width!=16 && o.width!=32) || o.bytes!=o.width/2)return false;
    auto* regs=c.FltSave.XmmRegisters;
    Vec src{},dst{};
    if(pack){
        std::memcpy(src.v,regs+o.dst,16);
        if(o.width==32 && (mask&XSTATE_MASK_AVX))std::memcpy(src.v+16,high+o.dst,16);
        const unsigned rc=(o.imm&4)?(csr>>13)&3:o.imm&3;
        for(unsigned i=0;i<o.width/4;++i)dst.put(i,pack_half(src.get<uint32_t>(i),rc,csr));
    }else{
        if(o.memory){
            if(!readOperand(address(c,o),src.v,o.bytes))return false;
        }else std::memcpy(src.v,regs+o.rhs,o.bytes);
        for(unsigned i=0;i<o.width/4;++i)dst.put(i,expand_half(src.get<uint16_t>(i),csr));
    }
    if(pack && o.memory){
        if(!store_half(address(c,o),dst,o.bytes))return false;
    }else{
        if(!(mask&XSTATE_MASK_AVX)){
            if(!SetXStateFeaturesMask(&c,mask|XSTATE_MASK_AVX))return false;
            std::memset(high,0,16*sizeof(M128A));
        }
        unsigned dest=pack?o.rhs:o.dst;
        std::memcpy(regs+dest,dst.v,16);
        std::memcpy(high+dest,dst.v+16,16);
    }
    c.MxCsr=c.FltSave.MxCsr=csr;
    c.Rip+=o.size;
    return true;
}
}
