// The pipeline cache on disk, with a fake driver. No game or GPU required. Run in an empty folder:
// g++ -std=c++17 -static -O1 -Ibuild/Vulkan-Headers-1.4.312/include tests/pipeline_cache.cpp -o build/pipeline-cache-test.exe
#include <windows.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#undef NDEBUG
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <thread>
#include <vector>
static const VkDevice first=(VkDevice)1,second=(VkDevice)2;
static std::atomic<bool> block{false},inside{false},destroyed{false};
static std::vector<char> loaded;
static const VkPipelineCacheHeaderVersionOne sample{sizeof(VkPipelineCacheHeaderVersionOne),VK_PIPELINE_CACHE_HEADER_VERSION_ONE,0x1002,0x67df,{1,2,3}};
static bool capture(){return true;}
static void record(const char*,...){}
static VkResult vkCreatePipelineCache(VkDevice d,const VkPipelineCacheCreateInfo* info,const VkAllocationCallbacks*,VkPipelineCache* out){
    auto p=(const char*)info->pInitialData;
    loaded.clear();if(p)loaded.assign(p,p+info->initialDataSize);
    *out=(VkPipelineCache)(size_t(d)+10);
    return VK_SUCCESS;
}
static VkResult vkGetPipelineCacheData(VkDevice,VkPipelineCache,size_t* size,void* data){
    assert(!destroyed);
    if(data){
        inside=true;
        while(block)Sleep(1);
        memcpy(data,&sample,sizeof(sample));
        assert(!destroyed);
    }
    *size=sizeof(sample);
    return VK_SUCCESS;
}
static void vkDestroyPipelineCache(VkDevice,VkPipelineCache,const VkAllocationCallbacks*){destroyed=true;}
#include "../src/pipecache.hpp"
int main(){
    wchar_t here[MAX_PATH]{};
    GetCurrentDirectoryW(MAX_PATH,here);
    SetEnvironmentVariableW(L"LOCALAPPDATA",here);
    CreateDirectoryW(L"DoomPascalAlpha1",nullptr);
    DeleteFileW(L"DoomPascalAlpha1\\polaris-lab3-cache.bin");
    VkPhysicalDeviceProperties props{};
    props.vendorID=sample.vendorID;props.deviceID=sample.deviceID;
    memcpy(props.pipelineCacheUUID,sample.pipelineCacheUUID,VK_UUID_SIZE);
    pipecache::configure(first,props);
    pipecache::configure(second,props);
    const auto own=(VkPipelineCache)5;
    assert(pipecache::use(first,own)==own);
    const auto cache=pipecache::use(first,VK_NULL_HANDLE);
    assert(cache && loaded.empty() && pipecache::use(first,VK_NULL_HANDLE)==cache);
    // Hold a save in the driver: new pipelines go on, destroying the device waits.
    block=true;
    pipecache::state().savedAt=GetTickCount64()-30000;
    pipecache::tick();
    while(!inside)Sleep(1);
    std::atomic<bool> used{false},released{false};
    std::thread pipelines([&]{
        assert(pipecache::use(first,VK_NULL_HANDLE)==cache);
        used=true;
    });
    for(int i=0;i<2000 && !used;i++)Sleep(1);
    assert(used);
    pipelines.join();
    std::thread device([&]{pipecache::release(first);released=true;});
    Sleep(200);
    assert(!released && !destroyed);
    block=false;
    device.join();
    assert(released && destroyed);
    while(pipecache::state().saving)Sleep(1);
    destroyed=false;
    // The next start gets what was saved, and no partial file stays behind.
    assert(pipecache::use(second,VK_NULL_HANDLE));
    assert(loaded.size()==sizeof(sample) && !memcmp(loaded.data(),&sample,sizeof(sample)));
    assert(GetFileAttributesW(L"DoomPascalAlpha1\\polaris-lab3-cache.bin.part")==INVALID_FILE_ATTRIBUTES);
    pipecache::release(second);
    destroyed=false;
    props.pipelineCacheUUID[0]++;
    pipecache::configure(first,props);
    assert(pipecache::use(first,VK_NULL_HANDLE) && loaded.empty());
    pipecache::release(first);
    puts("PASS incompatible driver cache ignored");
    puts("PASS pipeline creation during a save, device destruction after it, saved data loaded again");
}
