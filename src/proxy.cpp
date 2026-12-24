#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <cstdarg>
#include <vector>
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
static bool capture(){
    static const bool active=CAPTURE && processIs(L"DOOMTheDarkAges.exe") &&
        (!COLLECT || wcsstr(GetCommandLineW(),L"+r_allowRayTracingOnOlderGPUs 1"));
    return active;
}
static void record(const char *fmt,...) {
    static SRWLOCK lock=SRWLOCK_INIT;
    AcquireSRWLockExclusive(&lock);
    static HANDLE file=[]{
        wchar_t path[MAX_PATH]{};
        DWORD n=GetTempPathW(MAX_PATH,path);
        if(!n || n>MAX_PATH-60) return INVALID_HANDLE_VALUE;
        swprintf(path+n,60,L"doom-vk-%lu-%llu.log",GetCurrentProcessId(),GetTickCount64());
        return CreateFileW(path,GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    }();
    if(file!=INVALID_HANDLE_VALUE){
        char buf[1024]; va_list a; va_start(a,fmt);
        vsnprintf(buf,sizeof(buf)-2,fmt,a); va_end(a);
        size_t n=strlen(buf); buf[n++]='\n'; DWORD wrote;
        WriteFile(file,buf,(DWORD)n,&wrote,nullptr);
    }
    ReleaseSRWLockExclusive(&lock);
}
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
    VkPhysicalDeviceProperties p{}; vkGetPhysicalDeviceProperties(gpu,&p);
    return p.vendorID==0x10de && p.deviceID==0x1b06;
}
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
        std::vector<VkExtensionProperties> list(size_t(n)+2);
        r=vkEnumerateDeviceExtensionProperties(gpu,nullptr,&n,list.data());
        if(r==VK_INCOMPLETE) continue;
        if(r!=VK_SUCCESS) return r;
        for(auto name:{"VK_KHR_ray_query","VK_NV_mesh_shader"}){
            if(has(list.data(),n,name)) continue;
            if(capture() && !MESH_CHECK && !strcmp(name,"VK_NV_mesh_shader")) continue;
            record("%s +%s",launcher()?"launcher":"engine",name);
            strcpy(list[n].extensionName,name);
            list[n++].specVersion=1;
        }
        if(!dst){*count=n;return VK_SUCCESS;}
        *count=std::min(*count,n);
        std::copy_n(list.begin(),*count,dst);
        return *count<n?VK_INCOMPLETE:VK_SUCCESS;
    }
    return VK_ERROR_INITIALIZATION_FAILED;
}
static std::atomic<bool> rejectedModule{false};
static bool shader(const uint32_t *words,size_t bytes){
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
    record("SPV hash=%08x bytes=%zu stage=%u RayQuery=%u RT=%u Float16=%u Mesh=%u",hash,bytes,stage,rq,rt,fp,mesh);
    if(capture() && (fp || rq || mesh)){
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
    return !(fp || rq || mesh);
}
static bool stageInfo(const VkPipelineShaderStageCreateInfo &s) {
    record("stage=%x entry=%.120s module=%p",unsigned(s.stage),s.pName?s.pName:"?",(void*)s.module);
    for(auto n=(const VkBaseInStructure*)s.pNext;n;n=n->pNext){
        if(n->sType==VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO){
            auto x=(const VkShaderModuleCreateInfo*)n;
            return shader(x->pCode,x->codeSize);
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
extern "C" {
VkResult trace_vkCreateInstance(const VkInstanceCreateInfo *ci,const VkAllocationCallbacks *a,VkInstance *out){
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
void trace_vkGetPhysicalDeviceProperties(VkPhysicalDevice g,VkPhysicalDeviceProperties *p){vkGetPhysicalDeviceProperties(g,p);props(*p);}
void trace_vkGetPhysicalDeviceProperties2(VkPhysicalDevice g,VkPhysicalDeviceProperties2 *p){vkGetPhysicalDeviceProperties2(g,p);props(p->properties);chain(p->pNext);}
void trace_vkGetPhysicalDeviceFeatures(VkPhysicalDevice g,VkPhysicalDeviceFeatures *p){vkGetPhysicalDeviceFeatures(g,p);record("features int16=%u",p->shaderInt16);}
void trace_vkGetPhysicalDeviceFeatures2(VkPhysicalDevice g,VkPhysicalDeviceFeatures2 *p){
    vkGetPhysicalDeviceFeatures2(g,p);record("features2 int16=%u",p->features.shaderInt16);chain(p->pNext);
    if(!capture())return;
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
    if(fmt==91)record("fmt91 buffer=%08x",p->formatProperties.bufferFeatures);
}
VkResult trace_vkCreateDevice(VkPhysicalDevice g,const VkDeviceCreateInfo *ci,const VkAllocationCallbacks *a,VkDevice *out){
    record("vkCreateDevice requested");
    for(unsigned i=0;i<ci->enabledExtensionCount;i++)record("enable %s",ci->ppEnabledExtensionNames[i]);
    chain(ci->pNext);
    VkDeviceCreateInfo local=*ci;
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
    auto r=vkCreateDevice(g,&local,a,out);record("vkCreateDevice result=%d",r);return r;
}
VkResult trace_vkCreateShaderModule(VkDevice d,const VkShaderModuleCreateInfo *ci,const VkAllocationCallbacks *a,VkShaderModule *out){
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
    bool accepted=shader(ci->pCode,ci->codeSize);
#ifdef LIVE
    std::vector<uint32_t> converted;
    if(!accepted && capture() && !rejectedModule.load()){
        try{
            SetLastError(0);
            if(translate(ci->pCode,ci->codeSize,converted) && shader(converted.data(),converted.size()*4)){
                local.pCode=converted.data();local.codeSize=converted.size()*4;ci=&local;
                accepted=true;record("runtime replacement bytes=%zu",local.codeSize);
            }else record("channel failed error=%lu bytes=%zu",GetLastError(),converted.size()*4);
        }catch(...){record("translation failed");}
    }
#endif
    if(!accepted && capture()){rejectedModule=true;record("capture STOP shader");*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;}
    auto r=vkCreateShaderModule(d,ci,a,out);record("shader result=%d module=%p",r,r==VK_SUCCESS?(void*)*out:nullptr);
    if(r!=VK_SUCCESS && capture())rejectedModule=true;
    return r;
}
VkResult trace_vkCreateSwapchainKHR(VkDevice d,const VkSwapchainCreateInfoKHR *info,const VkAllocationCallbacks *a,VkSwapchainKHR *o){
    auto fn=(PFN_vkCreateSwapchainKHR)vkGetDeviceProcAddr(d,"vkCreateSwapchainKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    auto r=fn(d,info,a,o);
    record("swapchain width=%u height=%u format=%d mode=%d result=%d",
        info->imageExtent.width,info->imageExtent.height,info->imageFormat,info->presentMode,r);
    return r;
}
VkResult trace_vkQueuePresentKHR(VkQueue q,const VkPresentInfoKHR *info){
    auto fn=(PFN_vkQueuePresentKHR)GetProcAddress(GetModuleHandleW(L"vulkan-1_real.dll"),"vkQueuePresentKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    auto r=fn(q,info);
    static std::atomic<unsigned> frames{};
    auto i=frames.fetch_add(1);
    if(i<3 || i%300==0 || r!=VK_SUCCESS)record("present index=%u result=%d",i,r);
    return r;
}
VkResult trace_vkGetDeferredOperationResultKHR(VkDevice d,VkDeferredOperationKHR op){
    auto fn=(PFN_vkGetDeferredOperationResultKHR)vkGetDeviceProcAddr(d,"vkGetDeferredOperationResultKHR");
    if(!fn)return VK_ERROR_EXTENSION_NOT_PRESENT;
    auto r=fn(d,op);if(r!=VK_NOT_READY)record("deferred result=%d",r);return r;
}
VkResult trace_vkCreateGraphicsPipelines(VkDevice d,VkPipelineCache c,uint32_t n,const VkGraphicsPipelineCreateInfo *i,const VkAllocationCallbacks *a,VkPipeline *o){
    if(stopPipelines(n,o))return VK_ERROR_FEATURE_NOT_PRESENT;
    for(unsigned j=0;j<n;j++)for(unsigned k=0;k<i[j].stageCount;k++)if(!stageInfo(i[j].pStages[k])&&capture()){std::fill_n(o,n,VK_NULL_HANDLE);return VK_ERROR_FEATURE_NOT_PRESENT;}
    auto r=vkCreateGraphicsPipelines(d,c,n,i,a,o);record("graphics n=%u result=%d",n,r);return r;
}
VkResult trace_vkCreateComputePipelines(VkDevice d,VkPipelineCache c,uint32_t n,const VkComputePipelineCreateInfo *i,const VkAllocationCallbacks *a,VkPipeline *o){
    if(stopPipelines(n,o))return VK_ERROR_FEATURE_NOT_PRESENT;
    for(unsigned j=0;j<n;j++)if(!stageInfo(i[j].stage)&&capture()){std::fill_n(o,n,VK_NULL_HANDLE);return VK_ERROR_FEATURE_NOT_PRESENT;}
    auto r=vkCreateComputePipelines(d,c,n,i,a,o);record("compute n=%u result=%d",n,r);return r;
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
static PFN_vkVoidFunction redirect(const char *name,PFN_vkVoidFunction real){
    if(!real)return nullptr;
#define WRAP(x) if(!strcmp(name,#x))return (PFN_vkVoidFunction)trace_##x
    WRAP(vkGetInstanceProcAddr);WRAP(vkGetDeviceProcAddr);WRAP(vkCreateInstance);
    WRAP(vkEnumerateDeviceExtensionProperties);WRAP(vkGetPhysicalDeviceFeatures);
    WRAP(vkGetPhysicalDeviceProperties);WRAP(vkGetPhysicalDeviceProperties2);
    WRAP(vkGetPhysicalDeviceFormatProperties2);WRAP(vkGetPhysicalDeviceFeatures2);
    WRAP(vkCreateDevice);WRAP(vkCreateShaderModule);WRAP(vkCreateGraphicsPipelines);
    WRAP(vkCreateComputePipelines);WRAP(vkCreateRayTracingPipelinesKHR);
    WRAP(vkQueuePresentKHR);WRAP(vkCreateSwapchainKHR);
    WRAP(vkGetDeferredOperationResultKHR);
#undef WRAP
    return real;
}
PFN_vkVoidFunction trace_vkGetInstanceProcAddr(VkInstance i,const char *n){
    auto fn=vkGetInstanceProcAddr(i,n); record("GIPA %s available=%d",n,!!fn);return redirect(n,fn);
}
PFN_vkVoidFunction trace_vkGetDeviceProcAddr(VkDevice d,const char *n){
    auto fn=vkGetDeviceProcAddr(d,n);record("GDPA %s available=%d",n,!!fn);return redirect(n,fn);
}
}
