"""Generate static, isolated x64 test cases and compare the fault path to real hardware."""
from pathlib import Path
import subprocess
cases=[]
def add(s,flags=0):
    cases.append((s,flags))
for op in 'vpaddb vpaddw vpaddd vpaddq vpsubb vpsubw vpsubd vpsubq vpand vpandn vpor vpxor vpcmpeqb vpcmpeqw vpcmpeqd vpcmpeqq vpcmpgtb vpcmpgtw vpcmpgtd vpcmpgtq vpminud vpminsd vpmaxsd vpmaxud vpmulld vpshufb vpermd'.split():
    for r in ['ymm2','[rcx]','[rcx+rax*4+32]']:add(f'{op} ymm3,ymm4,{r}')
for op in ['vpslld','vpsrld','vpsrad']:
    for r in ['xmm2','[rcx]','0','15','32','235']: add(f'{op} ymm3,ymm4,{r}')
for r in ['ymm2','[rcx]']:add(f'vpblendw ymm3,ymm4,{r},54')
for op in ['vpbroadcastb','vpbroadcastw','vpbroadcastd','vpbroadcastq']:
    for r in ['xmm2','[rcx]']:add(f'{op} ymm3,{r}')
for r in ['xmm2','[rcx]']:
    add(f'vpmovsxdq ymm3,{r}')
    add(f'vinserti128 ymm3,ymm4,{r},1')
add('vextracti128 xmm3,ymm4,1')
add('vpmovmskb r10d,ymm2')
add('vpgatherdd ymm3,[rcx+ymm2*4],ymm4')
for order in ['132','213','231']:
    for typ in ['ps','pd','ss','sd']:
        for op in ['vfmadd','vfmsub','vfnmadd','vfnmsub']+(['vfmaddsub','vfmsubadd'] if typ.startswith('p') else []):
            for v in (['xmm','ymm'] if typ.startswith('p') else ['xmm']):
                for r in [v+'2','[rcx+rax*2]','[rcx+128]']:
                    add(f'{op}{order}{typ} {v}3,{v}4,{r}')
for w in ['','d']:
    for r in ['r9'+w,'[rcx+rax*2]']:
        for op in ['bextr','bzhi','shlx','shrx','sarx']:
            add(f'{op} r10{w},{r},r11{w}',0x841 if op=='bextr' else 0x8c1 if op=='bzhi' else 0x8d5)
        add(f'andn r10{w},r11{w},{r}',0x8c1)
for w in ['','d','w']:add(f'movbe r10{w},[rcx+rax*2+8]')
for width in ('xmm','ymm'):
    for imm in (0,1,2,3,4,255):
        for dst in ('xmm2','xmm3'):
            add(f'vcvtps2ph {dst},{width}2,{imm}')
    for src in ('xmm3','xmm2','[rcx+rax*2+3]'):
        add(f'vcvtph2ps {width}3,{src}')
start_gaps=len(cases)
for gap in ('vmovaps xmm2,xmm3','vmovups xmm4,xmm3','vmovdqa xmm4,xmm3',
            'vmovdqu xmm3,xmm4','vshufps xmm2,xmm3,xmm4,147','vpshufd xmm4,xmm3,177',
            'vpermilps xmm3,xmm2,27','vxorps xmm2,xmm2,xmm4',
            'vmovaps xmm4,xmm3; vshufps xmm3,xmm4,xmm2,87'):
    add('vfmadd231ps xmm3,xmm4,xmm2; '+gap+'; vfmadd231ps xmm3,xmm4,xmm2')
for gap in ('vminps xmm2,xmm3,xmm4','vmaxps xmm3,xmm3,xmm4',
            'vsqrtps xmm4,xmm3','vdivps xmm4,xmm2,xmm4',
            'vmulps xmm2,xmm3,xmm4','vaddps xmm2,xmm3,xmm4','vsubps xmm2,xmm3,xmm4',
            'vmovups xmm4,[rcx]', 'vbroadcastss xmm2,[rcx+rax*4+12]',
            'vmovdqu xmm2,[rcx+32]; vandps xmm3,xmm3,xmm4; vorps xmm2,xmm2,xmm4',
            'vmovaps xmm3,xmm2; vmovaps xmm4,xmm3; vmovaps xmm2,xmm3',
            'vpermilps xmm2,[rcx+20],27', 'vmulps xmm4,xmm2,[rcx+12]'):
    add('vfmadd231ps xmm3,xmm4,xmm2; '+gap+'; vfmadd213ps xmm3,xmm4,[rcx+8]')
add('vfmadd231ps xmm3,xmm4,xmm2; vmovaps xmm3,xmm2; vfmadd231ps xmm3,xmm4,[rcx]')
for gap in ('vunpcklps xmm3,xmm2,xmm4','vunpckhps xmm4,xmm3,[rcx+4]',
            'vmovlhps xmm2,xmm4,xmm3','vmovhlps xmm4,xmm2,xmm3',
            'vblendps xmm4,xmm2,xmm3,11','vblendps xmm3,xmm3,[rcx+12],246',
            'vmovaps xmm3,[rcx]','vmovdqa xmm4,[rcx+16]',
            'vmovaps xmm4,xmm3; vmovaps xmm2,xmm3; vmovaps xmm4,xmm2; vmovaps xmm2,xmm3',
            'vmovaps xmm4,xmm3; vunpcklps xmm2,xmm3,xmm4; vmovaps xmm4,xmm2; vmovaps xmm2,xmm3; vmovlhps xmm2,xmm4,xmm3'):
    add('vfmadd231ps xmm3,xmm4,xmm2; '+gap+'; vfmadd231ps xmm3,xmm4,xmm2')
