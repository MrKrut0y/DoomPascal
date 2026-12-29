#include <windows.h>
#include <vulkan/vulkan_core.h>
#include <cassert>
#include <cstdio>
#include <atomic>
#include <type_traits>
#include "../src/compat.hpp"
void record(const char*,...){}
#include "../src/pascal_vrs.hpp"
void VKAPI_CALL native(){}
int main(){
    using namespace pascal_vrs;
    compat::Info i{};
    i.queried=i.address=i.swap=i.accel=i.pipeline=i.deferred=true;
    i.props.vendorID=0x10de;i.props.deviceID=0x1b06;i.props.deviceType=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
    i.props.apiVersion=VK_API_VERSION_1_3;
    VkDeviceCreateInfo ci{};
    VkDevice d=(VkDevice)1;
    const char* name="vkCmdSetFragmentShadingRateKHR";
    assert(!resolve(d,name,nullptr));
    assert(eligible(i,ci));
    configure(d,i,ci);
    assert(resolve(d,name,native)==native);
    assert(!resolve((VkDevice)2,name,nullptr));
    assert(!resolve(d,"vkOther",nullptr));
    auto f=reinterpret_cast<PFN_vkCmdSetFragmentShadingRateKHR>(resolve(d,name,nullptr));
    assert(f);
    VkExtent2D size{1,1};
    VkFragmentShadingRateCombinerOpKHR ops[2]{};
    f(nullptr,&size,ops);size.width=2;f(nullptr,&size,ops);
    release(d);
    assert(!resolve(d,name,nullptr));
    i.shadingRate=true;assert(!eligible(i,ci));
    i.shadingRate=false;
    const char* ext="VK_KHR_fragment_shading_rate";
    ci.enabledExtensionCount=1;ci.ppEnabledExtensionNames=&ext;
    assert(!eligible(i,ci));
    ci.enabledExtensionCount=0;
    i.props.deviceID=0x2484;assert(!eligible(i,ci));
    i.props.deviceID=0x1b06;i.props.vendorID=0x1002;assert(!eligible(i,ci));
    puts("PASS: device-specific fallback, native driver, disabled/advertised extension, other devices, destruction");
}