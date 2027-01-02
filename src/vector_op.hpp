#pragma once
#include "fused.hpp"
#include <cstring>
#include <cstdint>

namespace cpu_lab {
enum class Kind { invalid, fma, integer, broadcast, gather, bmi, movbe, ps2ph, ph2ps };
struct Op {
    unsigned dst=0,lhs=0,rhs=0,size=0;
    Kind kind=Kind::invalid;
    unsigned map=0,code=0,width=0,bytes=0,pp=0,imm=0;
    bool wide=false,memory=false;
    int base=-1,index=-1;
    unsigned scale=0;
    int32_t disp=0;
};
inline bool classify_integer(Op& o,bool& imm){
    auto c=o.code;
    if(o.map==2 && o.width==16 && (c==0xf7 || (!o.pp && (c==0xf2 || c==0xf5)))){
        o.kind=Kind::bmi;o.bytes=o.wide?8:4;return true;
    }
    if(o.pp!=1)return false;
    if(o.map==2 && !o.wide && c==0x90 && o.memory && (o.rhs&7)==4 && o.dst!=o.lhs){
        o.kind=Kind::gather;o.bytes=4;return true;
    }
    if(o.map==2 && !o.wide && (c==0x58||c==0x59||c==0x78||c==0x79) && !o.lhs){
        o.kind=Kind::broadcast;o.bytes=c==0x58?4:c==0x59?8:c==0x78?1:2;return true;
    }
    if(o.width!=32)return false;
    o.kind=Kind::integer;
    if(o.map==1)switch(c){
        case 0x74:case 0x75:case 0x76:case 0x64:case 0x65:case 0x66:
        case 0xdb:case 0xdf:case 0xeb:case 0xef:case 0xd4:
        case 0xf8:case 0xf9:case 0xfa:case 0xfb:
        case 0xfc:case 0xfd:case 0xfe:return true;
        case 0xd7:return !o.lhs && !o.memory;
        case 0x72:imm=true;return !o.memory && (o.dst==2||o.dst==4||o.dst==6);
        case 0xf2:case 0xe2:case 0xd2:o.bytes=16;return true;
    }
    if(o.map==2)switch(c){
        case 0x00:case 0x29:case 0x37:case 0x39:case 0x3b:
        case 0x3d:case 0x3f:case 0x40:return true;
        case 0x25:o.bytes=16;return !o.lhs;
        case 0x36:return !o.wide;
    }
    if(o.map==3){
        imm=true;
        if(c==0x0e)return true;
        if(c==0x39)return !o.memory && !o.lhs && !o.wide;
        if(c==0x38){o.bytes=16;return !o.wide;}
    }
    return false;
}
inline bool address_tail(const unsigned char* p,unsigned size,Op& op,unsigned n,unsigned mod,unsigned rm,unsigned b,unsigned x,bool immediate) noexcept {
    if(op.memory){
        if(rm==4){
            if(n>=size)return false;
            unsigned sib=p[n++];
            op.scale=sib>>6;
            unsigned idx=((sib>>3)&7)|x;
            if(op.kind==Kind::gather && (idx==op.dst || idx==op.lhs))return false;
            if(idx!=4 || op.kind==Kind::gather)op.index=int(idx);
            rm=sib&7;
            if(mod||rm!=5)op.base=int(rm|b);
        }else op.base=(!mod && rm==5)?16:int(rm|b);
        if(mod==1){
            if(n>=size)return false;
            op.disp=int8_t(p[n++]);
        }else if(mod==2 || (!mod && rm==5)){
            if(n+4>size)return false;
            std::memcpy(&op.disp,p+n,4);n+=4;
        }
    }
    if(immediate){if(n>=size)return false;op.imm=p[n++];}
    op.size=n;
    return true;
}
inline bool decode(const unsigned char* p,unsigned size,Op& op) noexcept {
    op={};
    if(size<4)return false;
    const unsigned small=p[0]==0x66;
    const unsigned rex=(p[small]&0xf0)==0x40;
    const unsigned off=small+rex;
    bool swap=size>=4+off && p[off]==0x0f && p[off+1]==0x38 && p[off+2]==0xf0;
    if(!swap && p[0]!=0xc4 && p[0]!=0xc5)return false;
    const unsigned ext=swap?off:p[0]==0xc4;
    if(size<4+ext)return false;
    unsigned vex=p[1+ext],m=p[3+ext],mod=m>>6,rm=m&7;
    unsigned b=ext&&!(p[1]&32)?8:0,x=ext&&!(p[1]&64)?8:0;
    op.dst=((m>>3)&7)|((p[1]&128)?0:8);
    op.lhs=((vex>>3)^15u)&15;
    op.rhs=rm|b;
    op.map=ext?p[1]&31:1;
    op.code=p[2+ext];
    op.pp=vex&3;
    op.wide=ext && (vex&128);
    op.width=op.bytes=(vex&4)?32:16;
    op.memory=mod!=3;
    bool immediate=false;
    if(swap){
        if(!op.memory)return false;
        unsigned flags=rex?p[small]&15:0;
        op.dst=((m>>3)&7)|((flags&4)<<1);
        op.kind=Kind::movbe;op.bytes=(flags&8)?8:small?2:4;
        b=(flags&1)<<3;x=(flags&2)<<2;
    }else if((op.map==3 && op.code==0x1d) || (op.map==2 && op.code==0x13)){
        // F16C requires VEX.66.W0 and reserved vvvv=1111 (decoded lhs=0).
        if(op.pp!=1 || op.wide || op.lhs)return false;
        immediate=op.map==3;
        op.kind=immediate?Kind::ps2ph:Kind::ph2ps;
        op.bytes=op.width/2;
        // PS2PH: ModRM.reg is the source, ModRM.r/m is the destination.
    }else if(op.map==2 && op.pp==1 && op.code>=0x96 && op.code<=0xbf && (op.code&15)>=6){
        op.kind=Kind::fma;
        if((op.code&15)>=9 && (op.code&1)){
            if(op.width!=16)return false;
            op.bytes=op.wide?8:4;
        }
    }else if(!classify_integer(op,immediate))return false;
    return address_tail(p,size,op,4+ext,mod,rm,b,x,immediate);
}
struct alignas(16) Vec { uint8_t v[32]{};
    template<class T> T get(unsigned lane)const{
        T t;std::memcpy(&t,v+lane*sizeof(T),sizeof(T));return t;
    }
    template<class T> void put(unsigned lane,T t){std::memcpy(v+lane*sizeof(T),&t,sizeof(T));}
};
template<class T>
inline void muladd(const Op& op,Vec& dst,const Vec& left,const Vec& right,uint32_t& csr){
    const unsigned low=op.code&15, order=op.code>>4;
    for(unsigned i=0;i<op.bytes/sizeof(T);i++){
        T a=dst.get<T>(i),b=left.get<T>(i),c=right.get<T>(i);
        if(order==9){T tmp=b;b=c;c=tmp;}
        if(order==10){T tmp=a;a=b;b=tmp;}
        if(order==11){T tmp=a;a=b;b=c;c=tmp;}
        const bool negate=low>=12;
        const bool sub=low==6?!(i&1):low==7?(i&1):bool(low&2);
        dst.put(i,fused::lane(a,b,c,negate,sub,csr));
    }
}
}
