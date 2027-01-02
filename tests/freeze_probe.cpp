#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <atomic>
#include <cassert>
#include <cstring>
#include <thread>
#include <vector>
#define DOOM_COUNTERS_ONLY
static bool capture(){return true;}
#include "../src/rtstats.hpp"
#include "../src/freeze.hpp"
static VkResult VKAPI_CALL fake(VkQueue,uint32_t,const VkSubmitInfo2*,VkFence){return VK_ERROR_DEVICE_LOST;}
int main(){
    using namespace freeze;
    assert(rtstats::counters());
    auto pos=rtstats::counters()+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords;
    InterlockedExchange64(pos,GetCurrentProcessId());
    for(unsigned i=0;i<20000;i++){
        Call c(Api::vkQueuePresentKHR);
        rtstats::add(rtstats::present);
        c.finish(VK_SUCCESS);
    }
    auto fn=Alias<true>::route("vkQueueSubmit2KHR",(PFN_vkVoidFunction)&fake);
    assert(((PFN_vkQueueSubmit2KHR)fn)(nullptr,0,nullptr,nullptr)==VK_ERROR_DEVICE_LOST);
    for(int i=0;i<24;i++)Call(Api::vkGetQueryPoolResults).finish(VK_ERROR_DEVICE_LOST);
    Call(Api::vkGetQueryPoolResults).finish(VK_NOT_READY);
    Call(Api::vkGetQueryPoolResults).finish(VK_SUCCESS);
    std::vector<std::thread> threads;
    for(int i=0;i<8;i++)threads.emplace_back([]{
        for(int j=0;j<1000;j++){
            Call x(Api::vkGetFenceStatus);x.finish(VK_NOT_READY);
            Call y(Api::vkWaitForFences);y.finish(VK_TIMEOUT);
        }
    });
    for(auto& t:threads)t.join();
    Call hang(Api::vkAcquireNextImageKHR);
    // The second thread waits for the owner. No game data or elevated access.
    HANDLE lock=CreateMutexW(nullptr,TRUE,nullptr);
    assert(lock);
    std::thread waiter([&]{
        if(WaitForSingleObject(lock,24000)==WAIT_OBJECT_0)ReleaseMutex(lock);
    });
    for(int i=0;i<22;i++){
        auto start=GetTickCount64();
        while(GetTickCount64()-start<40)SwitchToThread();
        Sleep(960);
    }
    ReleaseMutex(lock);
    waiter.join();
    CloseHandle(lock);
    hang.finish(VK_SUCCESS);
}
