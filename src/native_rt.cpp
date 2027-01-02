#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <atomic>
#include <cstring>
#include "compat.hpp"
#include "native_rt.hpp"

static bool capture(){
    static const bool game=[]{
        wchar_t path[MAX_PATH]{};
        auto n=GetModuleFileNameW(nullptr,path,MAX_PATH);
        auto name=n && n<MAX_PATH?wcsrchr(path,L'\\'):nullptr;
        return name && !_wcsicmp(name+1,L"DOOMTheDarkAges.exe");
    }();
    return game;
}
#define DOOM_COUNTERS_ONLY
#include "rtstats.hpp"
#include "lab_memory.hpp"
#define DP_NATIVE

// At most one matched VkDevice. Other devices and the launcher pass through.
static std::atomic<VkDevice> selected{};
extern "C" {
VKAPI_ATTR VkResult VKAPI_CALL trace_vkCreateDevice(VkPhysicalDevice gpu,const VkDeviceCreateInfo* info,
    const VkAllocationCallbacks* alloc,VkDevice* out){
    if(capture())rtstats::counters();
    auto r=vkCreateDevice(gpu,info,alloc,out);
    if(r==VK_SUCCESS && capture() && rtstats::counters()){
        auto c=compat::inspect(gpu,vkGetPhysicalDeviceProperties,vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2);
        auto pos=rtstats::counters()+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords;
        InterlockedExchange64(pos,GetCurrentProcessId());
        if(rtstats::option(rtstats::diagnostics))lab_memory::start(gpu,c.props);
        if(c.native()){
            VkDevice empty{};
            selected.compare_exchange_strong(empty,*out);
        }
    }
    return r;
}
VKAPI_ATTR void VKAPI_CALL trace_vkDestroyDevice(VkDevice device,const VkAllocationCallbacks* a){
    VkDevice old=device;
    selected.compare_exchange_strong(old,VK_NULL_HANDLE);
    vkDestroyDevice(device,a);
}
VKAPI_ATTR VkResult VKAPI_CALL trace_vkCreateShaderModule(VkDevice device,const VkShaderModuleCreateInfo* info,
    const VkAllocationCallbacks* a,VkShaderModule* out){
    if(!capture() || device!=selected.load())return vkCreateShaderModule(device,info,a,out);
    auto data=rtstats::counters();
    rtstats::add(rtstats::other);
    if(!data || data[rtstats::count+3]!=8 || !info || info->pNext || info->flags)
        return vkCreateShaderModule(device,info,a,out);
    std::vector<uint32_t> words;
    native_rt::Result edit;
    try{edit=native_rt::reduce(info->pCode,info->codeSize,words);}
    catch(...){edit={0,true};}
    if(edit.skipped)rtstats::add(rtstats::rayFallback);
    if(!edit.sites)return vkCreateShaderModule(device,info,a,out);
    auto changed=*info;
    changed.pCode=words.data();
    auto result=vkCreateShaderModule(device,&changed,a,out);
    if(result==VK_SUCCESS){
        rtstats::add(rtstats::rayModules);
        rtstats::add(rtstats::raySites,edit.sites);
    }else if(result==VK_ERROR_INVALID_SHADER_NV){
        rtstats::add(rtstats::rayFallback);
        return vkCreateShaderModule(device,info,a,out);
    }
    return result;
}
VKAPI_ATTR VkResult VKAPI_CALL trace_vkQueuePresentKHR(VkQueue q,const VkPresentInfoKHR* i){
    auto r=vkQueuePresentKHR(q,i);
    if(rtstats::option(rtstats::diagnostics))lab_memory::sample();
    rtstats::add(rtstats::present);
    if(r!=VK_SUCCESS && r!=VK_SUBOPTIMAL_KHR)rtstats::add(rtstats::errors);
    return r;
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL trace_vkGetInstanceProcAddr(VkInstance,const char*);
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL trace_vkGetDeviceProcAddr(VkDevice,const char*);
}
#include "startup_trace.hpp"
extern "C" {
static PFN_vkVoidFunction redirect(const char* name,PFN_vkVoidFunction real){
    if(!real || !capture())return real;
    if(rtstats::option(rtstats::diagnostics))if(auto fn=startupRoute(name))return fn;
#define WRAP(f) if(!strcmp(name,#f))return reinterpret_cast<PFN_vkVoidFunction>(trace_##f)
    WRAP(vkGetInstanceProcAddr);WRAP(vkGetDeviceProcAddr);WRAP(vkCreateDevice);
    WRAP(vkDestroyDevice);WRAP(vkCreateShaderModule);WRAP(vkQueuePresentKHR);
#undef WRAP
    return real;
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL trace_vkGetInstanceProcAddr(VkInstance i,const char* n){
    if(capture())rtstats::counters();
    return redirect(n,freeze::Alias<false>::route(n,vkGetInstanceProcAddr(i,n)));
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL trace_vkGetDeviceProcAddr(VkDevice d,const char* n){
    return redirect(n,freeze::Alias<true>::route(n,vkGetDeviceProcAddr(d,n)));
}
}
