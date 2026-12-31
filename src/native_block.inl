// Included inside cpu_lab. This is a fixed AVX1 kernel, not a JIT. Only the
// register indices and read layout come from the validated instruction plan.
constexpr unsigned block_limit=8;
inline void compile_blocks(Plan& p) noexcept {
    for(unsigned i=0;i<p.steps;){
        auto& first=p.step[i];
        unsigned count=0,loads=0;
        const auto& base=first.op;
        while(count<block_limit && i+count<p.steps){
            const auto& s=p.step[i+count];
            const auto& o=s.op;
            if(s.count || o.kind!=Kind::fma || o.width!=16 || o.bytes!=16 || o.wide ||
               (o.code!=0xb8 && o.code!=0xa8 && o.code!=0x98))break;
            if(o.memory){
                // Only exact, ascending, non-overlapping spans. No RIP-relative
                // addressing, stores, changes to GPRs or gaps inside the block.
                if(!base.memory || o.base==16 || o.base!=base.base || o.index!=base.index ||
                   o.scale!=base.scale || int64_t(o.disp)!=int64_t(base.disp)+16*loads)break;
                ++loads;
            }
            ++count;
        }
        first.run=count>=2?count:0;
        first.loads=loads;
        i+=count?count:1;
    }
}

__attribute__((target("avx,no-avx2,no-fma"),noinline))
inline bool run_block(CONTEXT& c,ChainState& chain,Sample* sample,const PlanStep* s) noexcept {
    alignas(16) M128A data[block_limit];
    if(s->loads){
        auto addr=address(c,s->op);
        const SIZE_T bytes=16*s->loads;
        if(addr<65536 || bytes>page_left(addr) || addr+bytes<addr)return false;
        SIZE_T got=0;
        const auto t=sample?stamp():0;
        const bool ok=ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<const void*>(addr),
                                        data,bytes,&got) && got==bytes;
        if(sample)sample->reads+=stamp()-t;
        if(!ok)return false; // no commit, retry through the ordinary per-op path
        if(sample)sample->saved_reads+=s->loads-1;
    }
    const auto t=sample?stamp():0;
    const unsigned saved=_mm_getcsr();
    auto* regs=c.FltSave.XmmRegisters;
    unsigned read=0,csr=c.MxCsr;
    _mm_setcsr(0x1f80);
    for(unsigned i=0;i<s->run;++i){
        const auto& o=s[i].op;
        __m128 d,a,b;
        std::memcpy(&d,regs+o.dst,16);
        std::memcpy(&a,regs+o.lhs,16);
        std::memcpy(&b,o.memory?data+read++:regs+o.rhs,16);
        // AVX1 handles all four exact float products in one double vector.
        // Match packed_result's rounding guards and preserve all guest flags.
        __m128 x=o.code==0xb8?a:d,y=o.code==0xa8?a:b,z=o.code==0xb8?d:o.code==0xa8?b:a;
        auto sum=_mm256_add_pd(_mm256_mul_pd(_mm256_cvtps_pd(x),_mm256_cvtps_pd(y)),
                               _mm256_cvtps_pd(z));
        auto f=_mm256_cvtpd_ps(sum);
        asm volatile("" : "+x"(f) : : "memory");
        const unsigned flags=_mm_getcsr()&63;
        auto lo=_mm_castpd_ps(_mm256_castpd256_pd128(sum));
        auto hi=_mm_castpd_ps(_mm256_extractf128_pd(sum,1));
        auto low=_mm_castps_si128(_mm_shuffle_ps(lo,hi,_MM_SHUFFLE(2,0,2,0)));
        auto tie=_mm_cmpeq_epi32(_mm_and_si128(low,_mm_set1_epi32(0x1fffffff)),_mm_set1_epi32(0x10000000));
        auto mag=_mm_and_si128(_mm_castps_si128(f),_mm_set1_epi32(0x7fffffff));
        auto bounds=_mm_or_si128(_mm_cmpgt_epi32(mag,_mm_set1_epi32(0x7effffff)),
                    _mm_andnot_si128(_mm_cmpeq_epi32(mag,_mm_setzero_si128()),
                                     _mm_cmpgt_epi32(_mm_set1_epi32(0x01000000),mag)));
        if((flags&31) || _mm_movemask_epi8(_mm_or_si128(tie,bounds))){
            // Reuse the exact input snapshot, even for an aliased destination.
            Vec dst{},lhs{},rhs{};
            std::memcpy(dst.v,&d,16);std::memcpy(lhs.v,&a,16);std::memcpy(rhs.v,&b,16);
            muladd<uint32_t>(o,dst,lhs,rhs,csr);
            std::memcpy(&f,dst.v,16);
            _mm_setcsr(0x1f80);
        }else{
            csr|=flags;
            if(sample)++sample->packed;
        }
        std::memcpy(regs+o.dst,&f,16);
        chain.high[o.dst]={};
        c.Rip+=o.size;
        if(sample)sample->record(o);
    }
    _mm_setcsr(saved);
    c.MxCsr=c.FltSave.MxCsr=csr;
    if(sample){sample->math+=stamp()-t;sample->compiled+=s->run;}
    return true;
}
