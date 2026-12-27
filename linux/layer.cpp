// Explicit Vulkan layer for Linux/Proton. No library injection, global settings or game file edits.
#define VK_NO_PROTOTYPES
#include <vulkan/vk_layer.h>
#include "../src/compat.hpp"
#include "../src/native_rt.hpp"
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <atomic>
#include <mutex>
#include <map>
#include <string>
#include <memory>
#include <cstddef>
#include <strings.h>
namespace dp {
enum Mode {pass, pascal, native, baseline, off};
struct Instance {
    VkInstance handle;
    PFN_vkGetInstanceProcAddr get;
    PFN_GetPhysicalDeviceProcAddr phys;
    PFN_vkGetPhysicalDeviceProperties properties;
    PFN_vkEnumerateDeviceExtensionProperties extensions;
    PFN_vkGetPhysicalDeviceFeatures2 features;
    int role;
};
struct Device {
    PFN_vkGetDeviceProcAddr get;
    PFN_vkCreateShaderModule shader;
    Mode mode;
    VkDevice handle;
};
std::mutex lock;
std::map<void*,Instance> instances;
std::map<void*,Device> devices;
std::atomic<unsigned> seen{},edited{},failed{};
void *key(void *handle){return *reinterpret_cast<void**>(handle);}
template<class T> T lookup(std::map<void*,T>& map,void *handle){
    std::lock_guard<std::mutex> g(lock);
    auto it=map.find(key(handle));
    return it==map.end()?T{}:it->second;
}
}
#include "off.hpp"
namespace dp {
const char *env(const char *name){auto p=getenv(name);return p?p:"";}
bool nativeOff(){return !strcmp(env("DOOMPASCAL_PROFILE"),"rt_off_native");}
bool offRequested(){return nativeOff() || !strcmp(env("DOOMPASCAL_PROFILE"),"rt_off");}
int identify(const char *text){
    if(!text)return 0;
    auto sep=strrchr(text,'\\');if(sep)text=sep+1;
    sep=strrchr(text,'/');if(sep)text=sep+1;
    if(!strcasecmp(text,"DOOMTheDarkAges.exe")||!strcasecmp(text,"DOOMTheDarkAges")||!strcasecmp(text,"DOOM: The Dark Ages"))return 1;
    if(!strcasecmp(text,"idTechLauncher.exe")||!strcasecmp(text,"idTechLauncher"))return 2;
    return 0;
}
int role(const VkInstanceCreateInfo* info){
    if(info->pApplicationInfo && info->pApplicationInfo->pApplicationName &&
       !strcmp(info->pApplicationInfo->pApplicationName,"DoomPascal-probe") &&
       offRequested())return 1;
    int r=info->pApplicationInfo?identify(info->pApplicationInfo->pApplicationName):0;
    if(!r){
        FILE *f=fopen("/proc/self/cmdline","rb");
        if(f){
            char cmd[4096]{};
            auto len=fread(cmd,1,sizeof(cmd)-1,f);
            fclose(f);
            // Match argv[0] or the executable argument of Wine, never arbitrary Steam arguments.
            r=identify(cmd);
            auto off=strlen(cmd)+1;
            if(!r && off<len && strcasestr(cmd,"wine"))r=identify(cmd+off);
        }
    }
    return r;
}
Mode select(const Instance& i,VkPhysicalDevice gpu){
    if(!i.role || !i.properties || !i.features || !i.extensions)return pass;
    auto c=compat::inspect(gpu,i.properties,i.extensions,i.features);
    char pci[32];snprintf(pci,sizeof(pci),"%04x:%04x",c.props.vendorID,c.props.deviceID);
    if(strcmp(pci,env("DOOMPASCAL_PCI")))return pass;
    auto mode=env("DOOMPASCAL_PROFILE");
#ifdef DP_FIXTURE
    if(c.props.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU){
        if(!strcmp(mode,"pascal"))return pascal;
        if(!strcmp(mode,"rt_off"))return off;
        if(!strcmp(mode,"native_rt"))return native;
        if(!strcmp(mode,"baseline"))return baseline;
    }
#endif
    if(c.nativeOff() && nativeOff())return off;
    if((c.raster() || c.pascalOff()) && !strcmp(mode,"rt_off"))return off;
    if(c.eligible() && !strcmp(mode,"pascal"))return pascal;
    if(i.role==1 && c.native()){
        if(!strcmp(mode,"native_rt"))return native;
        if(!strcmp(mode,"baseline"))return baseline;
    }
    return pass;
}
template<class T> T *chain(const void *p,VkStructureType tag){
    for(auto n=(const VkBaseInStructure*)p;n;n=n->pNext){
        if(n->sType==tag && ((T*)n)->function==VK_LAYER_LINK_INFO)return (T*)n;
    }
    return nullptr;
}
VkResult createInstance(const VkInstanceCreateInfo* info,const VkAllocationCallbacks *a,VkInstance *out){
    auto node=chain<VkLayerInstanceCreateInfo>(info->pNext,VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO);
    if(!node || !node->u.pLayerInfo)return VK_ERROR_INITIALIZATION_FAILED;
    auto link=node->u.pLayerInfo;
    auto get=link->pfnNextGetInstanceProcAddr;
    auto phys=link->pfnNextGetPhysicalDeviceProcAddr;
    auto fn=(PFN_vkCreateInstance)get(nullptr,"vkCreateInstance");
    if(!fn)return VK_ERROR_INITIALIZATION_FAILED;
    node->u.pLayerInfo=link->pNext;
    auto r=fn(info,a,out);
    if(r!=VK_SUCCESS)return r;
    auto i=*out;
    auto f=(PFN_vkGetPhysicalDeviceFeatures2)get(i,"vkGetPhysicalDeviceFeatures2");
    if(!f)f=(PFN_vkGetPhysicalDeviceFeatures2)get(i,"vkGetPhysicalDeviceFeatures2KHR");
    Instance state{i,get,phys,(PFN_vkGetPhysicalDeviceProperties)get(i,"vkGetPhysicalDeviceProperties"),
        (PFN_vkEnumerateDeviceExtensionProperties)get(i,"vkEnumerateDeviceExtensionProperties"),f,role(info)};
    try{
        std::lock_guard<std::mutex> g(lock);
        instances[key(i)]=state;
    }catch(...){((PFN_vkDestroyInstance)get(i,"vkDestroyInstance"))(i,a);*out=nullptr;return VK_ERROR_OUT_OF_HOST_MEMORY;}
    if(state.role)fprintf(stderr,"DoomPascal: Vulkan layer loaded (role=%d)\n",state.role);
    return VK_SUCCESS;
}
void destroyInstance(VkInstance i,const VkAllocationCallbacks *a){
    if(!i)return;
    auto ctx=lookup(instances,i);
    if(!ctx.get)return;
    auto fn=(PFN_vkDestroyInstance)ctx.get(i,"vkDestroyInstance");
    {std::lock_guard<std::mutex> g(lock);instances.erase(key(i));}
    fn(i,a);
}
VkResult extensions(VkPhysicalDevice gpu,const char* layer,uint32_t* count,VkExtensionProperties* out)try{
    auto ctx=lookup(instances,gpu);
    if(!ctx.extensions)return VK_ERROR_INITIALIZATION_FAILED;
    auto mode=select(ctx,gpu);
    if(layer || (mode!=pascal && mode!=off))return ctx.extensions(gpu,layer,count,out);
    uint32_t n=0;
    auto r=ctx.extensions(gpu,nullptr,&n,nullptr);if(r!=VK_SUCCESS)return r;
    std::vector<VkExtensionProperties> list(size_t(n)+6);
    r=ctx.extensions(gpu,nullptr,&n,list.data());if(r!=VK_SUCCESS)return r;
    for(auto name:{"VK_KHR_ray_query","VK_NV_mesh_shader","VK_KHR_ray_tracing_pipeline","VK_KHR_acceleration_structure","VK_KHR_deferred_host_operations","VK_KHR_pipeline_library"}){
        if(mode==pascal && strcmp(name,"VK_KHR_ray_query") && strcmp(name,"VK_NV_mesh_shader"))continue;
        if(((mode==pascal && ctx.role!=2) || nativeOff()) && !strcmp(name,"VK_NV_mesh_shader"))continue;
        bool has=false;
        for(uint32_t k=0;k<n;k++)if(!strcmp(name,list[k].extensionName))has=true;
        if(!has){strcpy(list[n].extensionName,name);list[n++].specVersion=!strcmp(name,"VK_KHR_acceleration_structure")?13:1;}
    }
    if(!out){*count=n;return VK_SUCCESS;}
    *count=std::min(n,*count);std::copy_n(list.data(),*count,out);
    return *count<n?VK_INCOMPLETE:VK_SUCCESS;
}catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
void properties2(VkPhysicalDevice gpu,VkPhysicalDeviceProperties2* out){
    auto ctx=lookup(instances,gpu);
    auto fn=(PFN_vkGetPhysicalDeviceProperties2)ctx.get(ctx.handle,"vkGetPhysicalDeviceProperties2");
    if(!fn)fn=(PFN_vkGetPhysicalDeviceProperties2)ctx.get(ctx.handle,"vkGetPhysicalDeviceProperties2KHR");
    if(fn)fn(gpu,out);
    if(select(ctx,gpu)==off)lab::features(out->pNext);
}
void features(VkPhysicalDevice gpu,VkPhysicalDeviceFeatures2* out){
    auto ctx=lookup(instances,gpu);
    if(!ctx.features)return;
    ctx.features(gpu,out);
    auto mode=select(ctx,gpu);
    if(mode==off)lab::features(out->pNext);
    if(mode!=pascal && mode!=off)return;
    for(auto n=(VkBaseOutStructure*)out->pNext;n;n=n->pNext){
        if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES)
            ((VkPhysicalDeviceVulkan12Features*)n)->shaderFloat16=VK_TRUE;
        if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES)
            ((VkPhysicalDeviceShaderFloat16Int8Features*)n)->shaderFloat16=VK_TRUE;
        if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR)
            ((VkPhysicalDeviceRayQueryFeaturesKHR*)n)->rayQuery=VK_TRUE;
    }
}
// Preserve the caller's chain. Unknown suffixes are forwarded untouched.
size_t bytes(VkStructureType t){
    switch(t){
    case VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO:return sizeof(VkLayerDeviceCreateInfo);
#include "features.inc"
    default:return 0;
    }
}
struct Plan{
    std::vector<const char*> names;
    std::vector<std::unique_ptr<std::max_align_t[]>> blocks;
    bool apply(VkDeviceCreateInfo& c,bool raster){
        auto omit=[raster](VkStructureType tag){
            if(tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR)return true;
            return raster && (tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR ||
                tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR ||
                tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_MAINTENANCE_1_FEATURES_KHR ||
                tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_POSITION_FETCH_FEATURES_KHR ||
                tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_FEATURES_EXT ||
                tag==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_INVOCATION_REORDER_FEATURES_NV);
        };
        for(unsigned j=0;j<c.enabledExtensionCount;j++){
            auto s=c.ppEnabledExtensionNames[j];
            if(!strcmp(s,"VK_KHR_ray_query") || (raster && lab::drop(s,nativeOff())))continue;
            if(!nativeOff() && !strcmp(s,"VK_NV_mesh_shader"))return false;
            names.push_back(s);
        }
        c.ppEnabledExtensionNames=names.data();c.enabledExtensionCount=names.size();
        auto first=(const VkBaseInStructure*)c.pNext;
        const VkBaseInStructure* last=nullptr;
        for(auto n=first;n;n=n->pNext){
            if(n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES ||
               n->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES ||
               omit(n->sType))last=n;
        }
        if(!last)return true;
        const VkBaseInStructure *head=nullptr;
        auto tail=&head;
        for(auto n=first;n!=last->pNext;n=n->pNext){
            if(omit(n->sType))continue;
            size_t len=bytes(n->sType);
            if(!len){fprintf(stderr,"DoomPascal: unknown Vulkan feature prefix %u\n",unsigned(n->sType));return false;}
            blocks.emplace_back(new std::max_align_t[(len+sizeof(std::max_align_t)-1)/sizeof(std::max_align_t)]);
            auto p=(VkBaseInStructure*)memcpy(blocks.back().get(),n,len);
            if(!nativeOff() && p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES)
                ((VkPhysicalDeviceVulkan12Features*)p)->shaderFloat16=VK_FALSE;
            if(!nativeOff() && p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES)
                ((VkPhysicalDeviceShaderFloat16Int8Features*)p)->shaderFloat16=VK_FALSE;
            *tail=p;tail=&p->pNext;
        }
        *tail=last->pNext;c.pNext=head;
        return true;
    }
};
VkResult createDevice(VkPhysicalDevice gpu,const VkDeviceCreateInfo *info,const VkAllocationCallbacks *a,VkDevice* out)try{
    auto ctx=lookup(instances,gpu);
    auto node=chain<VkLayerDeviceCreateInfo>(info->pNext,VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO);
    if(!ctx.get || !node || !node->u.pLayerInfo)return VK_ERROR_INITIALIZATION_FAILED;
    auto link=node->u.pLayerInfo;
    auto fn=(PFN_vkCreateDevice)link->pfnNextGetInstanceProcAddr(ctx.handle,"vkCreateDevice");
    auto get=link->pfnNextGetDeviceProcAddr;
    if(!fn || !get)return VK_ERROR_INITIALIZATION_FAILED;
    auto mode=select(ctx,gpu);
    if(ctx.role==1 && nativeOff() && mode!=off)return VK_ERROR_FEATURE_NOT_PRESENT;
    node->u.pLayerInfo=link->pNext;
    auto copy=*info;Plan plan;
    if((mode==pascal || mode==off) && !plan.apply(copy,mode==off))return VK_ERROR_FEATURE_NOT_PRESENT;
    auto r=fn(gpu,&copy,a,out);
    if(r!=VK_SUCCESS)return r;
    auto shader=(PFN_vkCreateShaderModule)get(*out,"vkCreateShaderModule");
    try{
        std::lock_guard<std::mutex> g(lock);
        devices[key(*out)]={get,shader,mode,*out};
    }catch(...){((PFN_vkDestroyDevice)get(*out,"vkDestroyDevice"))(*out,a);*out=nullptr;return VK_ERROR_OUT_OF_HOST_MEMORY;}
    if(ctx.role)fprintf(stderr,"DoomPascal: device mode=%d (0=pass 1=Pascal 2=RT 3=baseline 4=RT-Off)\n",int(mode));
    return VK_SUCCESS;
}catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
void destroyDevice(VkDevice d,const VkAllocationCallbacks *a){
    if(!d)return;
    auto ctx=lookup(devices,d);
    if(!ctx.get)return;
    auto fn=(PFN_vkDestroyDevice)ctx.get(d,"vkDestroyDevice");
    {std::lock_guard<std::mutex> g(lock);devices.erase(key(d));}
    if(ctx.mode!=pass)fprintf(stderr,"DoomPascal: modules=%u modified=%u failed=%u\n",seen.load(),edited.load(),failed.load());
    if(ctx.mode==off)fprintf(stderr,"DoomPascal: RT Off stages=%llu traces=%llu BLAS=%llu TLAS=%llu\n",
        rtstats::totals[rtstats::rayModules].load(),rtstats::totals[rtstats::trace].load(),
        rtstats::totals[rtstats::blas].load(),rtstats::totals[rtstats::tlas].load());
    fn(d,a);
}

