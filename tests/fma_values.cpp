#include "../src/fused.hpp"
#include <immintrin.h>
#include <random>
#include <cstdio>
#include <cstring>
template<class T> __attribute__((target("fma"),noinline))
T hw(T a,T b,T c){
    if constexpr(sizeof(T)==4){
        auto reg=[](T u){return _mm_castsi128_ps(_mm_cvtsi32_si128(u));};
        return _mm_cvtsi128_si32(_mm_castps_si128(_mm_fmadd_ss(reg(a),reg(b),reg(c))));
    }else{
        auto reg=[](T u){return _mm_castsi128_pd(_mm_cvtsi64_si128(u));};
        return _mm_cvtsi128_si64(_mm_castpd_si128(_mm_fmadd_sd(reg(a),reg(b),reg(c))));
    }
}
template<class T> bool check(){
    unsigned errors=0;
    std::mt19937_64 g(3470);
    unsigned saved=_mm_getcsr();
    for(unsigned mode=0;mode<16;++mode){
        unsigned base=0x1f80u|((mode&3)<<13)|((mode&4)<<4)|((mode&8)<<12);
        for(int i=0;i<65536;++i){
            T x=g(),y=g(),z=g();
            if(i%17==0)x&=255;
            if(i%31==0)z=0;
            _mm_setcsr(base);
            auto expected=hw(x,y,z);
            unsigned csr=base;
            auto got=fused::lane(x,y,z,false,false,csr);
            if(got!=expected && ++errors<5)
                printf("FAIL mode=%u %llx %llx %llx -> %llx expected %llx\n",mode,(unsigned long long)x,(unsigned long long)y,(unsigned long long)z,(unsigned long long)got,(unsigned long long)expected);
        }
    }
    _mm_setcsr(saved);
    printf("FMA %d bit: 1048576 cases, %u mismatches\n",int(sizeof(T)*8),errors);
    return errors==0;
}
int main(){if(!__builtin_cpu_supports("fma"))return 2;bool ok=check<uint32_t>();return check<uint64_t>()&&ok?0:1;}
