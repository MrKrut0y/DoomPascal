#pragma once
#include "vector_op.hpp"
#include <emmintrin.h>

namespace cpu_lab {
// The 24x24 product fits exactly in binary64. When a rounded sum lands
// exactly halfway between binary32 values the lost low bits can matter.
// In that case use the integer implementation, as for exceptional inputs.
inline bool packed231(Vec& dst,const Vec& a,const Vec& b,uint32_t& csr) noexcept {
    if((csr&0x7f80u)!=0x1f80u)return false; // masked, nearest even only
    auto load=[](const Vec& v){__m128 t;std::memcpy(&t,v.v,16);return t;};
    auto x=load(a),y=load(b),z=load(dst);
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
    std::memcpy(dst.v,&floats,16);
    csr|=flags;
    return true;
}
// Reorder only the packed finite-data fast path. The reference receives
// the original operands on every fallback, including NaN propagation.
inline bool packed_add(unsigned code,Vec& dst,const Vec& a,const Vec& b,uint32_t& csr) noexcept {
    if(code==0xb8)return packed231(dst,a,b,csr);
    if(code!=0xa8 && code!=0x98)return false;
    Vec addend=code==0xa8?b:a;
    if(!packed231(addend,dst,code==0xa8?a:b,csr))return false;
    dst=addend;
    return true;
}
}
