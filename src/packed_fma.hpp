#pragma once
#include "vector_op.hpp"
#include <emmintrin.h>

namespace cpu_lab {
// The 24x24 product fits exactly in binary64. When a rounded sum lands
// exactly halfway between binary32 values the lost low bits can matter.
// In that case use the integer implementation, as for exceptional inputs.
inline bool packed_result(__m128 x,__m128 y,__m128 z,__m128& result,uint32_t& csr) noexcept {
    if((csr&0x7f80u)!=0x1f80u)return false;
    unsigned saved=_mm_getcsr();
    _mm_setcsr(0x1f80);
    auto pair=[](__m128 l,__m128 r,__m128 d){
        return _mm_add_pd(_mm_mul_pd(_mm_cvtps_pd(l),_mm_cvtps_pd(r)),_mm_cvtps_pd(d));
    };
    auto lo=pair(x,y,z);
    auto hi=pair(_mm_movehl_ps(x,x),_mm_movehl_ps(y,y),_mm_movehl_ps(z,z));
    auto floats=_mm_movelh_ps(_mm_cvtpd_ps(lo),_mm_cvtpd_ps(hi));
    // Keep the floating point operations inside this MXCSR interval.
    asm volatile("" : "+x"(floats) : : "memory");
    unsigned flags=_mm_getcsr()&63u;
    _mm_setcsr(saved);
    if(flags&31u)return false;
    auto lowWords=_mm_castps_si128(_mm_shuffle_ps(_mm_castpd_ps(lo),_mm_castpd_ps(hi),_MM_SHUFFLE(2,0,2,0)));
    auto halfway=_mm_cmpeq_epi32(_mm_and_si128(lowWords,_mm_set1_epi32(0x1fffffff)),_mm_set1_epi32(0x10000000));
    auto mag=_mm_and_si128(_mm_castps_si128(floats),_mm_set1_epi32(0x7fffffff));
    auto bounds=_mm_or_si128(_mm_cmpgt_epi32(mag,_mm_set1_epi32(0x7effffff)),
                             _mm_andnot_si128(_mm_cmpeq_epi32(mag,_mm_setzero_si128()),
                                              _mm_cmpgt_epi32(_mm_set1_epi32(0x01000000),mag)));
    if(_mm_movemask_epi8(_mm_or_si128(halfway,bounds)))return false;
    result=floats;
    csr|=flags;
    return true;
}
// Pass only the four live lanes. Avoid a 32-byte addend and keep inputs
// intact until all rounding and exceptional cases have been ruled out.
inline bool packed_add(unsigned code,Vec& dst,const Vec& a,const Vec& b,uint32_t& csr) noexcept {
    __m128 d,x,y,r;
    std::memcpy(&d,dst.v,16);std::memcpy(&x,a.v,16);std::memcpy(&y,b.v,16);
    bool ok;
    switch(code){
        case 0xb8:ok=packed_result(x,y,d,r,csr);break;
        case 0xa8:ok=packed_result(d,x,y,r,csr);break;
        case 0x98:ok=packed_result(d,y,x,r,csr);break;
        default:return false;
    }
    if(ok)std::memcpy(dst.v,&r,16);
    return ok;
}
inline bool packed231(Vec& dst,const Vec& a,const Vec& b,uint32_t& csr) noexcept {
    return packed_add(0xb8,dst,a,b,csr);
}
}
