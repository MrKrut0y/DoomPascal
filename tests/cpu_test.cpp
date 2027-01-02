#define WIN32_LEAN_AND_MEAN
#include "../src/cpu_lab.hpp"
#include <cstdio>
#include <random>
#include <chrono>
#include <algorithm>
#include <array>
#include <cassert>
using TestVec=std::array<uint32_t,8>;
#include "half_checks.hpp"

// This marker and the bridge exist only in the separate test program.
// On AVX-only hardware the test executes the real AVX2 instruction and faults there.
extern "C" char marker,comparison,fmarker,fcompare[];
extern "C" char chain_marker,chain_first[],chain_end[];
extern "C" char mix_marker,mix_first[],load_marker,load_first[],bit_marker,bit_first[];
extern "C" void run_load(const TestVec*,TestVec*,int);
extern "C" void run_bit(const TestVec*,TestVec*,int);
extern "C" char interleave_marker,interleave_first[];
extern "C" char sse_marker,sse_first[];
extern "C" void run_sse(const TestVec*,TestVec*,int);
asm(".text\n.p2align 7\nrun_sse:\n"
    "vmovdqu (%rcx),%ymm3\nvmovdqu 32(%rcx),%ymm4\nvmovdqu 64(%rcx),%ymm2\n"
    "test %r8d,%r8d\njz sse_first\nsse_marker: ud2\n"
    "sse_first: vfmadd231ps %xmm4,%xmm4,%xmm3\n"
    "movaps %xmm3,%xmm2\nshufps $27,%xmm2,%xmm2\nmulps %xmm4,%xmm2\n"
    "vfmadd231ps %xmm2,%xmm4,%xmm3\n"
    "movups (%rcx),%xmm5\nmovaps %xmm5,%xmm1\nmovss %xmm2,%xmm1\n"
    "addss %xmm5,%xmm1\naddps %xmm2,%xmm5\nmovss %xmm1,%xmm5\n"
    "vfmadd213ps (%rcx),%xmm5,%xmm3\n"
    "vmovdqu %ymm3,(%rdx)\nvmovdqu %ymm2,32(%rdx)\nvzeroupper\nret\n");
extern "C" void run_interleave(const TestVec*,TestVec*,int);
asm(".text\n.p2align 7\nrun_interleave:\n"
    "vmovdqu (%rcx),%ymm3\nvmovdqu 32(%rcx),%ymm4\n"
    "test %r8d,%r8d\njz interleave_first\ninterleave_marker: ud2\n"
    "interleave_first: vfmadd231ps %xmm4,%xmm4,%xmm3\n"
    "vunpcklps %xmm4,%xmm3,%xmm3\nvblendps $4,%xmm4,%xmm3,%xmm3\n"
    "vfmadd231ps %xmm4,%xmm4,%xmm3\n"
    "vmovdqu %ymm3,(%rdx)\nvzeroupper\nret\n");
asm(".text\n.p2align 7\nrun_load:\n"
    "vmovdqu (%rcx),%ymm3\nvmovdqu 32(%rcx),%ymm4\n"
    "test %r8d,%r8d\njz load_first\nload_marker: ud2\n"
    "load_first: vfmadd231ps %xmm4,%xmm4,%xmm3\n"
    "vbroadcastss 64(%rcx),%xmm1\nvmulps %xmm3,%xmm1,%xmm1\n"
    "vfmadd213ps (%rcx),%xmm4,%xmm1\n"
    "vmovdqu %ymm1,(%rdx)\nvzeroupper\nret\n"
    ".p2align 7\nrun_bit:\n"
    "vmovdqu (%rcx),%ymm3\nvmovdqu 32(%rcx),%ymm4\n"
    "test %r8d,%r8d\njz bit_first\nbit_marker: ud2\n"
    "bit_first: vpcmpeqd %ymm4,%ymm3,%ymm2\n"
    "vpxor %ymm3,%ymm2,%ymm2\nvpor %ymm4,%ymm2,%ymm2\n"
    "vmovdqu %ymm2,(%rdx)\nvzeroupper\nret\n");
