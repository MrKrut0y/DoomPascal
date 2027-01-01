#pragma once
// Same fault path on both kinds of machine. Only CPUs that can execute
// F16C use a test marker and run the hardware reference as well.
#define HALF_CASE(name,op,save) \
    extern "C" void name(const void*,void*,int); \
    extern "C" char name##_marker[],name##_code[]; \
    asm(".text\n.p2align 6\n" #name ":\n" \
        "vmovdqu (%rcx),%ymm0\nvmovdqu %ymm0,%ymm1\n" \
        "test %r8d,%r8d\njz " #name "_code\n" #name "_marker: ud2\n" \
        #name "_code: " op "\n" save "\n" \
        "vstmxcsr 32(%rdx)\nvzeroupper\nret\n");
HALF_CASE(pack4,"vcvtps2ph $0,%xmm0,%xmm0","vmovdqu %ymm0,(%rdx)")
HALF_CASE(pack8,"vcvtps2ph $4,%ymm0,%xmm1","vmovdqu %ymm1,(%rdx)")
HALF_CASE(store4,"vcvtps2ph $0,%xmm0,1(%rdx)","")
HALF_CASE(store8,"vcvtps2ph $0,%ymm0,1(%rdx)","")
HALF_CASE(expand4,"vcvtph2ps %xmm0,%xmm0","vmovdqu %ymm0,(%rdx)")
HALF_CASE(expand8,"vcvtph2ps %xmm0,%ymm1","vmovdqu %ymm1,(%rdx)")
HALF_CASE(load4,"vcvtph2ps (%rcx),%xmm1","vmovdqu %ymm1,(%rdx)")
HALF_CASE(load8,"vcvtph2ps (%rcx),%ymm1","vmovdqu %ymm1,(%rdx)")
#undef HALF_CASE
struct HalfTrial {void (*run)(const void*,void*,int);char *marker,*code;};
#define HALF_ENTRY(n) {n,n##_marker,n##_code}
static HalfTrial half_trials[]={
    HALF_ENTRY(pack4), HALF_ENTRY(pack8), HALF_ENTRY(store4), HALF_ENTRY(store8),
    HALF_ENTRY(expand4), HALF_ENTRY(expand8), HALF_ENTRY(load4), HALF_ENTRY(load8)
};
#undef HALF_ENTRY
static bool check_half(const LONG64* stats,bool hw){
    using namespace cpu_lab;
    // The exact in-place form from issue 20. Both positive and negative
    // fixed answers below are independent of any conversion routine.
    const unsigned char reported[]={0xc4,0xe3,0x79,0x1d,0xc0,0x00};
    if(std::memcmp(pack4_code,reported,sizeof reported))return false;
    const TestVec single={0x3f800000,0xc0000000,0x80000000,0x33800000,
                          0x7f800000,0x477fe000,0x38800000,0x7fc00000};
    const TestVec half={0xc0003c00,0x00018000,0x7bff7c00,0x7e000400,1,2,3,4};
    const unsigned saved=_mm_getcsr();
    const auto prior=stats[exceptions];
    for(unsigned i=0;i<8;i++){
        const auto& t=half_trials[i];
        const auto& input=i<4?single:half;
        const auto& answer=i<4?half:single;
        const bool store=i==2 || i==3;
        const unsigned n=(i<4?8:16)<<(i&1);
        std::array<unsigned char,36> ref{},got{},expected{};
        got.fill(0xa5);ref.fill(0xa5);
        if(store)expected.fill(0xa5);
        std::memcpy(expected.data()+store,answer.data(),n);
        const uint32_t csr=0x9fc0; // DAZ and FTZ, half subnormal stays nonzero
        std::memcpy(expected.data()+32,&csr,4);
        if(hw){_mm_setcsr(csr);t.run(input.data(),ref.data(),0);}
        _mm_setcsr(csr);t.run(input.data(),got.data(),hw);
        _mm_setcsr(saved);
        if(got!=expected || (hw && got!=ref))return false;
    }
    if(stats[exceptions]-prior!=8 || stats[half_packs]!=4 || stats[half_expands]!=4 ||
       stats[unknown] || stats[bad_context])return false;
    std::printf("PASS VCVTPS2PH XMM/YMM, register and memory, F16C hardware=%s\n",hw?"yes":"no");
    std::puts("PASS VCVTPH2PS XMM/YMM, register and memory, subnormal, NaN and upper lanes");
    return true;
}
