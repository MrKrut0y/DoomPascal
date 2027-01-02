// A pipeline cache the mod keeps on disk on the game's behalf. The game passes none for
// its graphics pipelines. Used only where the game passed VK_NULL_HANDLE.
// Delete %LOCALAPPDATA%\DoomPascalAlpha1\polaris-lab3-cache.bin to start over.
#pragma once
#include <io.h>
#include <map>
#include <mutex>
#include <string>

namespace pipecache {

struct State {
    // disk is taken before lock, never the other way round. It covers saving and keeps
    // a cache alive meanwhile. lock only covers the fields, so pipelines never wait for the disk.
    std::mutex disk,lock;
    std::map<VkDevice,VkPipelineCache> caches;
    std::map<VkDevice,VkPipelineCacheHeaderVersionOne> identities;
    std::atomic<size_t> savedSize{0};
    ULONGLONG savedAt=0;
    std::atomic<bool> saving{false};
};
inline State &state(){static State *s=new State;return *s;} // never destroyed: threads may outlive exit

inline std::wstring file(){
    wchar_t root[MAX_PATH]{};
    DWORD n=GetEnvironmentVariableW(L"LOCALAPPDATA",root,MAX_PATH);
    if(!n || n>=MAX_PATH)return L"";
    return std::wstring(root)+L"\\DoomPascalAlpha1\\polaris-lab3-cache.bin";
}
// Compare with the real device properties, not the vendor ID exposed to the game.
inline void configure(VkDevice d,const VkPhysicalDeviceProperties& properties){
    State& s=state();
    std::lock_guard<std::mutex> hold(s.lock);
    auto& h=s.identities[d];
    h.headerSize=sizeof(h);
    h.headerVersion=VK_PIPELINE_CACHE_HEADER_VERSION_ONE;
    h.vendorID=properties.vendorID;
    h.deviceID=properties.deviceID;
    memcpy(h.pipelineCacheUUID,properties.pipelineCacheUUID,VK_UUID_SIZE);
}
inline bool compatible(const VkPipelineCacheHeaderVersionOne &expected,const std::vector<char>& data){
    return data.size()>=sizeof(expected) && !memcmp(data.data(),&expected,sizeof(expected));
}
inline std::vector<char> read(){
    std::vector<char> data;
    FILE *f=_wfopen(file().c_str(),L"rb");
    if(!f)return data;
    fseek(f,0,SEEK_END);long n=ftell(f);fseek(f,0,SEEK_SET);
    try{
        if(n>0 && n<(512<<20)){data.resize(size_t(n));if(fread(data.data(),1,data.size(),f)!=data.size())data.clear();}
    }catch(const std::bad_alloc&){data.clear();}
    fclose(f);
    return data;
}
inline VkPipelineCache use(VkDevice d,VkPipelineCache game){
    if(game!=VK_NULL_HANDLE || !capture())return game;
    State &s=state();
    std::lock_guard<std::mutex> hold(s.lock);
    auto found=s.caches.find(d);
    if(found!=s.caches.end())return found->second;
    auto device=s.identities.find(d);
    auto data=device!=s.identities.end()?read():std::vector<char>{};
    if(!data.empty() && !compatible(device->second,data))data.clear();
    VkPipelineCacheCreateInfo info{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
    info.initialDataSize=data.size();info.pInitialData=data.empty()?nullptr:data.data();
    VkPipelineCache cache=VK_NULL_HANDLE;
    VkResult r=vkCreatePipelineCache(d,&info,nullptr,&cache);
    if(r!=VK_SUCCESS && info.initialDataSize){
        data.clear(); info.initialDataSize=0; info.pInitialData=nullptr;
        r=vkCreatePipelineCache(d,&info,nullptr,&cache);
    }
    if(r!=VK_SUCCESS){cache=VK_NULL_HANDLE;data.clear();}
#ifdef AMD_RASTER
    if(auto p=rtstats::counters())InterlockedExchange64(p+rtstats::labOffset+rtstats::cacheReadBytes,data.size());
#endif
    s.caches[d]=cache;
    s.savedSize=data.size();s.savedAt=GetTickCount64();
    record("pipecache open loaded=%zu result=%d",data.size(),int(r));
    return cache;
}
// The caller holds disk.
inline void write(VkDevice d,VkPipelineCache cache)try{
    State &s=state();
    size_t size=0;
    if(vkGetPipelineCacheData(d,cache,&size,nullptr)!=VK_SUCCESS || !size || size>=(512u<<20) || size==s.savedSize)return;
    std::vector<char> data(size);
    VkResult r=vkGetPipelineCacheData(d,cache,&size,data.data());
    if(r!=VK_SUCCESS || !size || size>data.size())return;
    if(file().empty())return;
    const std::wstring path=file(),part=path+L".part";
    FILE *f=_wfopen(part.c_str(),L"wb");
    if(!f)return;
    bool ok=fwrite(data.data(),1,size,f)==size && fflush(f)==0 && _commit(_fileno(f))==0;
    ok=fclose(f)==0 && ok;
    if(ok && MoveFileExW(part.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING)){
        s.savedSize=size;
#ifdef AMD_RASTER
        if(auto p=rtstats::counters())InterlockedExchange64(p+rtstats::labOffset+rtstats::cacheWriteBytes,size);
#endif
        record("pipecache saved bytes=%zu",size);
    }
}catch(const std::bad_alloc&){}
// Called on present. The game is often killed rather than closed, so save as it runs,
// on a thread of its own to keep the frame from waiting for the disk.
inline void tick(){
    if(!capture())return;
    State &s=state();
    std::unique_lock<std::mutex> hold(s.lock,std::try_to_lock);
    if(!hold || s.caches.empty() || GetTickCount64()-s.savedAt<30000)return;
    s.savedAt=GetTickCount64();
    if(s.saving.exchange(true))return;
    HANDLE thread=CreateThread(nullptr,0,[](void*)->DWORD{
        State &s=state();
        {
            std::lock_guard<std::mutex> saving(s.disk);
            std::map<VkDevice,VkPipelineCache> caches;
            try{std::lock_guard<std::mutex> hold(s.lock);caches=s.caches;}catch(const std::bad_alloc&){s.saving=false;return 0;}
            for(auto &entry:caches)if(entry.second)write(entry.first,entry.second);
        }
        s.saving=false;
        return 0;
    },nullptr,0,nullptr);
    if(thread)CloseHandle(thread);else s.saving=false;
}
inline void release(VkDevice d){
    State &s=state();
    std::lock_guard<std::mutex> saving(s.disk); // waits for a save of this cache
    VkPipelineCache cache=VK_NULL_HANDLE;
    {
        std::lock_guard<std::mutex> hold(s.lock);
        s.identities.erase(d);
        auto found=s.caches.find(d);
        if(found==s.caches.end())return;
        cache=found->second;
        s.caches.erase(found);
    }
    if(cache){write(d,cache);vkDestroyPipelineCache(d,cache,nullptr);}
}
}