extern "C" void run_mix(const TestVec*,TestVec*,int);
asm(".text\nrun_mix:\n"
    "vmovdqu (%rcx),%ymm3\nvmovdqu 32(%rcx),%ymm4\nvmovdqu 64(%rcx),%ymm2\n"
    "test %r8d,%r8d\njz mix_first\n"
    "mix_marker: ud2\n"
    "mix_first: vfmadd231ps %xmm2,%xmm4,%xmm3\n"
    "vmovaps %xmm3,%xmm0\nvshufps $27,%xmm0,%xmm0,%xmm0\n"
    "vfmadd231ps %xmm2,%xmm4,%xmm0\n"
    "vmovdqu %ymm0,(%rdx)\nvzeroupper\nret\n");
extern "C" void run_chain(const TestVec*,TestVec*,int);
asm(".text\nrun_chain:\n"
    "vmovdqu 32(%rcx),%ymm3\nvmovdqu 64(%rcx),%ymm4\n"
    "xor %eax,%eax\ntest %r8d,%r8d\njz chain_first\n"
    "chain_marker: ud2\n"
    "chain_first: vfmadd213ps (%rcx,%rax,1),%xmm4,%xmm3\n"
    "vfmadd213ps (%rcx,%rax,1),%xmm4,%xmm3\n"
    "vfmadd213ps (%rcx,%rax,1),%xmm4,%xmm3\n"
    "vfmadd213ps (%rcx,%rax,1),%xmm4,%xmm3\n"
    "chain_end: vmovdqu %ymm3,(%rdx)\nvzeroupper\nret\n");
extern "C" void run_fma(const TestVec*,TestVec*,int);
asm(".text\nrun_fma:\n"
    "vmovdqu 32(%rcx),%ymm3\nvmovdqu 64(%rcx),%ymm4\n"
    "xor %eax,%eax\ntest %r8d,%r8d\njz fcompare\n"
    "fmarker: ud2\n"
    "fcompare: vfmadd213ps (%rcx,%rax,1),%xmm4,%xmm3\n"
    "vmovdqu %ymm3,(%rdx)\nvzeroupper\nret\n");
extern "C" void run_compare(const TestVec*,const TestVec*,TestVec*,int);
asm(".text\nrun_compare:\n"
    "vmovdqu (%rcx),%ymm0\nvmovdqu (%rdx),%ymm2\n"
    "test %r9d,%r9d\njz comparison\n"
    "marker: ud2\n"
    "comparison: vpcmpeqd %ymm2,%ymm0,%ymm2\n"
    "vmovdqu %ymm2,(%r8)\nvmovdqu %ymm0,32(%r8)\nvzeroupper\nret\n");

static LONG CALLBACK bridge(EXCEPTION_POINTERS* p){
    auto addr=p->ExceptionRecord->ExceptionAddress;
    if(p->ExceptionRecord->ExceptionCode==EXCEPTION_ILLEGAL_INSTRUCTION){
        for(auto& step:half_trials)if(addr==step.marker){
            auto record=*p->ExceptionRecord;
            record.ExceptionAddress=step.code;
            p->ContextRecord->Rip=uintptr_t(step.code);
            EXCEPTION_POINTERS event{&record,p->ContextRecord};
            if(cpu_lab::on_fault(&event)!=EXCEPTION_CONTINUE_EXECUTION)std::abort();
            return EXCEPTION_CONTINUE_EXECUTION;
        }
    }
    if(p->ExceptionRecord->ExceptionCode!=EXCEPTION_ILLEGAL_INSTRUCTION ||
       (addr!=&sse_marker && addr!=&interleave_marker && addr!=&marker && addr!=&fmarker && addr!=&chain_marker && addr!=&mix_marker && addr!=&load_marker && addr!=&bit_marker))return EXCEPTION_CONTINUE_SEARCH;
    auto record=*p->ExceptionRecord;
    record.ExceptionAddress=addr==&sse_marker?sse_first:addr==&interleave_marker?interleave_first:addr==&load_marker?load_first:addr==&bit_marker?bit_first:addr==&marker?&comparison:addr==&chain_marker?chain_first:addr==&mix_marker?mix_first:fcompare;
    EXCEPTION_POINTERS test{&record,p->ContextRecord};
    test.ContextRecord->Rip=reinterpret_cast<uintptr_t>(record.ExceptionAddress);
    LONG result=cpu_lab::on_fault(&test);
    if(result!=EXCEPTION_CONTINUE_EXECUTION)std::abort();
    return EXCEPTION_CONTINUE_EXECUTION;
}

