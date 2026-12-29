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
    for(unsigned i=0;i<20000;i++){
        Call c(Api::vkQueuePresentKHR);
        rtstats::add(rtstats::present);
        c.finish(VK_SUCCESS);
    }
    auto fn=Alias<true>::route("vkQueueSubmit2KHR",(PFN_vkVoidFunction)&fake);
    assert(((PFN_vkQueueSubmit2KHR)fn)(nullptr,0,nullptr,nullptr)==VK_ERROR_DEVICE_LOST);
    std::vector<std::thread> threads;
    for(int i=0;i<8;i++)threads.emplace_back([]{
        for(int j=0;j<1000;j++){
            Call x(Api::vkGetFenceStatus);x.finish(VK_NOT_READY);
            Call y(Api::vkWaitForFences);y.finish(VK_TIMEOUT);
        }
    });
    for(auto& t:threads)t.join();
    Call hang(Api::vkAcquireNextImageKHR);
    Sleep(22000);
    hang.finish(VK_SUCCESS);
}