end_gaps=len(cases)
for gap in ('nop','vxorps ymm2,ymm3,ymm4','vmovaps xmm3,xmm2; nop',
            'vmovaps xmm4,xmm3; '*10+'vmovaps xmm2,xmm3'):
    add('vfmadd231ps xmm3,xmm4,xmm2; '+gap+'; vfmadd231ps xmm3,xmm4,xmm2')
add('vpcmpeqd ymm3,ymm4,ymm2; vpxor ymm4,ymm4,ymm3; vpor ymm2,ymm3,ymm2; vpmovmskb r10d,ymm2')
body=r'''
#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cstdio>
#include <random>
using Fn=void(*)(void*,void*,int);
struct Trial{Fn fn;char *fault,*target;const char* name;unsigned flags;};
static Trial* live;
static LONG CALLBACK test(EXCEPTION_POINTERS *e){
 if(e->ExceptionRecord->ExceptionAddress!=live->fault)return EXCEPTION_CONTINUE_SEARCH;
 auto rec=*e->ExceptionRecord;
 rec.ExceptionAddress=live->target;
 EXCEPTION_POINTERS copy{&rec,e->ContextRecord};
 copy.ContextRecord->Rip=uintptr_t(live->target);
 if(cpu_lab::on_fault(&copy)!=EXCEPTION_CONTINUE_EXECUTION){
    std::printf("Unsupported %s\n",live->name);std::fflush(stdout);std::exit(3);
 }
 return EXCEPTION_CONTINUE_EXECUTION;
}
'''
rows=[]
for i,(code,flags) in enumerate(cases):
    body+=f'''
extern "C" void t{i}(void*,void*,int);
extern "C" char f{i},op{i};
asm(R"(
.text
.intel_syntax noprefix
.p2align 7
t{i}:
vmovdqu ymm2,[rcx]
vmovdqu ymm3,[rcx+32]
vmovdqu ymm4,[rcx+64]
mov r10,[rcx+32]
mov r11,[rcx+64]
mov r9,[rcx+96]
xor eax,eax
test r8d,r8d
jz op{i}
cmp eax,eax
f{i}: ud2
op{i}: {code}
vmovdqu [rdx],ymm2
vmovdqu [rdx+32],ymm3
vmovdqu [rdx+64],ymm4
mov [rdx+96],r10
pushfq
pop rax
mov [rdx+104],rax
vzeroupper
ret
.att_syntax prefix
)");
'''
    rows.append(f'{{t{i},&f{i},&op{i},"{code}",{flags}}}')
body+='Trial trials[]={'+',\n'.join(rows)+'};\n'
body+=r'''
int main(){
 if(!__builtin_cpu_supports("f16c")||!__builtin_cpu_supports("avx2")||!__builtin_cpu_supports("fma")||
    !__builtin_cpu_supports("bmi2")||!__builtin_cpu_supports("bmi")||
    !__builtin_cpu_supports("movbe"))return 2;
 LONG64 stats[cpu_lab::field_count]{};
 cpu_lab::batch_fma=true; cpu_lab::image=GetModuleHandleW(nullptr);cpu_lab::counters=stats;
 auto h=AddVectoredExceptionHandler(1,test);if(!h)return 2;
 std::mt19937 g(3470);
 unsigned total=0;
 for(auto& t:trials){
    live=&t;
    for(int j=0;j<128;j++){
        alignas(16) unsigned src[40],a[28]{},b[28]{};
        for(auto& word:src)word=g();
        if(j<8 && t.name[1]=='f'){
            unsigned vals[3]={0x7fc01aaa,0x7fc02bbb,0x7fc03ccc};
            for(int k=0;k<40;k++){
                int idx=k/8==1?0:k/8==2?1:2;
                src[k]=j&(1<<idx)?vals[idx]:0x3f800000;
            }
        }
        if(strstr(t.name,"gather"))for(int k=0;k<8;k++)src[k]&=31;
        if(strstr(t.name,"vps") && j%2==0){src[0]=j%32;src[1]=0;}
        t.fn(src,a,0);
        auto before=stats[cpu_lab::batched];
        t.fn(src,b,1);
        auto index=&t-trials;
        if(stats[cpu_lab::batched]-before!=(index>=START_GAPS && index<END_GAPS)){
            std::printf("Unexpected grouping: %s\n",t.name);return 4;
        }
        if(std::memcmp(a,b,104)||((a[26]^b[26])&t.flags)){
           std::printf("Mismatch %s case %d\n",t.name,j);
           for(int k=0;k<40;k+=4)std::printf("src %d %x %x %x %x\n",k,src[k],src[k+1],src[k+2],src[k+3]);
           for(int k=0;k<27;k++)if(a[k]!=b[k])std::printf("%d %x %x\n",k,a[k],b[k]);
           return 1;
        }
        ++total;
    }
 }
 RemoveVectoredExceptionHandler(h);
 std::printf("PASS %d forms, %u comparisons against CPU\n",int(sizeof(trials)/sizeof(Trial)),total);
}
'''
src=Path('build/parity.cpp')
src.write_text(body.replace('START_GAPS',str(start_gaps)).replace('END_GAPS',str(end_gaps)))
subprocess.run(['g++','-std=c++17','-static','-mno-avx','-O2',src,'-o','build/parity.exe'],check=True)
subprocess.run([Path('build/parity.exe').absolute()],check=True)
