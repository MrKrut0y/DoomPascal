#pragma once
#include "vector_op.hpp"
#include <emmintrin.h>
#include <windows.h>
namespace cpu_lab {
inline DWORD64& reg(CONTEXT& c,int i){
    static constexpr DWORD64 CONTEXT::* regs[]={
        &CONTEXT::Rax,&CONTEXT::Rcx,&CONTEXT::Rdx,&CONTEXT::Rbx,&CONTEXT::Rsp,&CONTEXT::Rbp,
        &CONTEXT::Rsi,&CONTEXT::Rdi,&CONTEXT::R8,&CONTEXT::R9,&CONTEXT::R10,&CONTEXT::R11,
        &CONTEXT::R12,&CONTEXT::R13,&CONTEXT::R14,&CONTEXT::R15};
    return c.*regs[i];
}
inline uintptr_t address(CONTEXT& c,const Op& o){
    uint64_t addr=o.base==16?c.Rip+o.size:o.base<0?0:reg(c,o.base);
    if(o.index>=0 && o.kind!=Kind::gather)addr+=reg(c,o.index)<<o.scale;
    return addr+int64_t(o.disp);
}
// Only copy a decoded source operand from the current process. Never modify game memory.
inline bool readOperand(uintptr_t addr,void* out,unsigned bytes){
    if(addr<65536 || bytes>32 || addr+bytes<addr)return false;
    SIZE_T got=0;
    return ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<const void*>(addr),out,bytes,&got) && got==bytes;
}
inline bool general(CONTEXT& c,const Op& o){
    uint64_t val=0;
    if(o.memory){
        if(!readOperand(address(c,o),&val,o.bytes))return false;
    }else val=reg(c,o.rhs);
    if(o.kind==Kind::movbe){
        reg(c,o.dst)=o.bytes==8?__builtin_bswap64(val):o.bytes==4?__builtin_bswap32(uint32_t(val)):
            ((reg(c,o.dst)&~0xffffull)|__builtin_bswap16(uint16_t(val)));
        return true;
    }
    uint64_t ctrl=reg(c,o.lhs);
    const unsigned bits=8*o.bytes;
    const uint64_t mask=o.wide?~0ull:0xffffffffu;
    unsigned n=ctrl&255;
    uint64_t result=0;
    bool carry=false;
    val&=mask;
    if(o.code==0xf7 && o.pp){
        n&=bits-1;
        if(o.pp==1)result=val<<n;
        if(o.pp==2)result=o.wide?uint64_t(int64_t(val)>>n):uint32_t(int32_t(val)>>n);
        if(o.pp==3)result=val>>n;
    }else{
        if(o.code==0xf2)result=(~ctrl)&val;
        if(o.code==0xf5){
            carry=n>=bits;
            result=carry?val:val&((uint64_t(1)<<n)-1);
        }
        if(o.code==0xf7){
            unsigned len=(ctrl>>8)&255;
            if(n<bits)result=(val>>n)&(len>=bits?mask:(uint64_t(1)<<len)-1);
        }
        c.EFlags=(c.EFlags&~0x8d5u)|(carry?1u:0u)|(result?0u:64u)|
                 ((result>>(bits-1))?128u:0u);
    }
    reg(c,o.dst)=result&mask;
    return true;
}
inline bool integer(const Op& o,const Vec& a,const Vec& b,Vec& out){
    if(o.kind==Kind::broadcast){
        for(unsigned i=0;i<o.width;i+=o.bytes)std::memcpy(out.v+i,b.v,o.bytes);
        return true;
    }
    if(o.map==3 && o.code==0x38){
        out=a;std::memcpy(out.v+(o.imm&1)*16,b.v,16);return true;
    }
    if(o.map==3 && o.code==0x0e){
        for(int i=0;i<16;++i)out.put(i,((o.imm>>(i&7))&1?b:a).get<uint16_t>(i));
        return true;
    }
    if(o.map==2 && o.code==0x00){
        for(int i=0;i<32;++i)out.v[i]=(b.v[i]&128)?0:a.v[(i&16)|(b.v[i]&15)];
        return true;
    }
    if(o.map==2 && o.code==0x25){
        for(int i=0;i<4;++i)out.put(i,int64_t(b.get<int32_t>(i)));
        return true;
    }
    if(o.map==2 && o.code!=0x29 && o.code!=0x37){
        for(unsigned i=0;i<8;++i){
            auto x=a.get<uint32_t>(i),y=b.get<uint32_t>(i);
            switch(o.code){
                case 0x36:out.put(i,b.get<uint32_t>(x&7));break;
                case 0x39:out.put(i,int32_t(x)<int32_t(y)?x:y);break;
                case 0x3b:out.put(i,x<y?x:y);break;
                case 0x3d:out.put(i,int32_t(x)>int32_t(y)?x:y);break;
                case 0x3f:out.put(i,x>y?x:y);break;
                case 0x40:out.put(i,x*y);break;
                default:return false;
            }
        }
        return true;
    }
    if(o.map==2){
        for(int i=0;i<4;++i){
            int64_t x=a.get<int64_t>(i),y=b.get<int64_t>(i);
            out.put(i,uint64_t((o.code==0x29?x==y:x>y)?~0ull:0));
        }
        return true;
    }
    if(o.map!=1)return false;
    for(int i=0;i<2;++i){
        __m128i x,y,z;
        std::memcpy(&x,a.v+i*16,16);std::memcpy(&y,b.v+i*16,16);
        const __m128i sh=_mm_cvtsi64_si128(b.get<int64_t>(0));
        switch(o.code){
            case 0x74:z=_mm_cmpeq_epi8(x,y);break;
            case 0x75:z=_mm_cmpeq_epi16(x,y);break;
            case 0x76:z=_mm_cmpeq_epi32(x,y);break;
            case 0x64:z=_mm_cmpgt_epi8(x,y);break;
            case 0x65:z=_mm_cmpgt_epi16(x,y);break;
            case 0x66:z=_mm_cmpgt_epi32(x,y);break;
            case 0xdb:z=_mm_and_si128(x,y);break;
            case 0xdf:z=_mm_andnot_si128(x,y);break;
            case 0xeb:z=_mm_or_si128(x,y);break;
            case 0xef:z=_mm_xor_si128(x,y);break;
            case 0xd4:z=_mm_add_epi64(x,y);break;
            case 0xf8:z=_mm_sub_epi8(x,y);break;
            case 0xf9:z=_mm_sub_epi16(x,y);break;
            case 0xfa:z=_mm_sub_epi32(x,y);break;
            case 0xfb:z=_mm_sub_epi64(x,y);break;
            case 0xfc:z=_mm_add_epi8(x,y);break;
            case 0xfd:z=_mm_add_epi16(x,y);break;
            case 0xfe:z=_mm_add_epi32(x,y);break;
            case 0xf2:z=_mm_sll_epi32(x,sh);break;
            case 0xe2:z=_mm_sra_epi32(x,sh);break;
            case 0xd2:z=_mm_srl_epi32(x,sh);break;
            case 0x72:{
                auto count=_mm_cvtsi32_si128(o.imm);
                z=o.dst==2?_mm_srl_epi32(y,count):o.dst==4?_mm_sra_epi32(y,count):_mm_sll_epi32(y,count);
                break;
            }
            default:return false;
        }
        std::memcpy(out.v+i*16,&z,16);
    }
    return true;
}
}