int main(){
    using namespace cpu_lab;
    Op op{};
    const unsigned char sample[]={0xc5,0xfd,0x76,0xd2};
    assert(decode(sample,4,op) && op.dst==2 && op.lhs==0 && op.rhs==2 && op.size==4);
    for(unsigned n=0;n<4;++n) assert(!decode(sample,n,op));
    for(unsigned i=0;i<4096;++i){
        unsigned l=i&15,r=(i>>4)&15,d=i>>8;
        unsigned char bytes[]={0xc4,(unsigned char)(0xe1^((d&8)<<4)^((r&8)<<2)),
           (unsigned char)(0x7d^(l<<3)),0x76,(unsigned char)(0xc0|((d&7)<<3)|(r&7))};
        assert(decode(bytes,5,op) && op.dst==d && op.lhs==l && op.rhs==r && op.size==5);
        assert(!decode(bytes,4,op));
        if(r<8){
            unsigned char shortop[]={0xc5,(unsigned char)(bytes[2]|(bytes[1]&128)),0x76,bytes[4]};
            assert(decode(shortop,4,op) && op.dst==d && op.lhs==l && op.rhs==r && op.size==4);
        }
        bytes[4]&=0x3f;
        assert(decode(bytes,5,op)==((r&7)!=4 && (r&7)!=5));
    }
    for(unsigned i=0;i<256;++i){
        unsigned char bad[]={0xc5,0xfd,(unsigned char)i,0xd2};
        if(decode(bad,4,op))assert(op.size==4 && op.kind!=Kind::invalid);
    }
    const unsigned char incomplete[]={0xc4,0xe2,0x59,0xa8,0x1c};
    assert(!decode(incomplete,5,op));
    assert(decode(reinterpret_cast<const unsigned char*>(fcompare),6,op) && op.kind==Kind::fma && op.size==6 && op.memory);
    CONTEXT empty{};
    assert(!apply(empty,Op{2,0,2,4}));
    std::puts("PASS decoder: 6144 VPCMPEQD register forms and FMA3 memory decoding");
    LONG64 stats[field_count]{};
    LONG64 threads[threadWords]{};
    start(stats,threads);
    const bool hw=stats[state]==native;
    const bool hf=__builtin_cpu_supports("fma");
    if(hw && !hf){std::puts("AVX2 without FMA3 is outside this test profile");return 2;}
    if(!hw && stats[state]!=enabled){std::puts("AVX or Windows extended state unavailable");return 2;}
    std::puts(hw?"AVX2=yes, using a test-only exception marker":"AVX2=no, using the real processor exception");
    PVOID test=nullptr;
    const bool h16=__builtin_cpu_supports("f16c");
    if(hw || hf || h16){
        image=GetModuleHandleW(nullptr);
        counters=stats;
        test=AddVectoredExceptionHandler(1,bridge);
        if(!test)return 3;
    }
    std::mt19937 gen(3470);
    constexpr unsigned trials=16384;
    for(unsigned i=0;i<trials;++i){
        TestVec x{},y{},expect{},dst[2]{},ref[2]{};
        for(unsigned j=0;j<8;++j){
            x[j]=i?gen():0;
            y[j]=i && ((i>>j)&1)?(x[j]^(gen()|1u)):x[j];
            expect[j]=x[j]==y[j]?UINT32_MAX:0;
        }
        if(hw)run_compare(&x,&y,ref,0);
        run_compare(&x,&y,dst,hw);
        if(dst[0]!=expect || dst[1]!=x || (hw && ref[0]!=dst[0]) || stats[handled]!=i+1){
            std::printf("FAIL vector=%u handled=%lld unsupported=%lld context=%lld\n",i,stats[handled],stats[unknown],stats[bad_context]);
            return 4;
        }
    }
    for(unsigned i=0;i<4096;i++){
        TestVec inputs[3]{},result{},reference{},expected{};
        for(int j=0;j<8;++j){
            auto a=int32_t(gen()%101)-50,b=int32_t(gen()%101)-50,c=int32_t(gen()%101)-50;
            inputs[0][j]=uint32_t(0); // source in memory
            float vals[4]={float(c),float(a),float(b),j<4?float(a*b+c):0.f};
            for(int k=0;k<3;k++)std::memcpy(&inputs[k][j],vals+k,4);
            std::memcpy(&expected[j],vals+3,4);
        }
        if(hf)run_fma(inputs,&reference,0);
        run_fma(inputs,&result,hf);
        if(result!=expected || (hf && reference!=result) || stats[fmas]!=i+1){
            std::printf("FAIL FMA3 memory trial %u, context errors=%lld\n",i,stats[bad_context]);return 5;
        }
    }
    // Use the same data and number of operations for both timings.
    const auto count_before=stats[fmas];
    batch_fma=true; // also exercise the fallback via the marker on FMA-capable hosts
    TestVec data[3]{},output{};
    for(unsigned j=0;j<8;j++){
        data[0][j]=0x3f800000;data[1][j]=0x40000000;data[2][j]=0x40000000;
    }
    auto timing=[&](bool chain){
        using namespace std::chrono;
        double samples[5];
        for(auto& t:samples){
            auto start=steady_clock::now();
            for(unsigned i=0;i<1024;i++){
                if(chain)run_chain(data,&output,hf);
                else for(unsigned k=0;k<4;k++)run_fma(data,&output,hf);
            }
            t=duration<double,std::micro>(steady_clock::now()-start).count()/4096;
        }
        std::sort(samples,samples+5);
        return samples[2];
    };
    auto single=timing(false);
    if(output[0]!=0x40a00000 || stats[batched]!=0)return 6; // 2*2+1=5
    auto grouped=timing(true);
    for(unsigned i=0;i<8;++i)
        if(output[i]!=(i<4?0x423c0000u:0u))return 7; // 2 -> 5 -> 11 -> 23 -> 47
    if(stats[batched]!=15360 || stats[fmas]!=count_before+40960 ||
       stats[unknown] || stats[bad_context] || !stats[timed])return 8;
    static_assert(field_count==302);
    if(stats[exceptions]+stats[batched]!=stats[fmas]+stats[handled] ||
       !stats[form_base+12*8+2] || !stats[cache_hits] || !stats[hot_samples]){
        std::puts("FAIL instruction cache or timing coverage");return 9;
    }
    const auto prior=stats[exceptions],saved=stats[batched];
    auto t0=std::chrono::steady_clock::now();
    for(unsigned t=0;t<4096;++t){
        for(unsigned j=0;j<4;++j)data[0].at(j)=0x3f800000+j*0x100000;
        run_mix(data,&output,hf);
        for(unsigned j=0;j<8;++j){
            auto expected=j<4?0x41100000u+((3-j)<<17):0u;
            if(output[j]!=expected){std::printf("FAIL mixed chain lane %u\\n",j);return 10;}
        }
    }
    auto operation_us=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-t0).count()/8192;
    if(stats[batched]-saved!=4096 || stats[exceptions]-prior!=4096 ||
       !stats[packed_samples] || !stats[gap_samples] || stats[unknown] || stats[bad_context]){
        std::puts("FAIL packed FMA / mixed chain coverage");return 11;
    }
    auto calls0=stats[exceptions],fma0=stats[batched],avx0=stats[avx_grouped];
    for(int j=0;j<8;++j){
        data[0][j]=0x3f800000;data[1][j]=0x40000000;data[2][j]=0x40400000;
    }
    for(int t=0;t<4096;++t){
        run_load(data,&output,hf);
        for(int j=0;j<8;++j)if(output[j]!=(j<4?0x41f80000u:0u))return 12; // (1+2*2)*3*2+1
        run_bit(data,&output,hw);
        for(int j=0;j<8;++j)if(output[j]!=0x7f800000u)return 13;
    }
    if(stats[exceptions]-calls0!=8192 || stats[batched]-fma0!=4096 ||
       stats[avx_grouped]-avx0!=8192 || !stats[memory_gap_samples] ||
       stats[unknown] || stats[bad_context])return 14;
    auto initial=stats[exceptions],grouped_before=stats[batched];
    for(int t=0;t<4096;++t){
        run_interleave(data,&output,hf);
        for(int j=0;j<8;++j)if(output[j]!=(j>=4?0u:j==0?0x41100000u:0x40c00000u))return 15;
    }
    LONG64 misses=0;
    for(int i=fill_base;i<split_hits;++i)misses+=stats[i];
    if(stats[exceptions]-initial!=4096 || stats[batched]-grouped_before!=4096 ||
       stats[cache_hits]+misses!=stats[exceptions] || stats[process_id]!=GetCurrentProcessId())return 16;
    auto calls=stats[exceptions],before=stats[fmas],links=stats[legacy_links];
    auto bits=[](float v){uint32_t u;std::memcpy(&u,&v,4);return u;};
    for(unsigned t=0;t<4096;++t){
        TestVec actual[2]{},ref[2]{},expected[2]{};
        float x[4],y[4],a[4];
        for(unsigned j=0;j<4;++j){
            x[j]=float(gen()%8+1);y[j]=float(gen()%5+1);
            data[0][j]=bits(x[j]);data[1][j]=bits(y[j]);
            expected[1][4+j]=data[2][4+j]=gen();
            a[j]=x[j]+y[j]*y[j];
        }
        for(unsigned j=0;j<4;++j){
            float b=a[3-j]*y[j];
            expected[0][j]=bits((a[j]+b*y[j])*(x[j]+b)+x[j]);
            expected[1][j]=bits(b);
        }
        if(hf)run_sse(data,ref,0);
        run_sse(data,actual,hf);
        for(int k=0;k<2;k++)if(actual[k]!=expected[k] || (hf && ref[k]!=actual[k])){
            std::printf("FAIL SSE chain %u vector %d\n",t,k);return 17;
        }
    }
    if(stats[exceptions]-calls!=4096 || stats[fmas]-before!=12288 ||
       stats[legacy_links]-links!=8192 || stats[extended_links]<4096 ||
       stats[unknown] || stats[bad_context])return 18;
    if(!check_half(stats,h16)){std::puts("FAIL F16C conversion or exception counters");return 20;}
    // A silent numeric test: four independent decaying signals, 4 fused
    // stages per step. Check the first attack and tiny, near-silent tails
    // with the common audio MXCSR settings, without opening any sound device.
    const unsigned original=_mm_getcsr();
    for(unsigned mode:{0x1f80u,0x9fc0u}){
        TestVec signal[3]{},actual{},expected{};
        signal[2].fill(0x3f700000u);
        for(unsigned t=0;t<4096;++t){
            for(unsigned j=0;j<4;++j)
                signal[0][j]=t%512==0 ? (0x3d800000u-(j<<23))|((j&1)<<31) : 0u;
            _mm_setcsr(mode);
            if(hf)run_chain(signal,&expected,0);
            else for(unsigned j=0;j<4;++j){
                unsigned csr=mode;
                auto x=signal[1][j];
                for(int n=0;n<4;++n)x=fused::lane(x,signal[2][j],signal[0][j],false,false,csr);
                expected[j]=x;
            }
            _mm_setcsr(mode);
            run_chain(signal,&actual,hf);
            if(expected!=actual){std::puts("FAIL signal decay");return 22;}
            signal[1]=actual;
        }
    }
    _mm_setcsr(original);
    auto row=threads+threadStride*((GetCurrentThreadId()>>2)%threadSlots);
    if(row[1]!=stats[timed] || row[3]!=stats[ticks] || row[4]!=stats[peak_ticks] ||
        row[5]!=stats[slow_samples] || !row[6] || !row[2])return 21;
    std::puts("PASS guarded FMA reads, 32768 signal decay values and per-thread timing");
    if(test)RemoveVectoredExceptionHandler(test);
    stop();
    std::printf("PASS Windows exceptions=%lld incorrect=0, all eight lanes, source preserved\n",stats[handled]);
    std::printf("PASS VFMADD213PS memory exceptions=%lld incorrect=0, FMA3 hardware=%s\n",count_before,hf?"yes (test marker)":"no (real fault)");
    std::printf("PASS FMA3 chains: %lld exceptions avoided; synthetic us/op single=%.3f grouped=%.3f\n",saved,single,grouped);
    LARGE_INTEGER freq{};QueryPerformanceFrequency(&freq);
    double us=1.e6/freq.QuadPart;
    std::printf("PASS cache: %lld/%lld hits; mean hit lookup %.3f us\n",
        stats[cache_hits],stats[exceptions],us*stats[hot_lookup_ticks]/stats[hot_samples]);
    std::printf("PASS VFMADD231PS: 4096 mixed chains, %.3f us/op, sampled fast=%lld grouped across gaps=%lld\n",
        operation_us,stats[packed_samples],stats[gap_samples]);
    std::puts("PASS mixed memory FMA3 and AVX2: 20480 instructions, 8192 exceptions, 12288 avoided");
    std::puts("PASS unpack and blend: 4096 extra FMA3 operations grouped, cache totals verified");
    std::puts("PASS SSE gaps: 12288 FMA3 operations, 4096 exceptions, 8192 SSE links, YMM preserved");
    if(!stats[plan_samples])return 19;
    std::printf("PASS verified chain replay, sampled hits=%lld\n",stats[plan_samples]);
    return 0;
}
