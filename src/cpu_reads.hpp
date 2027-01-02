#pragma once
#include <windows.h>
#include <cstdint>
// An exception-local hint, never a persistent cache of data or permissions.
// The first non-stack access to a page still uses ReadProcessMemory. For
// later loads on that page protection can change, so the load itself needs
// an SEH boundary. Keep output stores outside its scope.
namespace cpu_lab {
extern "C" int dp_load16(const void*,void*) noexcept;
extern "C" __attribute__((used)) int dp_read_filter(EXCEPTION_POINTERS* p,void*) noexcept {
    const auto& r=*p->ExceptionRecord;
    return (r.ExceptionCode==EXCEPTION_ACCESS_VIOLATION || r.ExceptionCode==EXCEPTION_IN_PAGE_ERROR)
           && r.NumberParameters>=2 && r.ExceptionInformation[0]==0 ?
           EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH;
}
// Windows x64 ABI. One unaligned SSE2 read. No AVX2, generated code or
// application-wide exception hooks. On failure the output is untouched.
asm(R"(
.text
.p2align 4
.seh_proc dp_load16
dp_load16:
.seh_endprologue
.Ldp_load:
    movdqu (%rcx), %xmm0
.Ldp_loaded:
    movdqu %xmm0, (%rdx)
    movl $1, %eax
    ret
.Ldp_failed:
    xorl %eax, %eax
    ret
.seh_handler __C_specific_handler, @except
.seh_handlerdata
.long 1
.rva .Ldp_load, .Ldp_loaded, dp_read_filter, .Ldp_failed
.text
.seh_endproc
)");
struct ReadWindow {
    uintptr_t page=0;
    unsigned quick=0,checked=0;
    bool load(const CONTEXT& c,uintptr_t addr,void* out,unsigned bytes) noexcept {
        if(addr<65536 || !bytes || bytes>128 || addr+bytes<addr)return false;
        const auto base=addr & ~uintptr_t(4095);
        const bool fit=bytes<=4096-(addr-base);
        if(fit && bytes%16==0){
            bool known=page==base;
            if(!known && c.Rsp && addr>=c.Rsp && addr-c.Rsp<65536){
                ULONG_PTR low,high;
                GetCurrentThreadStackLimits(&low,&high);
                known=c.Rsp>=low && addr+bytes<=high;
            }
            if(known){
                for(unsigned i=0;i<bytes;i+=16)
                    if(!dp_load16(reinterpret_cast<const void*>(addr+i),static_cast<char*>(out)+i))return false;
                ++quick;
                return true;
            }
        }
        SIZE_T got=0;
        ++checked;
        if(!ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<const void*>(addr),out,bytes,&got)
            || got!=bytes)return false;
        if(fit)page=base;
        return true;
    }
};
}
