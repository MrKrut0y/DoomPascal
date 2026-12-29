#pragma once
// CPU Lab 1. Windows x64. No changes to the executable or to CPU feature reports.
#include <windows.h>
#include <cpuid.h>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>
namespace cpu_lab {
enum Field { state, handled, unknown, bad_context, first_opcode, field_count };
enum State { inactive, native, missing_avx, enabled, unavailable };
struct Op { unsigned dst, lhs, rhs, size; };

// Only VEX.256.66.0F.WIG 76 /r with a register source. Never fetch operands from memory.
inline bool decode(const unsigned char* p, unsigned size, Op& op) noexcept {
    if (size < 4 || (p[0]!=0xc5 && p[0]!=0xc4)) return false;
    const unsigned ext=p[0]==0xc4;
    if (ext && (size<5 || (p[1]&31)!=1)) return false;
    unsigned vex=p[1+ext], modrm=p[3+ext];
    if ((vex&7)!=5 || p[2+ext]!=0x76 || (modrm&0xc0)!=0xc0) return false;
    op={((modrm>>3)&7) | ((p[1]&128)?0u:8u), ((vex>>3)^15u)&15,
        (modrm&7) | ((ext && !(p[1]&32))?8u:0u), 4+ext};
    return true;
}

inline void compare(M128A* bank, const Op& op) noexcept {
    // Read both sources before writing, including when dst aliases either input.
    __m128i a,b;
    std::memcpy(&a, bank+op.lhs,16);
    std::memcpy(&b, bank+op.rhs,16);
    auto out=_mm_cmpeq_epi32(a,b);
    std::memcpy(bank+op.dst,&out,16);
}
inline bool apply(CONTEXT& c,const Op& op) noexcept {
    constexpr DWORD need=CONTEXT_FLOATING_POINT|CONTEXT_CONTROL|0x40; // CONTEXT_XSTATE on x64
    DWORD64 mask=0;
    DWORD n=0;
    if ((c.ContextFlags&need)!=need || !GetXStateFeaturesMask(&c,&mask)) return false;
    auto high=static_cast<M128A*>(LocateXStateFeature(&c,XSTATE_AVX,&n));
    if (!high || n<16*sizeof(M128A)) return false;
    if (!(mask&XSTATE_MASK_AVX)) {
        if (!SetXStateFeaturesMask(&c,mask|XSTATE_MASK_AVX)) return false;
        std::memset(high,0,16*sizeof(M128A));
    }
    compare(c.FltSave.XmmRegisters,op);
    compare(high,op);
    c.Rip+=op.size;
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
    unsigned size=left>5?5:unsigned(left);
    Op op{};
    if(!decode(p,size,op)){
        InterlockedIncrement64(counters+unknown);
        LONG64 value=0;
        for(unsigned i=0;i<size;i++) value=(value<<8)|p[i];
        InterlockedCompareExchange64(counters+first_opcode,value,0);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    if(!apply(c,op)){
        InterlockedIncrement64(counters+bad_context);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    InterlockedIncrement64(counters+handled);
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
