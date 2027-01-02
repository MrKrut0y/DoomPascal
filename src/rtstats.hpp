#pragma once
#include <string>
// Match tools/rtstats.py. The RT experiment is opt-in and separate from profiling.
namespace rtstats {
enum Counter { attached, present, errors, trace, points, indirect, blas, blasUpdate,
               tlas, tlasUpdate, asIndirect, other, fifoActive, fifoSkipped, pacedWaits, waitUs, rayModules, raySites, rayFallback,
               blasPrimitives, blasUpdatePrimitives, tlasInstances, tlasUpdateInstances,
               preferredFastBuild, preferredFastTrace, acquireCalls, acquireWaits,
               widened, submits, submits2, fenceDone, fenceUs, fenceTimeouts, syncSkipped, atSubmit, atImage, lateWait,
               tlasSizes, sizeChanges, intervals, over16, over20, over33,
               gpuSamples, gpuSkipped, gpuGraphicsNs, gpuComputeNs, gpuTraceNs, gpuTlasNs, gpuBlasNs, gpuMixedNs,
               gpuGraphicsCalls, gpuComputeCalls, gpuTraceCalls, gpuTlasCalls, gpuBlasCalls, gpuMixedCalls, gpuComputeEligible, count };
constexpr unsigned shaderRows=1024,shaderWords=4;
// Append PID and log creation tick after the existing profiling region.
constexpr unsigned logWords=2;
constexpr unsigned labOffset=count+4+shaderRows*shaderWords+logWords;
enum LabWord { mode, launcherSeen, gameSeen, flagsSeen, selectedPCI, serialActive, halfModules, pairSeen, eligible, applied, failedTemp, entered, returned, failedPipeline, formatBefore, formatAfter, formatSeen, watchEnabled, watchFreq, watchStart, watchEnd, watchBusy, avCount, avFirst, avLast, avThread, avKind,
    avTarget, syncEnabled, syncAdded, missingMask, bridgedMask, calledMask,
    fixedCalls, nonDefaultCalls, syncCalls, vendorReads, hiddenAmd, requestedAmd,
    avAt, avModule, avOffset, gameFormatBefore, gameFormatAfter, gameFormatSeen,
    memoryFlags, allocCalls, oomCalls, firstOomBytes, firstOomType, largestOomBytes,
    cacheReadBytes, cacheWriteBytes, labWords };
// Flight recorder follows the original Lab 5 words (see tools/lab6.py).
constexpr unsigned flightHeader=8,flightCounts=256,flightThreads=128,flightDepth=64,
    flightEvent=6,idleDepth=32,idleCount=8,idleWords=6+idleDepth*flightEvent,
    flightLane=3+flightEvent*flightDepth+idleWords*idleCount,flightQueries=8192,flightQuery=20;
constexpr unsigned flightWords=flightHeader+flightCounts+flightThreads*flightLane+flightQueries*flightQuery;
enum Mode : LONG64 { fifo=1, paced=2, acquire=3, fence=4, previous=5, onSubmit=6, onImage=7 };
struct View {
    volatile LONG64* data=nullptr;
    explicit View(bool observe=false){
        if(!observe && !capture())return;
        wchar_t root[MAX_PATH]{};
        auto n=GetEnvironmentVariableW(L"LOCALAPPDATA",root,MAX_PATH);
        if(!n || n>=MAX_PATH-64)return;
        wcscat(root,L"\\DoomPascalAlpha1\\build\\channel-v3\\profile-polaris3");
        HANDLE h=CreateFileW(root,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
        if(h==INVALID_HANDLE_VALUE)return;
        char token[32];DWORD got=0;
        BOOL ok=ReadFile(h,token,32,&got,nullptr);
        CloseHandle(h);
        if(!ok || got!=32)return;
        wchar_t tag[64]=L"Local\\DoomPascalRT-";
        size_t i=wcslen(tag);
        for(char c:token){
            if(!(('0'<=c && c<='9') || ('a'<=c && c<='f')))return;
            tag[i++]=wchar_t(c);
        }
        HANDLE m=OpenFileMappingW(FILE_MAP_WRITE,FALSE,tag);
        if(!m)return;
        data=static_cast<LONG64*>(MapViewOfFile(m,FILE_MAP_WRITE,0,0,(labOffset+labWords+flightWords)*sizeof(LONG64)));
        CloseHandle(m);
        if(data && !observe)InterlockedIncrement64(data+attached);
    }
    ~View(){if(data)UnmapViewOfFile(const_cast<LONG64*>(data));}
};
inline volatile LONG64* counters(){static View map;return map.data;}
// No command line, paths or account names are copied to the launcher.
inline void observeProxy(){
    static const bool once=[]{
        if(!launcher() && !processIs(L"DOOMTheDarkAges.exe"))return false;
        View marker(true);
        if(!marker.data)return false;
        auto p=marker.data+labOffset;
        if(launcher())InterlockedExchange64(p+launcherSeen,1);
        else {
            const auto cmd=GetCommandLineW();
            LONG64 flags=0;
            unsigned bit=0;
            for(auto f:{L"+r_allowRayTracingOnOlderGPUs 1",L"+r_rayTraceOpaqueUseRayQueries 0",
                       L"+r_irradianceVolume 0",L"+r_raytracedReflections 0",L"+r_skipImageDiscards 1",L"+com_skipIntroVideo 1"}){
                if(wcsstr(cmd,f))flags|=1LL<<bit;
                ++bit;
            }
            InterlockedExchange64(p+flagsSeen,flags);
            InterlockedExchange64(p+gameSeen,1);
        }
        return true;
    }();
    (void)once;
}
inline unsigned labMode(){
    auto p=counters();
    const auto n=p?p[labOffset+mode]:0;
    return (n>=1 && n<=4)?unsigned(n):4u;
}
inline bool widenHalf(){return true;}
inline bool experiment(){
    auto ptr=counters();
    return ptr && (ptr[count+3]&1)!=0;
}
inline bool detailed(){
    auto ptr=counters();
    return ptr && ptr[count+1]==1;
}
inline void add(Counter index,LONG64 value=1){
    if(auto ptr=counters())InterlockedExchangeAdd64(ptr+index,value);
}
inline bool preferBuild(){
    auto ptr=counters();
    return ptr && (ptr[count+3]&2)!=0 && ptr[count+1]==1;
}
inline void presentInterval(){
    if(!detailed())return;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    static const auto hz=[](){LARGE_INTEGER f;QueryPerformanceFrequency(&f);return f.QuadPart;}();
    static std::atomic<LONGLONG> last{};
    auto then=last.exchange(now.QuadPart);
    if(!then || now.QuadPart<=then)return;
    auto dt=now.QuadPart-then;
    add(intervals);
    if(dt*60>hz)add(over16);
    if(dt*50>hz)add(over20);
    if(dt*30>hz)add(over33);
}
#ifndef DOOM_COUNTERS_ONLY
using Geometry=VkAccelerationStructureBuildGeometryInfoKHR;
inline bool target(const Geometry& b){
    return b.type==VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR &&
           (b.flags&VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR);
}
inline void tune(Geometry& b){
    if(target(b))b.flags=(b.flags&~VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR)
                          | VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_BUILD_BIT_KHR;
}
// Use the same flag substitution for allocation, initial construction and
// updates. Never modify game-owned structs, geometry pointers or build ranges.
// Latch the decision on the first targeted command. If a size query
// was never seen, keep the original hint for this process.
inline bool useTunedBatches(){
    static const bool active=preferBuild() && counters()[tlasSizes]>0;
    return active;
}
struct Batch {
    Geometry single{};
    std::vector<Geometry> storage;
    const Geometry* select(uint32_t n,const Geometry* in){
        if(!preferBuild() || !n || std::none_of(in,in+n,target) || !useTunedBatches())return in;
        if(n==1){single=*in;tune(single);return &single;}
        storage.assign(in,in+n);
        for(auto& b:storage)tune(b);
        return storage.data();
    }
};
// Keep separate original entry points for instance and device lookups.
// If another lookup needs a different target, preserve its original dispatch.
namespace gpu {
enum Kind { graphics,compute,ray,top,bottom,mixed,kindCount };
inline bool start(VkCommandBuffer,Kind);
inline void finish(VkCommandBuffer,Kind);
}
template<bool Device> struct Dispatch {
    inline static std::atomic<PFN_vkCmdTraceRaysKHR> rays{};
    inline static std::atomic<PFN_vkCmdTraceRaysIndirectKHR> raysIndirect{};
    inline static std::atomic<PFN_vkCmdBuildAccelerationStructuresKHR> build{};
    inline static std::atomic<PFN_vkCmdBuildAccelerationStructuresIndirectKHR> buildIndirect{};
    inline static std::atomic<PFN_vkGetAccelerationStructureBuildSizesKHR> sizes{};
    using Sizes=VkAccelerationStructureBuildSizesInfoKHR;
    static void VKAPI_CALL measure(VkDevice d,VkAccelerationStructureBuildTypeKHR type,
                                     const Geometry* src,const uint32_t* counts,Sizes* out){
        auto fn=sizes.load();
        if(!target(*src)){fn(d,type,src,counts,out);return;}
        add(tlasSizes);
        if(!preferBuild()){fn(d,type,src,counts,out);return;}
        auto candidate=*src;
        tune(candidate);
        Sizes original{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
        fn(d,type,src,counts,&original);
        fn(d,type,&candidate,counts,out);
        if(original.accelerationStructureSize!=out->accelerationStructureSize ||
           original.buildScratchSize!=out->buildScratchSize ||
           original.updateScratchSize!=out->updateScratchSize)add(sizeChanges);
        // Keep at least the storage that either driver query requested.
        out->accelerationStructureSize=std::max(out->accelerationStructureSize,original.accelerationStructureSize);
        out->buildScratchSize=std::max(out->buildScratchSize,original.buildScratchSize);
        out->updateScratchSize=std::max(out->updateScratchSize,original.updateScratchSize);
    }
    using Region=const VkStridedDeviceAddressRegionKHR*;
    using Info=const VkAccelerationStructureBuildGeometryInfoKHR*;
    static void VKAPI_CALL run(VkCommandBuffer cb,Region a,Region b,Region c,Region d,uint32_t x,uint32_t y,uint32_t z){
        add(trace);add(points,LONG64(x)*y*z);
        bool timed=gpu::start(cb,gpu::ray);
        rays.load()(cb,a,b,c,d,x,y,z);
        if(timed)gpu::finish(cb,gpu::ray);
    }
    static void VKAPI_CALL runIndirect(VkCommandBuffer cb,Region a,Region b,Region c,Region d,VkDeviceAddress p){
        bool timed=gpu::start(cb,gpu::ray);
        add(indirect);raysIndirect.load()(cb,a,b,c,d,p);
        if(timed)gpu::finish(cb,gpu::ray);
    }
    static void VKAPI_CALL make(VkCommandBuffer cb,uint32_t n,Info info,const VkAccelerationStructureBuildRangeInfoKHR*const* ranges){
        Batch batch;
        info=batch.select(n,info);
        // Only direct builds expose host-side ranges. Counts include inactive instances.
        LONG64 totals[4]{}, primitives[4]{}, fastBuild=0, fastTrace=0;
        for(uint32_t i=0;i<n;++i){
            bool top=info[i].type==VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR;
            bool update=info[i].mode==VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR;
            const auto bucket=2*int(top)+int(update);
            ++totals[bucket];
            for(uint32_t j=0;j<info[i].geometryCount;++j)
                primitives[bucket]+=ranges[i][j].primitiveCount;
            if(top){
                fastBuild+=!!(info[i].flags & VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_BUILD_BIT_KHR);
                fastTrace+=!!(info[i].flags & VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR);
            }
        }
        for(int i=0;i<4;++i){
            if(totals[i])add(Counter(blas+i),totals[i]);
            if(primitives[i])add(Counter(blasPrimitives+i),primitives[i]);
        }
        if(fastBuild)add(preferredFastBuild,fastBuild);
        if(fastTrace)add(preferredFastTrace,fastTrace);
        bool t=totals[2] || totals[3],b=totals[0] || totals[1];
        auto kind=t && b?gpu::mixed:t?gpu::top:gpu::bottom;
        bool timed=gpu::start(cb,kind);
        build.load()(cb,n,info,ranges);
        if(timed)gpu::finish(cb,kind);
    }
    static void VKAPI_CALL makeIndirect(VkCommandBuffer cb,uint32_t n,Info info,const VkDeviceAddress* addr,
                                       const uint32_t* strides,const uint32_t*const* counts){
        Batch batch; info=batch.select(n,info);
        add(asIndirect,n);buildIndirect.load()(cb,n,info,addr,strides,counts);
    }
    template<class Fn>static PFN_vkVoidFunction save(std::atomic<Fn>& slot,Fn hook,PFN_vkVoidFunction real){
        auto next=reinterpret_cast<Fn>(real);
        Fn expected=nullptr;
        if(slot.compare_exchange_strong(expected,next) || expected==next)
            return reinterpret_cast<PFN_vkVoidFunction>(hook);
        add(other);return real;
    }
    static PFN_vkVoidFunction route(const char* name,PFN_vkVoidFunction real){
        if(!real || !detailed())return real;
        if(!strcmp(name,"vkGetAccelerationStructureBuildSizesKHR"))return save(sizes,measure,real);
        if(!strcmp(name,"vkCmdTraceRaysKHR"))return save(rays,run,real);
        if(!strcmp(name,"vkCmdTraceRaysIndirectKHR"))return save(raysIndirect,runIndirect,real);
        if(!strcmp(name,"vkCmdBuildAccelerationStructuresKHR"))return save(build,make,real);
        if(!strcmp(name,"vkCmdBuildAccelerationStructuresIndirectKHR"))return save(buildIndirect,makeIndirect,real);
        return real;
    }
};
#endif
}
