#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <cstdarg>
#include <vector>
#include "compat.hpp"
#include <atomic>
#ifndef COLLECT
#define COLLECT 0
#endif
#ifdef REPLAY
#include "../build/cache.hpp"
#endif
#ifdef LIVE
#include "channel.hpp"
#endif

// Core functions imported from the verified sibling loader. No loader calls from DllMain.
static bool processIs(const wchar_t *name) {
    wchar_t path[MAX_PATH]{};
    DWORD n=GetModuleFileNameW(nullptr,path,MAX_PATH);
    if(!n || n>=MAX_PATH) return false;
    auto base=wcsrchr(path,L'\\');
    return base && !_wcsicmp(base+1,name);
}
static bool launcher(){return processIs(L"idTechLauncher.exe");}
#if defined(PORTABLE) && COLLECT
// Gaming Services can consume activation arguments. Only the installed DOOM
// package may use the argument-free path during an active Xbox session.
static bool xboxSession(){
    using Family=LONG(WINAPI*)(UINT32*,PWSTR);
    auto family=reinterpret_cast<Family>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"GetCurrentPackageFamilyName"));
    wchar_t name[128]{};
    UINT32 size=128;
    if(!family || family(&size,name)!=ERROR_SUCCESS ||
       _wcsicmp(name,L"BethesdaSoftworks.ProjectTitan_3275kfvn8vcwc"))return false;
    HANDLE session=OpenEventW(SYNCHRONIZE,FALSE,L"Local\\DoomPascal-Xbox-ProjectTitan");
    if(!session)return false;
    bool active=WaitForSingleObject(session,0)==WAIT_OBJECT_0;
    CloseHandle(session);
    return active;
}
#endif
static bool capture(){
#ifdef AMD_LAB_FIXTURE
    return processIs(L"AMD-Lab-Check.exe");
#endif
    static const bool active=CAPTURE && processIs(L"DOOMTheDarkAges.exe") &&
        (!COLLECT || wcsstr(GetCommandLineW(),L"+r_allowRayTracingOnOlderGPUs 1")
#if defined(PORTABLE) && COLLECT
         || xboxSession()
#endif
        );
    return active;
}
static ULONGLONG logTick=0;
static void record(const char *fmt,...) {
    static SRWLOCK lock=SRWLOCK_INIT;
    AcquireSRWLockExclusive(&lock);
    static HANDLE file=[]{
        wchar_t path[MAX_PATH]{};
        DWORD n=GetTempPathW(MAX_PATH,path);
        if(!n || n>MAX_PATH-60) return INVALID_HANDLE_VALUE;
        auto tick=GetTickCount64();
        swprintf(path+n,60,L"doom-vk-%lu-%llu.log",GetCurrentProcessId(),tick);
        auto handle=CreateFileW(path,GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(handle!=INVALID_HANDLE_VALUE)logTick=tick;
        return handle;
    }();
    if(file!=INVALID_HANDLE_VALUE){
        char buf[1024]; va_list a; va_start(a,fmt);
        vsnprintf(buf,sizeof(buf)-2,fmt,a); va_end(a);
        size_t n=strlen(buf); buf[n++]='\n'; DWORD wrote;
        WriteFile(file,buf,(DWORD)n,&wrote,nullptr);
    }
    ReleaseSRWLockExclusive(&lock);
}
#ifdef AMD_RASTER
#include "rtstats.hpp"
#include "amd.hpp"
#include "lab6.hpp"
#include "startup_watch.hpp"
#include "graphics_trace.hpp"
#include "pipecache.hpp"
#include "rx_target.hpp"
#endif
static void chain(const void *ptr) {
    auto n=(const VkBaseInStructure*)ptr;
    for(unsigned i=0;n && i<128;++i,n=n->pNext){
        switch(n->sType){
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES: {
            auto &x=*(const VkPhysicalDeviceVulkan12Features*)n;
            record("v12 shaderFloat16=%u int8=%u runtime=%u UBOupdate=%u BDA=%u",x.shaderFloat16,x.shaderInt8,x.runtimeDescriptorArray,x.descriptorBindingUniformBufferUpdateAfterBind,x.bufferDeviceAddress);break;}
#define VALUE(tag,T,key) case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_##tag: record(#key "=%u",((const VkPhysicalDevice##T*)n)->key);break
        VALUE(RAY_QUERY_FEATURES_KHR,RayQueryFeaturesKHR,rayQuery);
        VALUE(ACCELERATION_STRUCTURE_FEATURES_KHR,AccelerationStructureFeaturesKHR,accelerationStructure);
        VALUE(RAY_TRACING_PIPELINE_FEATURES_KHR,RayTracingPipelineFeaturesKHR,rayTracingPipeline);
        VALUE(SHADER_FLOAT16_INT8_FEATURES,ShaderFloat16Int8Features,shaderFloat16);
        VALUE(MESH_SHADER_FEATURES_NV,MeshShaderFeaturesNV,meshShader);
        VALUE(MESH_SHADER_FEATURES_EXT,MeshShaderFeaturesEXT,meshShader);
        VALUE(DESCRIPTOR_INDEXING_FEATURES,DescriptorIndexingFeatures,descriptorBindingUniformBufferUpdateAfterBind);
        VALUE(16BIT_STORAGE_FEATURES,16BitStorageFeatures,storageBuffer16BitAccess);
#undef VALUE
        default:record("pNext sType=%d",int(n->sType));
        }
    }
}
static void props(const VkPhysicalDeviceProperties &p) {
    record("GPU %s vendor=%04x device=%04x driver=%u api=%u",p.deviceName,p.vendorID,p.deviceID,p.driverVersion,p.apiVersion);
}
static bool testGPU(VkPhysicalDevice gpu){
    if(!LAUNCHER_TEST || !(launcher() || (PIPELINE_TEST && capture()))) return false;
    const auto info=compat::inspect(gpu,vkGetPhysicalDeviceProperties,
                                    vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2);
    record("GPU eligibility %04x:%04x %s",info.props.vendorID,info.props.deviceID,info.status());
#ifdef AMD_RASTER
#ifdef AMD_LAB_FIXTURE
    if(capture())return info.queried && info.props.vendorID==0x1002 && !info.pipeline && !info.accel && info.address;
#endif
#ifdef RX_LAB_LOCAL_PROBE
    // Only for the synthetic Vulkan application built in the private test directory.
    if(info.props.vendorID==0x1002 && info.props.deviceID==0x15e7 &&
       info.props.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU && info.raster() && info.fp16)return true;
#endif
    return info.polarisOff();
#else
    return info.eligible();
#endif
}
#ifdef AMD_RASTER
// Polaris Lab 3 only changes the game's view of the selected adapter. Eligibility,
// the launcher and creation of the real device always use the original values.
namespace rx_vendor {
inline bool neutral(){auto m=rtstats::labMode();return m==1 || m==2;}
inline bool filter(){auto m=rtstats::labMode();return m==1 || m==2 || m==3;}
inline LONG64 bit(const char* ext){
    static constexpr const char* names[]={"VK_AMD_gcn_shader","VK_AMD_shader_explicit_vertex_parameter",
        "VK_AMD_shader_trinary_minmax","VK_AMD_memory_overallocation_behavior"};
    for(unsigned j=0;j<4;++j)if(!strcmp(ext,names[j]))return 1LL<<j;
    return 0;
}
inline void observe(rtstats::LabWord word,LONG64 mask){
    if(mask)if(auto p=rtstats::counters())InterlockedOr64(p+rtstats::labOffset+word,mask);
}
inline void properties(VkPhysicalDevice g,VkPhysicalDeviceProperties& p){
    if(!capture() || !neutral() || p.vendorID!=0x1002 || !testGPU(g))return;
    p.vendorID=0; // Unknown vendor, never another manufacturer's ID.
    if(auto data=rtstats::counters())InterlockedIncrement64(data+rtstats::labOffset+rtstats::vendorReads);
}
}
#endif
static bool has(const VkExtensionProperties *items,uint32_t n,const char *name){
    for(uint32_t i=0;i<n;i++) if(!strcmp(items[i].extensionName,name)) return true;
    return false;
}
static VkResult enumerate(VkPhysicalDevice gpu,const char *layer,uint32_t *count,VkExtensionProperties *dst){
    if(layer || !testGPU(gpu)) return vkEnumerateDeviceExtensionProperties(gpu,layer,count,dst);
    // Enumerate into our own buffer so partial requests are deterministic, including zero capacity.
    for(int attempt=0;attempt<4;attempt++){
        uint32_t n=0;
        auto r=vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,nullptr);
        if(r!=VK_SUCCESS) return r;
#ifdef AMD_RASTER
        std::vector<VkExtensionProperties> list(size_t(n)+8);
#else
        std::vector<VkExtensionProperties> list(size_t(n)+2);
#endif
        r=vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,list.data());
        if(r==VK_INCOMPLETE) continue;
        if(r!=VK_SUCCESS) return r;
#ifdef AMD_RASTER
        // Only filter optional extensions while enumerating, never strip
        // explicit device requests or modify application-owned pNext nodes.
        if(capture()){
            // Track all four names for diagnostics. Never hide memory overallocation.
            const bool filter=rx_vendor::filter();
            LONG64 hidden=0;
            auto stop=std::remove_if(list.begin(),list.begin()+n,[&](const VkExtensionProperties& e){
                auto bit=rx_vendor::bit(e.extensionName);
                if(bit==8)rx_vendor::observe(rtstats::memoryFlags,1);
                if(!filter || bit==8)return false;
                hidden|=bit;
                return bit!=0;
            });
            n=uint32_t(stop-list.begin());
            rx_vendor::observe(rtstats::hiddenAmd,hidden);
        }
        // The RT Off device never enables micromaps. If the game sees the
        // extension it requires vkGetMicromapBuildSizesEXT at startup (#3).
        auto first=list.begin(),last=first+n;
        auto end=std::remove_if(first,last,[](const VkExtensionProperties& e){
            return lab::micromapExtension(e.extensionName);
        });
        if(end!=last)record("RT Off: hid %u micromap extensions",unsigned(last-end));
        n=uint32_t(end-first);
#endif
#ifdef AMD_RASTER
        for(auto name:{"VK_KHR_ray_query","VK_KHR_ray_tracing_pipeline","VK_KHR_acceleration_structure","VK_KHR_deferred_host_operations","VK_KHR_pipeline_library","VK_NV_mesh_shader"}){
#else
        for(auto name:{"VK_KHR_ray_query","VK_NV_mesh_shader"}){
#endif
            if(has(list.data(),n,name)) continue;
#ifdef AMD_RASTER
            // Do not advertise NV mesh shaders on Polaris.
            if(!strcmp(name,"VK_NV_mesh_shader"))continue;
#else
            if(capture() && !MESH_CHECK && !strcmp(name,"VK_NV_mesh_shader")) continue;
#endif
            record("%s +%s",launcher()?"launcher":"engine",name);
            strcpy(list[n].extensionName,name);
#ifdef AMD_RASTER
            list[n++].specVersion=!strcmp(name,"VK_KHR_acceleration_structure")?13:1;
#else
            list[n++].specVersion=1;
#endif
        }
        if(!dst){*count=n;return VK_SUCCESS;}
        *count=std::min(*count,n);
        std::copy_n(list.begin(),*count,dst);
        return *count<n?VK_INCOMPLETE:VK_SUCCESS;
    }
    return VK_ERROR_INITIALIZATION_FAILED;
}
static std::atomic<bool> rejectedModule{false};
static bool shader(const uint32_t *words,size_t bytes,uint32_t *code=nullptr){
    if(bytes<20 || bytes%4 || words[0]!=0x07230203) {record("non-SPIRV bytes=%zu",bytes);return false;}
    uint32_t rq=0,rt=0,fp=0,mesh=0,stage=~0u,hash=2166136261u;
    for(size_t i=5;i<bytes/4;){
        unsigned k=words[i]>>16,op=words[i]&65535;
        if(!k||k>bytes/4-i){ record("malformed SPIR-V framing");return false; }
        if(op==17 && k==2) {
            auto cap=words[i+1];rq+=cap==4472;rt+=cap==4479;fp+=cap==9;mesh+=cap==5266||cap==5283;
        }
        if(op==15 && k>=4) stage=words[i+1];
        for(unsigned j=0;j<k;j++) hash=(hash^words[i+j])*16777619u;
        i+=k;
    }
    if(code)*code=hash;
    record("SPV hash=%08x bytes=%zu stage=%u RayQuery=%u RT=%u Float16=%u Mesh=%u",hash,bytes,stage,rq,rt,fp,mesh);
#ifdef AMD_RASTER
    // Never submit unconverted FP16 or unsupported mesh stages on Polaris.
    if(fp && capture())if(auto p=rtstats::counters())
        InterlockedIncrement64(p+rtstats::labOffset+rtstats::halfModules);
    if(capture() && (fp || rq || mesh || rt)){
#else
    if(capture() && (fp || rq || mesh)){
#endif
#ifdef LIVE
        return false;
#endif
        static std::atomic<unsigned> counts[8]{};
        unsigned bucket=rq ? (stage==0?1:stage==4?2:stage==5316?3:4) : (stage==0?5:stage==4?6:stage==5315?7:0);
        if(bytes<=4194304 && counts[COLLECT?bucket:unsigned(rq!=0)].fetch_add(1)<(COLLECT?24u:4u)){
            wchar_t path[MAX_PATH]{};
            auto n=GetTempPathW(MAX_PATH,path);
            if(n && n<MAX_PATH-64){
                swprintf(path+n,64,L"doom-vk-%lu-%08x.spv",GetCurrentProcessId(),hash);
                HANDLE h=CreateFileW(path,GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
                if(h!=INVALID_HANDLE_VALUE){DWORD written=0;WriteFile(h,words,(DWORD)bytes,&written,nullptr);CloseHandle(h);record("offline sample bytes=%lu",written);}
            }
        }
    }
#ifdef AMD_RASTER
    return !(fp || rq || mesh || rt);
#else
    return !(fp || rq || mesh);
#endif
}
static bool stageInfo(const VkPipelineShaderStageCreateInfo &s,uint32_t *code=nullptr) {
    record("stage=%x entry=%.120s module=%p",unsigned(s.stage),s.pName?s.pName:"?",(void*)s.module);
    for(auto n=(const VkBaseInStructure*)s.pNext;n;n=n->pNext){
        if(n->sType==VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO){
            auto x=(const VkShaderModuleCreateInfo*)n;
            return shader(x->pCode,x->codeSize,code);
        }
    }
    if(capture() && !s.module){
        record("STOP null module without inline SPIR-V");
        return false;
    }
    return true;
}
static bool stopPipelines(uint32_t n,VkPipeline *out){
    if(!capture() || !rejectedModule.load())return false;
    record("STOP pipeline after rejected shader");
    // The dedicated data collector is a finite test. Do not return fabricated
    // handles or let the test submit work referencing failed modules.
    if(COLLECT){
        record("COLLECT end before pipeline submission, expected test exit 73");
        ExitProcess(73);
    }
    std::fill_n(out,n,VK_NULL_HANDLE);
    return true;
}
#include "rtstats.hpp"
#include "display.hpp"
#ifdef AMD_RASTER
#include "rx_dispatch.hpp"
#endif
#include "pacing.hpp"
#include "rtprobe.hpp"
#include "queues.hpp"
#include "gpu.hpp"
// This game also imports core commands directly from the DLL.
using DirectQueues=queues::Hooks<2>;
extern "C" {
VkResult trace_vkCreateCommandPool(VkDevice d,const VkCommandPoolCreateInfo* ci,const VkAllocationCallbacks* a,VkCommandPool* out){
    auto r=vkCreateCommandPool(d,ci,a,out);
    if(r==VK_SUCCESS)gpustats::created(d,ci,*out);
    return r;
}
void trace_vkDestroyCommandPool(VkDevice d,VkCommandPool p,const VkAllocationCallbacks* a){
    if(p)gpustats::release(d,p);
    vkDestroyCommandPool(d,p,a);
}
VkResult trace_vkAllocateCommandBuffers(VkDevice d,const VkCommandBufferAllocateInfo* ci,VkCommandBuffer* out){
    auto r=vkAllocateCommandBuffers(d,ci,out);
    if(r==VK_SUCCESS)gpustats::allocated(d,ci,out);
    return r;
}
void trace_vkFreeCommandBuffers(VkDevice d,VkCommandPool pool,uint32_t n,const VkCommandBuffer* list){
    gpustats::freeing(d,n,list);
    vkFreeCommandBuffers(d,pool,n,list);
}
VkResult trace_vkBeginCommandBuffer(VkCommandBuffer cb,const VkCommandBufferBeginInfo* ci){
    auto r=vkBeginCommandBuffer(cb,ci);
    if(r==VK_SUCCESS)gpustats::begin(cb,ci);
    return r;
}
void trace_vkCmdBindPipeline(VkCommandBuffer cb,VkPipelineBindPoint point,VkPipeline pipeline){
#ifdef AMD_RASTER
    if(point==lab::rt)return;
#endif
    if(point==VK_PIPELINE_BIND_POINT_COMPUTE)gpustats::bind(cb,pipeline);
    vkCmdBindPipeline(cb,point,pipeline);
}
void trace_vkCmdDispatch(VkCommandBuffer cb,uint32_t x,uint32_t y,uint32_t z){
    bool timed=gpustats::start(cb,gpustats::compute);
    vkCmdDispatch(cb,x,y,z);
    if(timed)gpustats::finish(cb,gpustats::compute);
}
void trace_vkCmdDispatchBase(VkCommandBuffer cb,uint32_t a,uint32_t b,uint32_t c,uint32_t x,uint32_t y,uint32_t z){
    bool timed=gpustats::start(cb,gpustats::compute);
    vkCmdDispatchBase(cb,a,b,c,x,y,z);
    if(timed)gpustats::finish(cb,gpustats::compute);
}
void trace_vkCmdDispatchIndirect(VkCommandBuffer cb,VkBuffer buffer,VkDeviceSize offset){
    bool timed=gpustats::start(cb,gpustats::compute);
    vkCmdDispatchIndirect(cb,buffer,offset);
    if(timed)gpustats::finish(cb,gpustats::compute);
}
void trace_vkCmdBeginRenderPass(VkCommandBuffer cb,const VkRenderPassBeginInfo* info,VkSubpassContents c){
    gpustats::start(cb,gpustats::graphics);
    vkCmdBeginRenderPass(cb,info,c);
}
void trace_vkCmdEndRenderPass(VkCommandBuffer cb){
    vkCmdEndRenderPass(cb);
    gpustats::finish(cb,gpustats::graphics);
}
void trace_vkCmdBeginRenderPass2(VkCommandBuffer cb,const VkRenderPassBeginInfo* info,const VkSubpassBeginInfo* b){
    gpustats::start(cb,gpustats::graphics);
    vkCmdBeginRenderPass2(cb,info,b);
}
void trace_vkCmdEndRenderPass2(VkCommandBuffer cb,const VkSubpassEndInfo* b){
    vkCmdEndRenderPass2(cb,b);
    gpustats::finish(cb,gpustats::graphics);
}
void trace_vkCmdBeginRendering(VkCommandBuffer cb,const VkRenderingInfo* info){
    if(!(info->flags&(VK_RENDERING_SUSPENDING_BIT|VK_RENDERING_RESUMING_BIT)))gpustats::start(cb,gpustats::graphics);
    vkCmdBeginRendering(cb,info);
}
void trace_vkCmdEndRendering(VkCommandBuffer cb){
    vkCmdEndRendering(cb);
    gpustats::finish(cb,gpustats::graphics);
}
VkResult trace_vkAcquireNextImageKHR(VkDevice d,VkSwapchainKHR c,uint64_t t,VkSemaphore sem,VkFence f,uint32_t* i){
    if(queues::tracksImages(queues::mode()))return DirectQueues::image(d,c,t,sem,f,i);
    return vkAcquireNextImageKHR(d,c,t,sem,f,i);
}
VkResult trace_vkAcquireNextImage2KHR(VkDevice d,const VkAcquireNextImageInfoKHR* info,uint32_t* i){
    if(queues::tracksImages(queues::mode()))return DirectQueues::image2(d,info,i);
    return vkAcquireNextImage2KHR(d,info,i);
}
void trace_vkDestroySemaphore(VkDevice d,VkSemaphore sem,const VkAllocationCallbacks* a){
    if(queues::mode()==rtstats::acquire)return DirectQueues::drop(d,sem,a);
    vkDestroySemaphore(d,sem,a);
}
void trace_vkGetDeviceQueue(VkDevice d,uint32_t family,uint32_t index,VkQueue* q){
    if(queues::usesMarker(queues::mode()))return DirectQueues::queue(d,family,index,q);
    vkGetDeviceQueue(d,family,index,q);
}
void trace_vkGetDeviceQueue2(VkDevice d,const VkDeviceQueueInfo2* info,VkQueue* q){
    if(queues::usesMarker(queues::mode()))return DirectQueues::queue2(d,info,q);
    vkGetDeviceQueue2(d,info,q);
}
void trace_vkDestroyDevice(VkDevice d,const VkAllocationCallbacks* a){
#ifdef AMD_RASTER
    rx_dispatch::release(d);
    rx_target::forget(d);
    pipecache::release(d);
#endif
    gpustats::release(d,VK_NULL_HANDLE);
    if(queues::usesMarker(queues::mode()))return DirectQueues::release(d,a);
    vkDestroyDevice(d,a);
}
VkResult trace_vkQueueSubmit(VkQueue q,uint32_t n,const VkSubmitInfo* b,VkFence f){
    gpustats::submitting(n,b);
    auto m=queues::mode();
    if(m==rtstats::acquire || queues::usesMarker(m))return DirectQueues::send(q,n,b,f);
    return vkQueueSubmit(q,n,b,f);
}
VkResult trace_vkQueueSubmit2(VkQueue q,uint32_t n,const VkSubmitInfo2* b,VkFence f){
    gpustats::submitting(n,b);
    auto m=queues::mode();
    if(m==rtstats::acquire || queues::usesMarker(m))return DirectQueues::send2<false>(q,n,b,f);
    return vkQueueSubmit2(q,n,b,f);
}
VkResult trace_vkCreateInstance(const VkInstanceCreateInfo *ci,const VkAllocationCallbacks *a,VkInstance *out){
#ifdef AMD_RASTER
    if(capture())startup_watch::begin();
#endif
    record("instance launcher=%d buildMode=%d api=%u",int(launcher()),LAUNCHER_TEST,ci->pApplicationInfo?ci->pApplicationInfo->apiVersion:0);
    auto r=vkCreateInstance(ci,a,out);record("instance result=%d",r);return r;
}
VkResult trace_vkEnumerateDeviceExtensionProperties(VkPhysicalDevice gpu,const char *l,uint32_t *n,VkExtensionProperties *out){
    auto cap=out?*n:0;
    VkResult r;
    try {r=enumerate(gpu,l,n,out);} catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
    if(r==VK_SUCCESS||r==VK_INCOMPLETE){
        record("enum layer=%s cap=%u n=%u result=%d",l?l:"-",cap,*n,r);
        if(out) for(auto name:{"VK_KHR_deferred_host_operations","VK_KHR_pipeline_library","VK_KHR_ray_tracing_pipeline","VK_KHR_acceleration_structure","VK_KHR_ray_query","VK_NV_mesh_shader"})
            record("%s=%d",name,int(has(out,*n,name)));
    }else record("enum error=%d",r);
    return r;
}
void trace_vkGetPhysicalDeviceProperties(VkPhysicalDevice g,VkPhysicalDeviceProperties *p){
    vkGetPhysicalDeviceProperties(g,p);props(*p);
#ifdef AMD_RASTER
    rx_vendor::properties(g,*p);
#endif
}
#ifdef AMD_RASTER
void trace_vkGetPhysicalDeviceProperties2(VkPhysicalDevice g,VkPhysicalDeviceProperties2 *p){vkGetPhysicalDeviceProperties2(g,p);if(testGPU(g))lab::features(p->pNext);props(p->properties);chain(p->pNext);rx_vendor::properties(g,p->properties);}
#else
void trace_vkGetPhysicalDeviceProperties2(VkPhysicalDevice g,VkPhysicalDeviceProperties2 *p){vkGetPhysicalDeviceProperties2(g,p);props(p->properties);chain(p->pNext);}
#endif
void trace_vkGetPhysicalDeviceFeatures(VkPhysicalDevice g,VkPhysicalDeviceFeatures *p){vkGetPhysicalDeviceFeatures(g,p);record("features int16=%u",p->shaderInt16);}
void trace_vkGetPhysicalDeviceFeatures2(VkPhysicalDevice g,VkPhysicalDeviceFeatures2 *p){
#ifdef AMD_RASTER
    vkGetPhysicalDeviceFeatures2(g,p);if(testGPU(g))lab::features(p->pNext);record("features2 int16=%u",p->features.shaderInt16);chain(p->pNext);
#else
    vkGetPhysicalDeviceFeatures2(g,p);record("features2 int16=%u",p->features.shaderInt16);chain(p->pNext);
#endif
    if(!capture() || !testGPU(g))return;
    auto n=(VkBaseOutStructure*)p->pNext;
    if(!n || n->sType!=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES)return;
    n=n->pNext;
    if(n && n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES){
        record("capture: simulate shaderFloat16 for engine query only");
        ((VkPhysicalDeviceVulkan12Features*)n)->shaderFloat16=VK_TRUE;
    }
}
void trace_vkGetPhysicalDeviceFormatProperties2(VkPhysicalDevice g,VkFormat fmt,VkFormatProperties2 *p){
    vkGetPhysicalDeviceFormatProperties2(g,fmt,p);
    if(fmt!=VK_FORMAT_R16G16B16A16_UNORM)return;
#ifdef AMD_RASTER
    // The engine also checks format 91 before loading its AS function table.
    // RT Off handles the build-size query and AS objects locally. No AS
    // operations or synthetic vertex format capabilities go to the driver.
    const bool isLauncher=launcher();
    const bool isGame=capture();
    if((isLauncher || isGame) && testGPU(g)){
        auto& flags=p->formatProperties.bufferFeatures;
        const auto before=flags;
        flags|=VK_FORMAT_FEATURE_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR;
        if(isGame){
            for(auto node=(VkBaseOutStructure*)p->pNext;node;node=node->pNext)
                if(node->sType==VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3)
                    reinterpret_cast<VkFormatProperties3*>(node)->bufferFeatures|=
                        VK_FORMAT_FEATURE_2_ACCELERATION_STRUCTURE_VERTEX_BUFFER_BIT_KHR;
        }
        rtstats::View marker(true);
        if(marker.data){
            auto view=marker.data+rtstats::labOffset;
            InterlockedExchange64(view+(isLauncher?rtstats::formatBefore:rtstats::gameFormatBefore),before);
            InterlockedExchange64(view+(isLauncher?rtstats::formatAfter:rtstats::gameFormatAfter),flags);
            InterlockedIncrement64(view+(isLauncher?rtstats::formatSeen:rtstats::gameFormatSeen));
        }
        record("%s fmt91 original=%08x reported=%08x",isLauncher?"launcher":"game",before,flags);
    }
#endif
    record("fmt91 buffer=%08x",p->formatProperties.bufferFeatures);
}
VkResult trace_vkCreateDevice(VkPhysicalDevice g,const VkDeviceCreateInfo *ci,const VkAllocationCallbacks *a,VkDevice *out){
    record("vkCreateDevice requested");
#ifdef PORTABLE
    // The engine may choose a different GPU than the first one enumerated.
    if(capture() && !testGPU(g)){
        record("STOP selected adapter does not match this compatibility path");
        *out=VK_NULL_HANDLE;
        return VK_ERROR_FEATURE_NOT_PRESENT;
    }
#endif
    for(unsigned i=0;i<ci->enabledExtensionCount;i++)record("enable %s",ci->ppEnabledExtensionNames[i]);
    chain(ci->pNext);
    VkDeviceCreateInfo local=*ci;
#ifdef AMD_RASTER
    if(capture()){
        LONG64 requested=0;
        for(uint32_t k=0;k<ci->enabledExtensionCount;++k)
            requested|=rx_vendor::bit(ci->ppEnabledExtensionNames[k]);
        rx_vendor::observe(rtstats::requestedAmd,requested);
    }
    lab::Device device;
    bool syncAdded=false;
    try{
        if((capture() || launcher()) && testGPU(g) && !device.prepare(local)){
            *out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;
        }
        if(capture())syncAdded=rx_dispatch::prepare(g,local);
    }catch(const std::bad_alloc&){
        *out=VK_NULL_HANDLE;return VK_ERROR_OUT_OF_HOST_MEMORY;
    }
#else
    VkPhysicalDeviceFeatures2 f2{};
    VkPhysicalDeviceVulkan11Features v11{};
    VkPhysicalDeviceVulkan12Features v12{};
    VkPhysicalDeviceVulkan13Features v13{};
    VkPhysicalDeviceDedicatedAllocationImageAliasingFeaturesNV aliasing{};
    VkPhysicalDeviceRayTracingInvocationReorderFeaturesNV reorder{};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR accel{};
    VkPhysicalDeviceRayTracingPipelineFeaturesKHR ray{};
    const char *exts[256]{};
    if(capture()){
        auto node=(const VkBaseInStructure*)ci->pNext;
        // Copy only a recognized prefix, keeping the unmodified suffix by reference.
        if(node && node->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2){
            f2=*(const VkPhysicalDeviceFeatures2*)node;node=node->pNext;
        }
        if(node && node->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES){
            v11=*(const VkPhysicalDeviceVulkan11Features*)node;node=node->pNext;
        }
        if(!node || node->sType!=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES){
            record("capture STOP unknown device prefix");*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;
        }
        v12=*(const VkPhysicalDeviceVulkan12Features*)node;v12.shaderFloat16=VK_FALSE;
        void *prefix=&v12;
        if(v11.sType){v11.pNext=prefix;prefix=&v11;}
        if(f2.sType){f2.pNext=prefix;prefix=&f2;}
        local.pNext=prefix;
        record("driver shaderFloat16=0");
        if(PIPELINE_TEST){
            if(ci->enabledExtensionCount>256)return VK_ERROR_INITIALIZATION_FAILED;
            local.ppEnabledExtensionNames=exts;local.enabledExtensionCount=0;
            for(uint32_t i=0;i<ci->enabledExtensionCount;i++){
                const char *s=ci->ppEnabledExtensionNames[i];
                if(!strcmp(s,"VK_NV_mesh_shader")){
                    record("STOP engine requested unsupported mesh shader");*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;
                }
                if(strcmp(s,"VK_KHR_ray_query"))exts[local.enabledExtensionCount++]=s;
                else record("driver exclude VK_KHR_ray_query");
            }
            // Preserve the engine's AS/RT requests. Copy through the query node
            // without altering caller memory or dropping any unrelated feature.
            bool found=false;
            for(auto p=node->pNext;p;p=p->pNext)if(p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR)found=true;
            if(found){
                void **link=&v12.pNext;
                for(auto p=node->pNext;p;p=p->pNext){
                    if(p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR){
                        *link=const_cast<VkBaseInStructure*>(p->pNext);
                        record("driver exclude RayQueryFeaturesKHR");break;
                    }
#define COPY_NODE(tag,x) case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_##tag: x=*(const decltype(x)*)p;*link=&x;link=&x.pNext;break
                    switch(p->sType){
                        COPY_NODE(VULKAN_1_3_FEATURES,v13);
                        COPY_NODE(DEDICATED_ALLOCATION_IMAGE_ALIASING_FEATURES_NV,aliasing);
                        COPY_NODE(RAY_TRACING_INVOCATION_REORDER_FEATURES_NV,reorder);
                        COPY_NODE(ACCELERATION_STRUCTURE_FEATURES_KHR,accel);
                        COPY_NODE(RAY_TRACING_PIPELINE_FEATURES_KHR,ray);
                        default:record("STOP unrecognized pNext prefix %d",p->sType);*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;
                    }
#undef COPY_NODE
                }
            }
        }
    }
#endif
#ifdef AMD_RASTER
    if(capture()){
        for(uint32_t j=0;j<local.enabledExtensionCount;j++){
            auto name=local.ppEnabledExtensionNames[j];
            record("RT OFF driver extension %s",name);
            if(lab::drop(name))return VK_ERROR_EXTENSION_NOT_PRESENT;
        }
        record("RT OFF disabled KHR AS, RT pipeline, Ray Query and NV reorder");
    }
#endif
    auto r=vkCreateDevice(g,&local,a,out);
    if(r==VK_SUCCESS && capture() && testGPU(g)){
        display::physical.store(g);
        display::logical.store(*out);
#ifdef AMD_RASTER
        VkPhysicalDeviceProperties properties{};
        vkGetPhysicalDeviceProperties(g,&properties);
        pipecache::configure(*out,properties);
        startup_watch::begin();
        startup_watch::driverImages();
        rx_dispatch::configure(*out,local,syncAdded);
        graphics_trace::configure(*out,properties);
#endif
    }
    record("vkCreateDevice result=%d",r);return r;
}
#ifdef AMD_RASTER
void trace_vkDestroyShaderModule(VkDevice d,VkShaderModule m,const VkAllocationCallbacks* a){
    if(m)rx_target::forget(d,m);
    vkDestroyShaderModule(d,m,a);
}
#endif
VkResult trace_vkCreateShaderModule(VkDevice d,const VkShaderModuleCreateInfo *ci,const VkAllocationCallbacks *a,VkShaderModule *out){
#ifdef AMD_RASTER
    const size_t sourceBytes=ci->codeSize;
#endif
    auto original=ci->pCode;
    auto tag=gpustats::enabled()?gpustats::identity(ci):0;
#if defined(REPLAY) || defined(LIVE)
    VkShaderModuleCreateInfo local=*ci;
#endif
#ifdef REPLAY
    if(capture()){
        if(const Pair *pair=lookup(ci->pCode,ci->codeSize)){
            record("replace #%zu old=%zu new=%zu",size_t(pair-table),pair->size,pair->length);
            local.pCode=reinterpret_cast<const uint32_t*>(cache_data+pair->dst);
            local.codeSize=pair->length;
            ci=&local;
        }
    }
#endif
#ifdef AMD_RASTER
    if(capture() && lab::rayStage(ci)){
        local.pCode=lab::inert;local.codeSize=sizeof(lab::inert);
        record("Raster inert RT stage");rtstats::add(rtstats::rayModules);
        return vkCreateShaderModule(d,&local,a,out);
    }
#endif
    uint32_t sourceHash=0;
    bool accepted=shader(ci->pCode,ci->codeSize,&sourceHash);
    uint32_t finalHash=sourceHash;
#ifdef AMD_RASTER
    const bool track=capture() && !accepted;
    if(track)record("conversion begin tid=%lu source=%08x",GetCurrentThreadId(),sourceHash);
#endif
#ifdef LIVE
    std::vector<uint32_t> converted;
    if(!accepted && capture() && !rejectedModule.load()){
        try{
            SetLastError(0);
            if(translate(ci->pCode,ci->codeSize,converted) && shader(converted.data(),converted.size()*4,&finalHash)){
                local.pCode=converted.data();local.codeSize=converted.size()*4;ci=&local;
                accepted=true;record("runtime replacement bytes=%zu",local.codeSize);
            }else record("channel failed error=%lu bytes=%zu",GetLastError(),converted.size()*4);
        }catch(...){record("translation failed");}
    }
#endif
#if defined(AMD_RASTER) && defined(LIVE)
    // These two take AMD's driver minutes to load as shipped (ids also in tools/slim.py).
    // The converter rewrites them locally. On any failure the original is used.
    std::vector<uint32_t> slimmed;
    if(accepted && capture() && (sourceHash==0xe7258da0u || sourceHash==0xa4065db9u)){
        try{
            uint32_t slimHash=0;
            if(translate(ci->pCode,ci->codeSize,slimmed) && shader(slimmed.data(),slimmed.size()*4,&slimHash)){
                local.pCode=slimmed.data();local.codeSize=slimmed.size()*4;ci=&local;finalHash=slimHash;
                record("slimmed source=%08x bytes=%zu",sourceHash,local.codeSize);
            }else record("slim failed source=%08x",sourceHash);
        }catch(...){record("slim failed source=%08x",sourceHash);}
    }
#endif
#ifdef AMD_RASTER
    if(track)record("conversion %s tid=%lu source=%08x",accepted?"driver":"failed",GetCurrentThreadId(),sourceHash);
#endif
    if(!accepted && capture()){rejectedModule=true;record("capture STOP shader");*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;}
#ifdef PORTABLE
    // Apply only after normal compatibility translation, including memory hits.
    std::vector<uint32_t> masked;
    if(rtstats::experiment()){
        try{
            unsigned sites=rtprobe::mask(ci->pCode,ci->codeSize,masked);
            if(sites){
                std::vector<uint32_t> verified;
                if(translate(masked.data(),ci->codeSize,verified,true) && verified==masked){
                    local.pCode=masked.data();
                    ci=&local;
                    rtstats::add(rtstats::rayModules);
                    rtstats::add(rtstats::raySites,sites);
                }else rtstats::add(rtstats::rayFallback);
            }
        }catch(...){rtstats::add(rtstats::rayFallback);}
    }
#endif
    auto r=vkCreateShaderModule(d,ci,a,out);
#ifdef AMD_RASTER
    if(r==VK_SUCCESS && capture())rx_target::remember(d,*out,sourceHash,sourceBytes,original!=ci->pCode);
    if(track)record("conversion end tid=%lu source=%08x result=%d",GetCurrentThreadId(),sourceHash,int(r));
    record("shader result=%d module=%p device=%p source=%08x final=%08x converted=%u",
           r,r==VK_SUCCESS?(void*)*out:nullptr,(void*)d,sourceHash,finalHash,unsigned(original!=ci->pCode));
#else
    record("shader result=%d module=%p",r,r==VK_SUCCESS?(void*)*out:nullptr);
#endif
    if(r==VK_SUCCESS)gpustats::module(d,*out,tag,original!=ci->pCode);
    if(r!=VK_SUCCESS && capture())rejectedModule=true;
    return r;
}
VkResult trace_vkCreateSwapchainKHR(VkDevice d,const VkSwapchainCreateInfoKHR *info,const VkAllocationCallbacks *a,VkSwapchainKHR *o){
    auto fn=(PFN_vkCreateSwapchainKHR)vkGetDeviceProcAddr(d,"vkCreateSwapchainKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    const auto stats=rtstats::counters();
    const bool requested=stats && (stats[rtstats::count]>=rtstats::fifo && stats[rtstats::count]<=rtstats::onImage);
    auto local=*info;
    if(requested && display::canUseFifo(d,*info))local.presentMode=VK_PRESENT_MODE_FIFO_KHR;
    // A call can retire oldSwapchain even on failure. Never try creation twice.
    auto r=fn(d,&local,a,o);
    if(requested){
        bool active=r==VK_SUCCESS && local.presentMode==VK_PRESENT_MODE_FIFO_KHR;
        rtstats::add(active?rtstats::fifoActive:rtstats::fifoSkipped);
    }
    record("swapchain width=%u height=%u format=%d mode=%d result=%d original=%d fifo=%d",
        info->imageExtent.width,info->imageExtent.height,info->imageFormat,local.presentMode,r,
        info->presentMode,int(requested));
    return r;
}
VkResult trace_vkQueuePresentKHR(VkQueue q,const VkPresentInfoKHR *info){
    const auto stats=rtstats::counters();
    if(stats && stats[rtstats::count]==rtstats::paced){
        static pacing::Limiter limiter(stats[rtstats::count+2]);
        if(auto us=limiter.waitUs()){
            rtstats::add(rtstats::pacedWaits);
            rtstats::add(rtstats::waitUs,us);
        }
    }
    // Imported from the verified sibling loader, like vkCreateGraphicsPipelines.
    if(gpustats::enabled() && stats[rtstats::present]%gpustats::stride==0)rtstats::add(rtstats::gpuSamples);
    rtstats::presentInterval();
    auto r=vkQueuePresentKHR(q,info);
#ifdef AMD_RASTER
    if(r==VK_SUCCESS || r==VK_SUBOPTIMAL_KHR)startup_watch::finish();
    graphics_trace::presented(r);
    pipecache::tick();
#endif
    if((queues::usesMarker(queues::mode())) && (r==VK_SUCCESS || r==VK_SUBOPTIMAL_KHR))queues::after(q,info);
    rtstats::add(rtstats::present);
    if(r!=VK_SUCCESS && r!=VK_SUBOPTIMAL_KHR)rtstats::add(rtstats::errors);
    if(!stats || rtstats::detailed()){
        static std::atomic<unsigned> frames{};
        auto i=frames.fetch_add(1);
        if(i<3 || i%300==0 || r!=VK_SUCCESS)record("present index=%u result=%d",i,r);
    }else if(r!=VK_SUCCESS && r!=VK_SUBOPTIMAL_KHR)record("present result=%d",r);
    return r;
}
VkResult trace_vkGetDeferredOperationResultKHR(VkDevice d,VkDeferredOperationKHR op){
    auto fn=(PFN_vkGetDeferredOperationResultKHR)vkGetDeviceProcAddr(d,"vkGetDeferredOperationResultKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    auto r=fn(d,op);if(r!=VK_NOT_READY)record("deferred result=%d",r);return r;
}
VkResult trace_vkCreateGraphicsPipelines(VkDevice d,VkPipelineCache c,uint32_t n,const VkGraphicsPipelineCreateInfo *i,const VkAllocationCallbacks *a,VkPipeline *o){
#ifdef AMD_RASTER
    graphics_trace::Call call(d,c,n);
    if(stopPipelines(n,o))return call.finish(VK_ERROR_FEATURE_NOT_PRESENT,"rejected_shader");
    for(uint32_t j=0;j<n;j++){
        call.item(j,i[j]);
        for(uint32_t k=0;k<i[j].stageCount;k++){
            const auto& stage=i[j].pStages[k];
            uint32_t code=0;
            bool valid=stageInfo(stage,&code);
            call.stage(j,k,stage,code);
            if(!valid && capture()){
                std::fill_n(o,n,VK_NULL_HANDLE);
                return call.finish(VK_ERROR_FEATURE_NOT_PRESENT,"invalid_stage");
            }
        }
    }
    VkResult r;
    {
        std::unique_lock<std::recursive_mutex> gate(graphics_trace::pipelineLock,std::defer_lock);
        if(call.id && graphics_trace::serialDevice.load()==d){
            record("gfx wait id=%llu tid=%lu",call.id,call.tid);
            gate.lock();
        }
        r=call.finish(rx_target::create(call,d,c,n,i,a,o));
    }
#else
    if(stopPipelines(n,o))return VK_ERROR_FEATURE_NOT_PRESENT;
    for(unsigned j=0;j<n;j++)for(unsigned k=0;k<i[j].stageCount;k++)if(!stageInfo(i[j].pStages[k])&&capture()){std::fill_n(o,n,VK_NULL_HANDLE);return VK_ERROR_FEATURE_NOT_PRESENT;}
    auto r=vkCreateGraphicsPipelines(d,c,n,i,a,o);
#endif
    record("graphics n=%u result=%d",n,r);return r;
}
VkResult trace_vkCreateComputePipelines(VkDevice d,VkPipelineCache c,uint32_t n,const VkComputePipelineCreateInfo *i,const VkAllocationCallbacks *a,VkPipeline *o){
    if(stopPipelines(n,o))return VK_ERROR_FEATURE_NOT_PRESENT;
    for(unsigned j=0;j<n;j++)if(!stageInfo(i[j].stage)&&capture()){std::fill_n(o,n,VK_NULL_HANDLE);return VK_ERROR_FEATURE_NOT_PRESENT;}
#ifdef AMD_RASTER
    c=pipecache::use(d,c);
#endif
    auto r=vkCreateComputePipelines(d,c,n,i,a,o);
    if(r==VK_SUCCESS)gpustats::createdPipelines(d,n,i,o);
    record("compute n=%u result=%d",n,r);return r;
}
VkResult trace_vkCreateRayTracingPipelinesKHR(VkDevice d,VkDeferredOperationKHR defer,VkPipelineCache c,uint32_t n,const VkRayTracingPipelineCreateInfoKHR *i,const VkAllocationCallbacks *a,VkPipeline *o){
    if(stopPipelines(n,o))return VK_ERROR_FEATURE_NOT_PRESENT;
    auto fn=(PFN_vkCreateRayTracingPipelinesKHR)vkGetDeviceProcAddr(d,"vkCreateRayTracingPipelinesKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    for(unsigned j=0;j<n;j++)for(unsigned k=0;k<i[j].stageCount;k++)if(!stageInfo(i[j].pStages[k])&&capture()){std::fill_n(o,n,VK_NULL_HANDLE);return VK_ERROR_FEATURE_NOT_PRESENT;}
    auto r=fn(d,defer,c,n,i,a,o);record("RT n=%u result=%d",n,r);return r;
}
PFN_vkVoidFunction trace_vkGetInstanceProcAddr(VkInstance,const char*);
PFN_vkVoidFunction trace_vkGetDeviceProcAddr(VkDevice,const char*);
#ifdef AMD_RASTER
} // extern "C"
#include "startup_trace.hpp"
extern "C" {
#endif
static PFN_vkVoidFunction redirect(const char *name,PFN_vkVoidFunction real){
#ifdef AMD_RASTER
    // Instance lookup may return a loader trampoline even without device support.
    if(strstr(name,"Micromap") && (capture() || launcher())){
        record("RT Off: hidden command %s",name);
        return nullptr;
    }
#endif
#ifdef AMD_RASTER
    if(capture()){
        if(real)if(auto fn=startupRoute(name))return fn;
        if(auto fn=amdRoute(name)){
            if(auto observer=startupRoute(name))return observer;
            return fn;
        }
        if(strstr(name,"TraceRays") || strstr(name,"AccelerationStructure") || strstr(name,"RayTracing") || strstr(name,"DeferredOperation"))return nullptr;
        if(!strcmp(name,"vkCmdBindPipeline"))return (PFN_vkVoidFunction)trace_vkCmdBindPipeline;
    }
#endif
    if(!real)return nullptr;
#define WRAP(x) if(!strcmp(name,#x))return (PFN_vkVoidFunction)trace_##x
#ifdef AMD_RASTER
    if(!strcmp(name,"vkGetPhysicalDeviceFormatProperties2KHR"))return (PFN_vkVoidFunction)trace_vkGetPhysicalDeviceFormatProperties2;
    if(!strcmp(name,"vkGetPhysicalDeviceProperties2KHR"))return (PFN_vkVoidFunction)trace_vkGetPhysicalDeviceProperties2;
    if(!strcmp(name,"vkGetPhysicalDeviceFeatures2KHR"))return (PFN_vkVoidFunction)trace_vkGetPhysicalDeviceFeatures2;
#endif
    WRAP(vkGetInstanceProcAddr);WRAP(vkGetDeviceProcAddr);WRAP(vkCreateInstance);
    WRAP(vkEnumerateDeviceExtensionProperties);WRAP(vkGetPhysicalDeviceFeatures);
    WRAP(vkGetPhysicalDeviceProperties);WRAP(vkGetPhysicalDeviceProperties2);
    WRAP(vkGetPhysicalDeviceFormatProperties2);WRAP(vkGetPhysicalDeviceFeatures2);
#ifdef AMD_RASTER
    WRAP(vkDestroyShaderModule);WRAP(vkDestroyDevice);
#endif
    WRAP(vkCreateDevice);WRAP(vkCreateShaderModule);WRAP(vkCreateGraphicsPipelines);
    WRAP(vkCreateComputePipelines);WRAP(vkCreateRayTracingPipelinesKHR);
    WRAP(vkQueuePresentKHR);WRAP(vkCreateSwapchainKHR);
    WRAP(vkGetDeferredOperationResultKHR);
    if(gpustats::enabled()){
        WRAP(vkCreateCommandPool);
        WRAP(vkDestroyCommandPool);
        WRAP(vkAllocateCommandBuffers);
        WRAP(vkFreeCommandBuffers);
        WRAP(vkBeginCommandBuffer);
        WRAP(vkCmdBindPipeline);
        WRAP(vkCmdDispatch);
        WRAP(vkCmdDispatchBase);
        WRAP(vkCmdDispatchIndirect);
        WRAP(vkCmdBeginRenderPass);
        WRAP(vkCmdEndRenderPass);
        WRAP(vkCmdBeginRenderPass2);
        WRAP(vkCmdEndRenderPass2);
        WRAP(vkCmdBeginRendering);
        WRAP(vkCmdEndRendering);
    }
#undef WRAP
    return real;
}
PFN_vkVoidFunction trace_vkGetInstanceProcAddr(VkInstance i,const char *n){
#ifdef AMD_RASTER
    rtstats::observeProxy();
#endif
    auto fn=vkGetInstanceProcAddr(i,n); record("GIPA %s available=%d",n,!!fn);
#ifdef AMD_RASTER
    auto routed=redirect(n,fn);
    return startup_trace::done.load()?routed:lab6::lookup(n,false,fn,routed,startup_watch::next.load());
#else
    return redirect(n,queues::route<false>(n,rtstats::Dispatch<false>::route(n,fn)));
#endif
}
PFN_vkVoidFunction trace_vkGetDeviceProcAddr(VkDevice d,const char *n){
    auto fn=vkGetDeviceProcAddr(d,n);record("GDPA %s available=%d",n,!!fn);
#ifdef AMD_RASTER
    auto route=[&]() -> PFN_vkVoidFunction {
        if(!fn && capture()){
            if(auto bridge=rx_dispatch::resolve(d,n,fn))return bridge;
            if(!strcmp(n,"vkCmdPipelineBarrier2KHR") || !strcmp(n,"vkCmdWriteTimestamp2KHR"))return nullptr;
        }
        return redirect(n,fn);
    };
    auto routed=route();
    return startup_trace::done.load()?routed:lab6::lookup(n,true,fn,routed,startup_watch::next.load());
#else
    return redirect(n,queues::route<true>(n,rtstats::Dispatch<true>::route(n,fn)));
#endif
}
}