bool needsConversion(const VkShaderModuleCreateInfo& info,bool raster){
    const auto w=info.pCode;
    if(!w||info.codeSize<20 || info.codeSize%4 || w[0]!=0x07230203)return false;
    for(size_t j=5;j<info.codeSize/4;){
        unsigned n=w[j]>>16,op=w[j]&65535;
        if(!n || n>info.codeSize/4-j || op==14)return false;
        if(op==17 && n==2 && ((w[j+1]==9 && !nativeOff()) || w[j+1]==4472 || (raster && w[j+1]==4479)))return true;
        j+=n;
    }
    return false;
}
struct Socket {
    int fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
    ~Socket(){if(fd>=0)close(fd);}
    bool transfer(const void* buf,size_t left,bool writing){
        auto p=(char*)buf;
        while(left){
            auto n=writing?send(fd,p,left,MSG_NOSIGNAL):recv(fd,p,left,0);
            if(n<0 && errno==EINTR)continue;
            if(n<=0)return false;
            left-=size_t(n);p+=n;
        }
        return true;
    }
};
bool convert(const VkShaderModuleCreateInfo& info,std::vector<uint32_t>& out){
    auto path=env("DOOMPASCAL_WORKER");
    sockaddr_un address{};address.sun_family=AF_UNIX;
    if(!*path || strlen(path)>=sizeof(address.sun_path) || info.codeSize>4194304)return false;
    strcpy(address.sun_path,path);
    Socket s;
    timeval tv{50,0};
    if(s.fd<0 || setsockopt(s.fd,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof(tv)) ||
       setsockopt(s.fd,SOL_SOCKET,SO_SNDTIMEO,&tv,sizeof(tv)) ||
       connect(s.fd,(sockaddr*)&address,sizeof(address)))return false;
    uint32_t size=info.codeSize;
    if(!s.transfer(&size,4,true) || !s.transfer(info.pCode,size,true) || !s.transfer(&size,4,false) ||
       size<20 || size%4 || size>4194304)return false;
    out.resize(size/4);
    return s.transfer(out.data(),size,false) && out[0]==0x07230203;
}
VkResult shader(VkDevice d,const VkShaderModuleCreateInfo *info,const VkAllocationCallbacks *a,VkShaderModule* out)try{
    auto ctx=lookup(devices,d);
    if(!ctx.shader)return VK_ERROR_INITIALIZATION_FAILED;
    if(ctx.mode==pass || !info || (ctx.mode!=off && (info->flags || info->pNext)))return ctx.shader(d,info,a,out);
    ++seen;
    std::vector<uint32_t> words;
    if(ctx.mode==off && lab::rayStage(info)){
        rtstats::add(rtstats::rayModules);
        words.assign(std::begin(lab::inert),std::end(lab::inert));
    }else if((ctx.mode==pascal || ctx.mode==off) && needsConversion(*info,ctx.mode==off)){
        if(!convert(*info,words)){++failed;*out=VK_NULL_HANDLE;return VK_ERROR_FEATURE_NOT_PRESENT;}
    }else if(ctx.mode==native){
        auto edit=native_rt::reduce(info->pCode,info->codeSize,words);
        if(!edit.sites)return ctx.shader(d,info,a,out);
    }else return ctx.shader(d,info,a,out);
    auto copy=*info;copy.pCode=words.data();copy.codeSize=4*words.size();
    auto r=ctx.shader(d,&copy,a,out);
    if(r==VK_SUCCESS)++edited;
    else{
        ++failed;
        if(ctx.mode==native && r==VK_ERROR_INVALID_SHADER_NV)return ctx.shader(d,info,a,out);
    }
    return r;
}catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
PFN_vkVoidFunction gipa(VkInstance,const char*);
PFN_vkVoidFunction gdpa(VkDevice,const char*);
#define ENTRY(sym,handler) if(!strcmp(name,#sym)){PFN_##sym typed=handler;return (PFN_vkVoidFunction)typed;}
PFN_vkVoidFunction deviceProc(const char *name){
    ENTRY(vkGetDeviceProcAddr,gdpa)
    ENTRY(vkDestroyDevice,destroyDevice)
    ENTRY(vkCreateShaderModule,shader)
    return nullptr;
}
PFN_vkVoidFunction gdpa(VkDevice d,const char *name){
    if(auto p=deviceProc(name))return p;
    if(!d)return nullptr;
    auto ctx=lookup(devices,d);
    if(ctx.mode==off)if(auto p=amdRoute(name))return p;
    return ctx.get?ctx.get(d,name):nullptr;
}
PFN_vkVoidFunction physicalProc(const char* name){
    ENTRY(vkGetPhysicalDeviceProperties2,properties2)
    ENTRY(vkGetPhysicalDeviceProperties2KHR,properties2)
    ENTRY(vkGetPhysicalDeviceFeatures2,features)
    ENTRY(vkGetPhysicalDeviceFeatures2KHR,features)
    ENTRY(vkEnumerateDeviceExtensionProperties,extensions)
    return nullptr;
}
PFN_vkVoidFunction phys(VkInstance i,const char* name){
    if(!i)return nullptr;
    auto ctx=lookup(instances,i);
    auto p=ctx.phys?ctx.phys(i,name):nullptr;
    if(p)if(auto v=physicalProc(name))return v;
    return p;
}
PFN_vkVoidFunction gipa(VkInstance i,const char *name){
    ENTRY(vkGetInstanceProcAddr,gipa)
    ENTRY(vkCreateInstance,createInstance)
    if(!i)return nullptr;
    ENTRY(vkDestroyInstance,destroyInstance)
    ENTRY(vkCreateDevice,createDevice)
    if(auto p=deviceProc(name))return p;
    auto ctx=lookup(instances,i);
    if(ctx.role && offRequested())if(auto v=amdRoute(name))return v;
    auto p=ctx.get?ctx.get(i,name):nullptr;
    if(p)if(auto v=physicalProc(name))return v;
    return p;
}
}
extern "C" __attribute__((visibility("default"))) VkResult vkNegotiateLoaderLayerInterfaceVersion(VkNegotiateLayerInterface *v){
    if(!v||v->loaderLayerInterfaceVersion<2)return VK_ERROR_INITIALIZATION_FAILED;
    v->loaderLayerInterfaceVersion=2;
    v->pfnGetInstanceProcAddr=dp::gipa;
    v->pfnGetDeviceProcAddr=dp::gdpa;
    v->pfnGetPhysicalDeviceProcAddr=dp::phys;
    return VK_SUCCESS;
}
