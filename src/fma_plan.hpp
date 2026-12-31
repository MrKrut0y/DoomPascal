#pragma once
// Immutable metadata for repeated sequences on a single read-only EXE page.
// The first instruction is validated separately by lookup(). No data operands
// are retained. The interpreter still performs every load and commit in order.
namespace cpu_lab {
struct PlanStep {
    Op op;
    unsigned first,count;
    bool memory,legacy;
};
struct Plan {
    std::atomic<uintptr_t> key{0};
    HMODULE owner{};
    unsigned size{},steps{},used{};
    unsigned char bytes[384]{};
    PlanStep step[15]{};
    GapOp gap[20]{};
};
inline Plan plans[256]{};
inline const Plan* find_plan(uintptr_t address,HMODULE owner,size_t available,Plan*& writer) noexcept {
    const auto base=bucket(address);
    for(unsigned i=0;i<4;i++){
        auto slot=plans+((base+i)&255);
        auto key=slot->key.load(std::memory_order_acquire);
        if(!key && slot->key.compare_exchange_strong(key,1,std::memory_order_acq_rel)){
            writer=slot;
            return nullptr;
        }
        if(key==1)return nullptr;
        if(key==address){
            if(slot->owner==owner && slot->steps && slot->size<=available &&
               !std::memcmp(slot->bytes,reinterpret_cast<const void*>(address),slot->size))return slot;
            return nullptr;
        }
    }
    return nullptr;
}
inline unsigned replay(CONTEXT& c,ChainState& chain,Sample* sample,const Plan& plan) noexcept {
    if(sample)++sample->plans;
    unsigned n=0;
    for(;n<plan.steps;n++){
        const auto& s=plan.step[n];
        for(unsigned j=0;j<s.count;j++)
            if(!run_gap(c,chain.high,plan.gap[s.first+j],sample?&sample->reads:nullptr))return n;
        if(!apply(c,s.op,sample,&chain))break;
        if(s.legacy)++chain.sse_links;
        if(sample && s.count){
            ++sample->gaps;
            if(s.memory)++sample->memory_gaps;
        }
    }
    return n;
}
}
