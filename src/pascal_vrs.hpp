#pragma once
// A few game builds require a non-null device lookup even on Pascal, where
// VK_KHR_fragment_shading_rate is absent. Never advertise the extension.
// Without that dynamic state the hardware stays at its ordinary shading rate.
namespace pascal_vrs {
inline std::atomic<VkDevice> fixedDevice{VK_NULL_HANDLE};
inline bool eligible(const compat::Info& info, const VkDeviceCreateInfo& ci){
    const auto& p=info.props;
#ifdef NATIVE_OFF
    if(info.rx5000Off()){
        for(uint32_t i=0;i<ci.enabledExtensionCount;i++)
            if(!strcmp(ci.ppEnabledExtensionNames[i],"VK_KHR_fragment_shading_rate"))return false;
        return !info.shadingRate;
    }
#endif
#if defined(AMD_RASTER) && !defined(NATIVE_OFF)
    if(info.polarisOff() && rtstats::option(rtstats::experimentalPolaris)){
        for(uint32_t i=0;i<ci.enabledExtensionCount;i++)
            if(!strcmp(ci.ppEnabledExtensionNames[i],"VK_KHR_fragment_shading_rate"))return false;
        return !info.shadingRate;
    }
#endif
    if(!info.queried || p.vendorID!=0x10de || p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ||
       p.deviceID<0x1b00 || p.deviceID>0x1cff || info.shadingRate || !(info.eligible() || info.raster()))return false;
    for(uint32_t i=0;i<ci.enabledExtensionCount;i++)
        if(!strcmp(ci.ppEnabledExtensionNames[i],"VK_KHR_fragment_shading_rate"))return false;
    return true;
}
inline void configure(VkDevice dev,const compat::Info& info,const VkDeviceCreateInfo& ci){
    const bool fixed=eligible(info,ci);
    if(fixed)fixedDevice.store(dev);
    record("vrs device pci=%04x:%04x advertised=%d fixed=%d",info.props.vendorID,info.props.deviceID,
           int(info.shadingRate),int(fixed));
}
inline void release(VkDevice dev){
    fixedDevice.compare_exchange_strong(dev,VK_NULL_HANDLE);
}
inline void VKAPI_CALL fixedRate(VkCommandBuffer,const VkExtent2D* size,
                                 const VkFragmentShadingRateCombinerOpKHR ops[2]){
    // No unsupported command reaches the driver. Never dereference unknown pNext data.
    static std::atomic<unsigned> seen{};
    const bool basic=size && size->width==1 && size->height==1 && ops &&
                     ops[0]==VK_FRAGMENT_SHADING_RATE_COMBINER_OP_KEEP_KHR &&
                     ops[1]==VK_FRAGMENT_SHADING_RATE_COMBINER_OP_KEEP_KHR;
    const unsigned mask=basic?1u:2u;
    if(!(seen.fetch_or(mask)&mask))record("vrs call default=%d",int(basic));
}
static_assert(std::is_same_v<decltype(&fixedRate),PFN_vkCmdSetFragmentShadingRateKHR>);
inline PFN_vkVoidFunction resolve(VkDevice d,const char* name,PFN_vkVoidFunction real){
    if(real || !d || d!=fixedDevice.load() || strcmp(name,"vkCmdSetFragmentShadingRateKHR"))return real;
    record("vrs lookup fixed=1");
    return reinterpret_cast<PFN_vkVoidFunction>(&fixedRate);
}
}
