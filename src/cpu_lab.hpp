#pragma once
// DoomPascal CPU fallback. Windows x64. No changes to the executable or to CPU feature reports.
#include <windows.h>
#include "cpu_features.hpp"
#include <cstdint>
#include <cstring>
#include "vector_apply.hpp"
#include "f16c.hpp"
#include "cpu_cache.hpp"
#include "packed_fma.hpp"
#include "cpu_reads.hpp"
#include "register_gap.hpp"
#include <immintrin.h>
namespace cpu_lab {
enum Field { state, handled, unknown, bad_context, fmas, vectors, bmis, swaps, first_opcode, exceptions=first_opcode+4*3, batched, timed, ticks,
    cache_hits, lookup_ticks, operand_ticks, math_ticks, hot_samples, hot_lookup_ticks,
    peak_ticks, slow_samples, packed_samples, gap_samples, form_base, avx_grouped=form_base+240, memory_gap_samples,
    fill_base, split_hits=fill_base+8, process_id, legacy_links, plan_samples, present_gaps_50, present_gaps_100, present_gaps_250, present_gaps_500, present_gaps_1000, gap_ticks,
    extended_links, wide_chains, full_chains, block_ops, merged_reads, new_links,
    half_packs,half_expands,field_count };
static_assert(unsigned(Fill::boundary)==7 && field_count==302);
constexpr unsigned max_chain=32,max_gap=10,max_cached_gaps=48;

inline LONG64 stamp() noexcept {
    LARGE_INTEGER t{};
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}
struct Sample {
    LONG64 reads=0,math=0;
    unsigned plans=0,count=0,packed=0,gaps=0,memory_gaps=0,compiled=0,saved_reads=0,bridges=0;
    unsigned char forms[max_chain];
    void record(const Op& o) noexcept {
        // 3 operand orders, 10 opcodes, float/double, register/memory, XMM/YMM.
        unsigned id=((o.code>>4)-9)*10+(o.code&15)-6;
        if(id<30 && count<max_chain)
            forms[count++]=static_cast<unsigned char>(id*8+4*o.wide+2*o.memory+(o.width==32));
    }
};
// Only reuse the AVX state pointer during this one exception.
struct ChainState { M128A* high=nullptr; unsigned sse_links=0,extended=0; ReadWindow window{}; };
inline bool apply(CONTEXT& c, const Op& o, Sample* sample=nullptr,ChainState* chain=nullptr) noexcept {
    constexpr DWORD basic=CONTEXT_INTEGER|CONTEXT_CONTROL;
    if ((c.ContextFlags&basic)!=basic || o.kind==Kind::invalid) return false;
    if (o.kind==Kind::bmi || o.kind==Kind::movbe){
        auto before=sample && o.memory ? stamp():0;
        if(!general(c,o))return false;
        if(before)sample->reads+=stamp()-before;
        c.Rip+=o.size;
        return true;
    }
    constexpr DWORD need=CONTEXT_FLOATING_POINT|0x40;
    DWORD64 mask=XSTATE_MASK_AVX;
    auto high=chain?chain->high:nullptr;
    if(!high){
        DWORD n=0;
        if ((c.ContextFlags&need)!=need || !GetXStateFeaturesMask(&c,&mask)) return false;
        high=static_cast<M128A*>(LocateXStateFeature(&c,XSTATE_AVX,&n));
        if (!high || n<16*sizeof(M128A)) return false;
    }
    if(o.kind==Kind::ps2ph || o.kind==Kind::ph2ps)return convert_half(c,o,high,mask);
    auto read=[&](unsigned id){
        Vec value{};
        std::memcpy(value.v,c.FltSave.XmmRegisters+id,16);
        if((mask&XSTATE_MASK_AVX) && (o.kind!=Kind::fma || o.width==32))std::memcpy(value.v+16,high+id,16);
        return value;
    };
    Vec a=read(o.lhs),out=read(o.dst),b{};
    unsigned dest=o.dst;
    uint32_t csr=c.MxCsr;
    if(o.kind==Kind::gather){
        auto idx=read(o.index);
        auto base=address(c,o);
        for(unsigned i=0;i<o.width/4;i++){
            if(a.get<int32_t>(i)>=0)continue;
            auto addr=base+(uint64_t(int64_t(idx.get<int32_t>(i)))<<o.scale);
            auto before=sample?stamp():0;
            if(!readOperand(addr,out.v+i*4,4))return false;
            if(sample)sample->reads+=stamp()-before;
        }
    }else{
        if(o.memory){
            auto before=sample?stamp():0;
            const auto addr=address(c,o);
            if(chain && o.kind==Kind::fma){
                if(!chain->window.load(c,addr,b.v,o.bytes))return false;
            }else if(!readOperand(addr,b.v,o.bytes))return false;
            if(sample)sample->reads+=stamp()-before;
        }else b=read(o.rhs);
        if(o.kind==Kind::fma){
            // Preserve caller rounding mode, DAZ and FTZ. Decline unmasked FP traps.
            if((csr&0x1f80)!=0x1f80)return false;
            auto before=sample?stamp():0;
            if(o.width==16 && !o.wide && packed_add(o.code,out,a,b,csr)){
                if(sample)++sample->packed;
            }else if(o.wide)muladd<uint64_t>(o,out,a,b,csr);
            else muladd<uint32_t>(o,out,a,b,csr);
            if(sample){sample->math+=stamp()-before;sample->record(o);}
        }else if(o.map==1 && o.code==0xd7){
            uint32_t bits=0;
            for(unsigned i=0;i<32;++i)bits|=uint32_t(b.v[i]>>7)<<i;
            reg(c,o.dst)=bits;c.Rip+=o.size;
            return true;
        }else if(o.map==3 && o.code==0x39){
            dest=o.rhs;
            Vec src=out;
            out={};
            std::memcpy(out.v,src.v+(o.imm&1)*16,16);
        }else{
            if(!integer(o,a,b,out))return false;
            if(o.map==1 && o.code==0x72)dest=o.lhs;
        }
    }
    if(o.width==16)std::memset(out.v+16,0,16);
    if(!(mask&XSTATE_MASK_AVX)){
        if(!SetXStateFeaturesMask(&c,mask|XSTATE_MASK_AVX))return false;
        std::memset(high,0,16*sizeof(M128A));
    }
    if(o.kind==Kind::gather){
        std::memset(c.FltSave.XmmRegisters+o.lhs,0,16);
        std::memset(high+o.lhs,0,16);
    }
    std::memcpy(c.FltSave.XmmRegisters+dest,out.v,16);
    std::memcpy(high+dest,out.v+16,16);
    if(chain)chain->high=high;
    c.MxCsr=c.FltSave.MxCsr=csr;
    c.Rip+=o.size;
    return true;
}
inline volatile LONG64* counters=nullptr;
inline HMODULE image=nullptr;
inline PVOID registration=nullptr;
// Group only instructions needed by the current fallback. No writes to code.
inline bool may_group(const CONTEXT& c) noexcept {
    return !(c.EFlags&0x100) && !((c.ContextFlags&CONTEXT_DEBUG_REGISTERS)==CONTEXT_DEBUG_REGISTERS && (c.Dr7&255));
}
inline unsigned adjacent_integer(CONTEXT& c,size_t available,ChainState& chain,unsigned& comparisons) noexcept {
    if(!chain.high || !may_group(c))return 0;
    unsigned total=0;
    while(total<7 && available>=4){
        const auto p=reinterpret_cast<const unsigned char*>(c.Rip);
        Op next{};
        if(!decode(p,available>15?15:unsigned(available),next) || next.kind!=Kind::integer ||
           next.width!=32 || next.memory || next.map!=1 || next.wide ||
           (next.code!=0x76 && next.code!=0xeb && next.code!=0xef && next.code!=0xd7))break;
        if(!apply(c,next,nullptr,&chain))break;
        comparisons+=next.code==0x76;
        available-=next.size;
        ++total;
        if(next.code==0xd7)break;
    }
    return total;
}
inline bool batch_fma=false;
inline bool fma_prefix(const unsigned char* p) noexcept {
    return p[0]==0xc4 && (p[1]&31)==2 && (p[2]&3)==1 &&
           p[3]>=0x96 && p[3]<=0xbf && (p[3]&15)>=6;
}
}
#include "fma_plan.hpp"
namespace cpu_lab {
inline unsigned adjacent(CONTEXT& c, size_t available, Sample* sample=nullptr,
                         ChainState* chain=nullptr, bool eligible=false) noexcept {
    if(!batch_fma || !may_group(c))return 0;
    unsigned extra=0;
    const auto start=uintptr_t(c.Rip);
    Plan* writer=nullptr;
    // Cache only after a validated RX site hit. Never look beyond its page.
    if(eligible && chain && chain->high && available>=5 && available<=page_left(start) && image){
        if(auto plan=find_plan(start,image,available,writer))return replay(c,*chain,sample,*plan);
        if(writer){
            writer->size=writer->used=0;
            writer->owner=image;
            std::memcpy(writer->bytes,reinterpret_cast<const void*>(start),
                        available<sizeof(writer->bytes)?available:sizeof(writer->bytes));
        }
    }
    while(extra<max_chain-1 && available>=5){
        auto p=reinterpret_cast<const unsigned char*>(c.Rip);
        Op next{};
        unsigned skip=0,n=0;
        GapOp gap[max_gap];
        bool memory=false,legacy=false;
        // Consecutive FMAs dominate the samples. Skip gap setup on this path.
        if(fma_prefix(p)){
            if(!decode(p,available>15?15:unsigned(available),next) || next.kind!=Kind::fma)break;
        }else{
            if(!chain || !chain->high || available<8)break;
            while(n<max_gap && available-skip>=8 && decode_gap(p+skip,available-skip,gap[n])){
                skip+=gap[n++].size;
            }
            if(!n || available-skip<5 || !fma_prefix(p+skip))break;
            auto left=available-skip;
            if(!decode(p+skip,left>15?15:unsigned(left),next) || next.kind!=Kind::fma)break;
        }
        if(writer){
            unsigned len=skip+next.size;
            if(writer->size+len>sizeof(writer->bytes) || writer->used+n>max_cached_gaps ||
               std::memcmp(writer->bytes+writer->size,p,len)){
                writer->key.store(0,std::memory_order_release);
                writer=nullptr;
            }else{
                writer->step[extra]={next,writer->used,n,false,false,false};
                for(unsigned j=0;j<n;++j)writer->gap[writer->used++]=gap[j];
                writer->size+=len;
            }
        }
        bool extended=n>5;
        if(n){
            // Commit in program order. A failed load leaves RIP at the exact
            // unexecuted instruction, with prior registers already committed.
            for(unsigned i=0;i<n;++i){
                legacy|=gap[i].legacy;
                extended|=gap[i].extended;
                memory|=gap[i].operand.memory;
                if(!run_gap(c,chain->high,gap[i],sample?&sample->reads:nullptr,&chain->window)){
                    if(writer)writer->key.store(0,std::memory_order_release);
                    return extra;
                }
            }
        }
        if(!apply(c,next,sample,chain)){
            if(writer)writer->key.store(0,std::memory_order_release);
            return extra;
        }
        if(writer){
            writer->step[extra].legacy=legacy;
            writer->step[extra].extended=extended;
            writer->step[extra].memory=memory || next.memory;
        }
        if(legacy)++chain->sse_links;
        if(extended)++chain->extended;
        if(sample && skip){
            ++sample->gaps;
            if(memory || next.memory)++sample->memory_gaps;
        }
        ++extra;
        available-=skip+next.size;
    }
    if(writer){
        writer->steps=extra;
        compile_blocks(*writer);
        // Reserve an empty slot as a bypass for sites without a chain.
        writer->key.store(start,std::memory_order_release);
    }
    return extra;
}
// Only sampled exceptions enter this bounded table. The launcher replaces
// TIDs with session-local slots and never exports raw thread descriptions.
constexpr unsigned threadSlots=32,threadStride=8,threadWords=threadSlots*threadStride+1;
inline volatile LONG64* threadStats=nullptr;
inline void record_thread(const ChainState& chain,unsigned fma,LONG64 elapsed,bool slow) noexcept {
    if(!threadStats)return;
    const auto id=GetCurrentThreadId();
    for(unsigned i=0;i<threadSlots;i++){
        auto row=threadStats+threadStride*(((id>>2)+i)%threadSlots);
        auto owner=row[0];
        if(!owner)owner=InterlockedCompareExchange64(row,id,0);
        if(owner && owner!=id)continue;
        // A live TID has a single writer. Each 64-bit counter is aligned.
        ++row[1];
        row[2]+=fma;
        row[3]+=elapsed;
        if(elapsed>row[4])row[4]=elapsed;
        row[5]+=unsigned(slow);
        row[6]+=chain.window.quick;
        row[7]+=chain.window.checked;
        return;
    }
    InterlockedIncrement64(threadStats+threadWords-1);
}
inline LONG CALLBACK on_fault(EXCEPTION_POINTERS* event) noexcept {
    const auto& e=*event->ExceptionRecord;
    auto& c=*event->ContextRecord;
    if(e.ExceptionCode!=EXCEPTION_ILLEGAL_INSTRUCTION || e.ExceptionFlags!=0 ||
       c.Rip!=reinterpret_cast<uintptr_t>(e.ExceptionAddress)) return EXCEPTION_CONTINUE_SEARCH;
    auto p=reinterpret_cast<const unsigned char*>(e.ExceptionAddress);
    // Sample normal work only. Lab 4 included deliberately forced cache misses
    // in the timing sample, disproportionately inflating handler time.
    const auto ordinal=uint64_t(InterlockedIncrement64(counters+exceptions));
    const auto pick=(ordinal*0x9e3779b97f4a7c15ULL)>>53;
    const bool measure=pick<32;
    const LONG64 begin=measure?stamp():0;
    Sample details;
    auto sample=measure?&details:nullptr;
    auto cached=lookup(p,image);
    const bool hit=cached!=nullptr;
    size_t left=page_left(c.Rip);
    unsigned size=0;
    unsigned char bytes[15]{};
    Op decoded{};
    if(hit && cached->size>left){
        // lookup verified bytes in both pages. Bound subsequent operations to
        // the end of the second page, just like an ordinary same-page hit.
        left=cached->size+page_left(c.Rip+cached->size);
        InterlockedIncrement64(counters+split_hits);
    }else if(!hit){
        MEMORY_BASIC_INFORMATION region{};
        if(!VirtualQuery(p,&region,sizeof(region)) || region.AllocationBase!=image ||
           region.Type!=MEM_IMAGE || region.State!=MEM_COMMIT ||
           !(region.Protect&(PAGE_EXECUTE_READ|PAGE_EXECUTE_READWRITE|PAGE_EXECUTE_WRITECOPY)) ||
           (region.Protect&PAGE_GUARD))return EXCEPTION_CONTINUE_SEARCH;
        left=reinterpret_cast<uintptr_t>(region.BaseAddress)+region.RegionSize-c.Rip;
        size=left>15?15:unsigned(left);
        std::memcpy(bytes,p,size);
        if(decode(bytes,size,decoded)){
            auto fill=remember(p,image,region.Protect,bytes,decoded,size);
            InterlockedIncrement64(counters+fill_base+unsigned(fill));
            cached=&decoded;
        }else cached=nullptr;
    }
    if(!cached){
        InterlockedIncrement64(counters+unknown);
        LONG64 bytes[2]{};
        std::memcpy(bytes,p,size);
        for(unsigned i=first_opcode;i<exceptions;i+=3){
            auto cell=counters+i;
            auto was=InterlockedCompareExchange64(cell,-1,0);
            if(!was){
                cell[1]=bytes[0];cell[2]=bytes[1];
                InterlockedExchange64(cell,LONG64(size));break;
            }
            if(was==size && cell[1]==bytes[0] && cell[2]==bytes[1])break;
        }
        return EXCEPTION_CONTINUE_SEARCH;
    }
    const auto& op=*cached;
    const LONG64 after_lookup=measure?stamp():0;
    ChainState chain;
    if(!apply(c,op,sample,&chain)){
        InterlockedIncrement64(counters+bad_context);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    const auto category=op.kind==Kind::ps2ph?half_packs:op.kind==Kind::ph2ps?half_expands:
        op.kind==Kind::bmi?bmis:op.kind==Kind::movbe?swaps:
        op.kind==Kind::fma?fmas:(op.map==1 && op.code==0x76)?handled:vectors;
    const auto extra=op.kind==Kind::fma ? adjacent(c,left-op.size,sample,&chain,hit && op.size<page_left(uintptr_t(p))) : 0;
    if(op.kind==Kind::integer && op.width==32 && op.map==1){
        unsigned comparisons=0;
        auto more=adjacent_integer(c,left-op.size,chain,comparisons);
        if(more){
            if(comparisons)InterlockedExchangeAdd64(counters+handled,comparisons);
            if(more>comparisons)InterlockedExchangeAdd64(counters+vectors,more-comparisons);
            InterlockedExchangeAdd64(counters+avx_grouped,more);
        }
    }
    if(extra)InterlockedExchangeAdd64(counters+batched,extra);
    if(chain.extended)InterlockedExchangeAdd64(counters+extended_links,chain.extended);
    if(extra>=16)InterlockedIncrement64(counters+wide_chains);
    if(extra==max_chain-1)InterlockedIncrement64(counters+full_chains);
    if(chain.sse_links)InterlockedExchangeAdd64(counters+legacy_links,chain.sse_links);
    InterlockedExchangeAdd64(counters+category,1+extra);
    if(hit)InterlockedIncrement64(counters+cache_hits);
    if(measure){
        const auto elapsed=stamp()-begin;
        const auto find_time=after_lookup-begin;
        if(elapsed>=0 && find_time>=0){
            InterlockedExchangeAdd64(counters+ticks,elapsed);
            InterlockedExchangeAdd64(counters+lookup_ticks,find_time);
            InterlockedExchangeAdd64(counters+operand_ticks,details.reads);
            InterlockedExchangeAdd64(counters+math_ticks,details.math);
            if(hit){
                InterlockedIncrement64(counters+hot_samples);
                InterlockedExchangeAdd64(counters+hot_lookup_ticks,find_time);
            }
            if(details.plans)InterlockedIncrement64(counters+plan_samples);
            if(details.packed)InterlockedExchangeAdd64(counters+packed_samples,details.packed);
            if(details.compiled)InterlockedExchangeAdd64(counters+block_ops,details.compiled);
            if(details.saved_reads)InterlockedExchangeAdd64(counters+merged_reads,details.saved_reads);
            if(details.bridges)InterlockedExchangeAdd64(counters+new_links,details.bridges);
            if(details.gaps)InterlockedExchangeAdd64(counters+gap_samples,details.gaps);
            if(details.memory_gaps)InterlockedExchangeAdd64(counters+memory_gap_samples,details.memory_gaps);
            auto maximum=InterlockedCompareExchange64(counters+peak_ticks,0,0);
            while(maximum<elapsed){
                auto prior=InterlockedCompareExchange64(counters+peak_ticks,elapsed,maximum);
                if(prior==maximum)break;
                maximum=prior;
            }
            LARGE_INTEGER frequency{};
            const bool slow=QueryPerformanceFrequency(&frequency) && elapsed>=frequency.QuadPart/10000;
            if(slow)InterlockedIncrement64(counters+slow_samples);
            record_thread(chain,details.count,elapsed,slow);
            for(unsigned i=0;i<details.count;++i)
                InterlockedIncrement64(counters+form_base+details.forms[i]);
            InterlockedIncrement64(counters+timed);
        }
    }
    return EXCEPTION_CONTINUE_EXECUTION;
}
inline void start(volatile LONG64* report,volatile LONG64* threads=nullptr) noexcept {
    threadStats=threads;
    InterlockedExchange64(report+process_id,GetCurrentProcessId());
    State mode=detect();
    if(mode==enabled){
        unsigned a,b,c,d;
        batch_fma=__get_cpuid(1,&a,&b,&c,&d) && !(c&bit_FMA);
        image=GetModuleHandleW(nullptr);
        counters=report;
        if(!image || !(registration=AddVectoredExceptionHandler(1,on_fault))) mode=unavailable;
    }
    InterlockedExchange64(report+state,mode);
}
inline void stop() noexcept {
    if(registration) RemoveVectoredExceptionHandler(registration);
    registration=nullptr;
}
}
