#pragma once
#include <windows.h>
#include <cpuid.h>

namespace cpu_lab {
enum State { inactive, native, missing_avx, enabled, unavailable };

// Keep the launcher's automatic selection identical to the in-game check.
inline State detect() noexcept {
    unsigned a,b,c,d;
    if(!__get_cpuid(1,&a,&b,&c,&d) || !(c&bit_AVX) || !(c&bit_OSXSAVE) ||
       (GetEnabledXStateFeatures()&6)!=6) return missing_avx;
    return __get_cpuid_count(7,0,&a,&b,&c,&d) && (b&bit_AVX2) ? native : enabled;
}
}
