#pragma once
#include <atomic>
#include "vector_op.hpp"

namespace cpu_lab {
// Only the main EXE's read-only executable pages are eligible. Keep instruction
// metadata private to this process. Never retain operands, results or CPU state.
// Readers never wait: a collision or a concurrent fill takes the checked path.
struct Site {
    std::atomic<uintptr_t> key{0};
    HMODULE owner{};
    Op op{};
    unsigned char bytes[15]{};
};
static_assert(std::atomic<uintptr_t>::is_always_lock_free);
constexpr unsigned site_count=16384;
inline Site sites[site_count]{};
inline unsigned bucket(uintptr_t key) noexcept {
    return unsigned(((key^(key>>16))*0x9e3779b1u)>>18)&(site_count-1);
}
inline unsigned page_left(uintptr_t key) noexcept {return 4096-(key&4095);}
inline const Op* lookup(const unsigned char* p,HMODULE owner) noexcept {
    auto key=uintptr_t(p);
    if(!owner || key<=1)return nullptr;
    unsigned base=bucket(key);
    for(unsigned j=0;j<8;++j){
        auto& site=sites[(base+j)&(site_count-1)];
        auto found=site.key.load(std::memory_order_acquire);
        if(!found)break;
        if(found==key){
            if(site.owner==owner && !std::memcmp(p,site.bytes,site.op.size))return &site.op;
            break;
        }
    }
    return nullptr;
}
inline void remember(const unsigned char* p,HMODULE owner,DWORD protection,
                     const unsigned char* bytes,const Op& op) noexcept {
    auto key=uintptr_t(p);
    if(key<=1 || !owner || protection!=PAGE_EXECUTE_READ ||
       op.size<4 || op.size>15 || op.size>page_left(key))return;
    unsigned base=bucket(key);
    for(unsigned j=0;j<8;++j){
        auto& site=sites[(base+j)&(site_count-1)];
        uintptr_t empty=0;
        if(site.key.compare_exchange_strong(empty,1,std::memory_order_relaxed)){
            site.owner=owner;site.op=op;
            std::memcpy(site.bytes,bytes,op.size);
            site.key.store(key,std::memory_order_release);
            return;
        }
        if(empty==key || empty==1)return;
    }
}
}
