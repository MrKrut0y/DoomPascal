#pragma once
#include <cstdint>
#include <type_traits>

namespace fused {
using U128=unsigned __int128;
template<typename A> inline int top(A n){
    if constexpr(sizeof(A)==8)return 63-__builtin_clzll(n);
    const auto high=uint64_t(U128(n)>>64);
    return high?127-__builtin_clzll(high):63-__builtin_clzll(uint64_t(n));
}
template<typename A> inline A jam(A n,int shift){
    constexpr int bits=sizeof(A)*8;
    if(shift<=0)return n;
    if(shift>=bits)return n!=0;
    return (n>>shift)|((n<<(bits-shift))!=0);
}
// Exact product with one rounding. A 48-bit binary32 product fits in
// 64 bits with room for carry and sticky bits. Keep the 128-bit path for doubles.
template<class T>
T lane(T x,T y,T z,bool negProd,bool negAdd,uint32_t& csr){
    constexpr int f=sizeof(T)==4?23:52, bias=sizeof(T)==4?127:1023;
    constexpr T one=T(1)<<f, sign=T(1)<<(sizeof(T)*8-1), inf=sign-one, quiet=one>>1;
    auto nan=[=](T a){return (a&~sign)>inf;};
    auto snan=[=](T a){return nan(a)&&!(a&quiet);};
    if(snan(x)||snan(y)||snan(z))csr|=1;
    if(nan(x)||nan(y)||nan(z))return (nan(x)?x:nan(y)?y:z)|quiet;
    // An invalid operation (0 * infinity or cancellation of infinities)
    // suppresses this lane's denormal flag. Keep earlier lanes' flags.
    bool denormal=false;
    auto clean=[&](T a)->T{
        if((a&~sign)!=0 && (a&~sign)<one){
            if(csr&64)return a&sign;
            denormal=true;
        }
        return a;
    };
    x=clean(x);y=clean(y);z=clean(z);
    bool p=bool((x^y)&sign)^negProd,q=bool(z&sign)^negAdd;
    x&=~sign;y&=~sign;z&=~sign;
    const unsigned rc=(csr>>13)&3;
    if(x==inf||y==inf){
        if(!x || !y || (z==inf && p!=q)){csr|=1;return sign|inf|quiet;}
        if(denormal)csr|=2;
        return (p?sign:0)|inf;
    }
    if(denormal)csr|=2;
    if(z==inf)return (q?sign:0)|inf;
    auto mant=[=](T a){return (a&(one-1))|(a>=one?one:0);};
    auto exp=[=](T a){return int(a>=one?a>>f:1)-bias-f;};
    using Acc=std::conditional_t<sizeof(T)==4,uint64_t,U128>;
    constexpr int lead=sizeof(Acc)==8?62:122, limit=sizeof(Acc)*8-2;
    Acc a=Acc(mant(x))*mant(y),b=mant(z);
    if(!a&&!b)return (p==q?p:rc==1)?sign:0;
    int ea=-9999,eb=-9999;
    if(a){int k=top(a);ea=exp(x)+exp(y)+k;a<<=lead-k;}
    if(b){int k=top(b);eb=exp(z)+k;b<<=lead-k;}
    int e=ea>eb?ea:eb;
    a=jam(a,e-ea);b=jam(b,e-eb);
    if(p!=q && a==b)return rc==1?sign:0;
    bool minus=a>=b?p:q;
    const T s=minus?sign:0;
    Acc v=p==q?a+b:a>=b?a-b:b-a;
    int k=top(v);
    int power=e-lead+k;
    int shift=k-f+(power<1-bias?1-bias-power:0);
    if(shift>limit){v=jam(v,shift-limit);shift=limit;}
    Acc rounded;
    if(shift>0){
        rounded=v>>shift;
        Acc rem=v-(rounded<<shift),half=Acc(1)<<(shift-1);
        if(rem){
            csr|=32;
            if(power<1-bias)csr|=16;
            if(rc==0?(rem>half || (rem==half && (rounded&1))):(rc==(minus?1u:2u)))++rounded;
        }
    }else rounded=v<<(-shift);
    if(power<1-bias)power=1-bias;
    if(rounded>=2*one){rounded>>=1;++power;}
    if(power>bias){
        csr|=40;
        return s|(rc==0 || rc==(minus?1u:2u)?inf:inf-1);
    }
    if(rounded<one){
        if(csr&0x8000){csr|=48;return s;}
        return s|T(rounded);
    }
    return s|(T(power+bias)<<f)|(T(rounded)&(one-1));
}
}
