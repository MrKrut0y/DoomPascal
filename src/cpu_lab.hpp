#pragma once
// CPU Lab 2. Windows x64. No changes to the executable or to CPU feature reports.
#include <windows.h>
#include <cpuid.h>
#include <cstdint>
#include <cstring>
#include "vector_apply.hpp"
namespace cpu_lab {
enum Field { state, handled, unknown, bad_context, fmas, vectors, bmis, swaps, first_opcode, field_count=first_opcode+4*3 };
enum State { inactive, native, missing_avx, enabled, unavailable };

inline bool apply(CONTEXT& c, const Op& o) noexcept {
    constexpr DWORD basic=CONTEXT_INTEGER|CONTEXT_CONTROL;
    if ((c.ContextFlags&basic)!=basic || o.kind==Kind::invalid) return false;
    if (o.kind==Kind::bmi || o.kind==Kind::movbe){
        if(!general(c,o))return false;
        c.Rip+=o.size;
        return true;
    }
    constexpr DWORD need=CONTEXT_FLOATING_POINT|0x40;
    DWORD64 mask=0;
    DWORD n=0;
    if ((c.ContextFlags&need)!=need || !GetXStateFeaturesMask(&c,&mask)) return false;
    auto high=static_cast<M128A*>(LocateXStateFeature(&c,XSTATE_AVX,&n));
    if (!high || n<16*sizeof(M128A)) return false;
    auto read=[&](unsigned id){
        Vec value{};
        std::memcpy(value.v,c.FltSave.XmmRegisters+id,16);
        if(mask&XSTATE_MASK_AVX)std::memcpy(value.v+16,high+id,16);
        return value;
    };
    Vec a=read(o.lhs),out=read(o.dst),b{};
    unsigned dest=o.dst;
    uint32_t csr=c.MxCsr;
    if(o.kind==Kind::gather){
        auto idx=read(o.index);
        auto base=address(c,o);
        for(unsigned i=0;i<o.width/4;i++){
            if(a.get<int32_t>(i)>=0)continue;
            auto addr=base+(uint64_t(int64_t(idx.get<int32_t>(i)))<<o.scale);
            if(!readOperand(addr,out.v+i*4,4))return false;
        }
    }else{
        if(o.memory){
            if(!readOperand(address(c,o),b.v,o.bytes))return false;
        }else b=read(o.rhs);
        if(o.kind==Kind::fma){
            // Preserve caller rounding mode, DAZ and FTZ. Decline unmasked FP traps.
            if((csr&0x1f80)!=0x1f80)return false;
            if(o.wide)muladd<uint64_t>(o,out,a,b,csr);
            else muladd<uint32_t>(o,out,a,b,csr);
        }else if(o.map==1 && o.code==0xd7){
            uint32_t bits=0;
            for(unsigned i=0;i<32;++i)bits|=uint32_t(b.v[i]>>7)<<i;
            reg(c,o.dst)=bits;c.Rip+=o.size;
            return true;
        }else if(o.map==3 && o.code==0x39){
            dest=o.rhs;
            Vec src=out;
            out={};
            std::memcpy(out.v,src.v+(o.imm&1)*16,16);
        }else{
            if(!integer(o,a,b,out))return false;
            if(o.map==1 && o.code==0x72)dest=o.lhs;
        }
    }
    if(o.width==16)std::memset(out.v+16,0,16);
    if(!(mask&XSTATE_MASK_AVX)){
        if(!SetXStateFeaturesMask(&c,mask|XSTATE_MASK_AVX))return false;
        std::memset(high,0,16*sizeof(M128A));
    }
    if(o.kind==Kind::gather){
        std::memset(c.FltSave.XmmRegisters+o.lhs,0,16);
        std::memset(high+o.lhs,0,16);
    }
    std::memcpy(c.FltSave.XmmRegisters+dest,out.v,16);
    std::memcpy(high+dest,out.v+16,16);
    c.MxCsr=c.FltSave.MxCsr=csr;
    c.Rip+=o.size;
    return true;
}
inline State detect() noexcept {
    unsigned a,b,c,d;
    if(!__get_cpuid(1,&a,&b,&c,&d) || !(c&bit_AVX) || !(c&bit_OSXSAVE) ||
       (GetEnabledXStateFeatures()&6)!=6) return missing_avx;
    return __get_cpuid_count(7,0,&a,&b,&c,&d) && (b&bit_AVX2) ? native : enabled;
}
inline volatile LONG64* counters=nullptr;
inline HMODULE image=nullptr;
inline PVOID registration=nullptr;
inline LONG CALLBACK on_fault(EXCEPTION_POINTERS* event) noexcept {
    const auto& e=*event->ExceptionRecord;
    auto& c=*event->ContextRecord;
    if(e.ExceptionCode!=EXCEPTION_ILLEGAL_INSTRUCTION || e.ExceptionFlags!=0 ||
       c.Rip!=reinterpret_cast<uintptr_t>(e.ExceptionAddress)) return EXCEPTION_CONTINUE_SEARCH;
    auto p=reinterpret_cast<const unsigned char*>(e.ExceptionAddress);
    MEMORY_BASIC_INFORMATION region{};
    if(!VirtualQuery(p,&region,sizeof(region)) || region.AllocationBase!=image ||
       region.Type!=MEM_IMAGE || region.State!=MEM_COMMIT ||
       !(region.Protect&(PAGE_EXECUTE_READ|PAGE_EXECUTE_READWRITE|PAGE_EXECUTE_WRITECOPY)) ||
       (region.Protect&PAGE_GUARD)) return EXCEPTION_CONTINUE_SEARCH;
    const auto left=reinterpret_cast<uintptr_t>(region.BaseAddress)+region.RegionSize-c.Rip;
    unsigned size=left>15?15:unsigned(left);
    Op op{};
    if(!decode(p,size,op)){
        InterlockedIncrement64(counters+unknown);
        LONG64 bytes[2]{};
        std::memcpy(bytes,p,size);
        for(unsigned i=first_opcode;i<field_count;i+=3){
            auto cell=counters+i;
            auto was=InterlockedCompareExchange64(cell,-1,0);
            if(!was){
                cell[1]=bytes[0];cell[2]=bytes[1];
                InterlockedExchange64(cell,LONG64(size));break;
            }
            if(was==size && cell[1]==bytes[0] && cell[2]==bytes[1])break;
        }
        return EXCEPTION_CONTINUE_SEARCH;
    }
    if(!apply(c,op)){
        InterlockedIncrement64(counters+bad_context);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    const auto category=op.kind==Kind::bmi?bmis:op.kind==Kind::movbe?swaps:
        op.kind==Kind::fma?fmas:(op.map==1 && op.code==0x76)?handled:vectors;
    InterlockedIncrement64(counters+category);
    return EXCEPTION_CONTINUE_EXECUTION;
}
inline void start(volatile LONG64* report) noexcept {
    State mode=detect();
    if(mode==enabled){
        image=GetModuleHandleW(nullptr);
        counters=report;
        if(!image || !(registration=AddVectoredExceptionHandler(1,on_fault))) mode=unavailable;
    }
    InterlockedExchange64(report+state,mode);
}
inline void stop() noexcept {
    if(registration) RemoveVectoredExceptionHandler(registration);
    registration=nullptr;
}
}
