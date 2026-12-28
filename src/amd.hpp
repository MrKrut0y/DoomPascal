#pragma once
// RT Off compatibility path for automatic and user-selected raster mode. The CPU-side tokens below never enter a Vulkan driver.
// There is no traversal. RT-only shader modules are replaced by valid, inert compute modules.
#ifdef _WIN32
#define DP_CALL(name,...) ::name(__VA_ARGS__)
#else
#define DP_CALL(name,...) dp::next<PFN_##name>(#name,__VA_ARGS__)
#endif
namespace lab {
constexpr VkShaderStageFlags ray=0x3f00;
constexpr auto rt=VK_PIPELINE_BIND_POINT_RAY_TRACING_KHR;
constexpr auto as=VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR;
#ifdef NATIVE_OFF
constexpr bool nativeLibrary=true;
#else
constexpr bool nativeLibrary=false;
#endif
inline bool micromapExtension(const char* name){
    return strstr(name,"_opacity_micromap") || strstr(name,"_displacement_micromap");
}
inline bool drop(const char* name,bool keepLibrary=nativeLibrary){
    // Only the legacy mode advertises a synthetic pipeline library.
    if(!strcmp(name,"VK_KHR_pipeline_library"))return !keepLibrary;
    return strstr(name,"_ray_tracing") || strstr(name,"_ray_query") ||
        strstr(name,"_ray_position_fetch") || micromapExtension(name) ||
        strstr(name,"_acceleration_structure") ||
        !strcmp(name,"VK_KHR_deferred_host_operations") || !strcmp(name,"VK_EXT_pipeline_library_group_handles");
}
inline void features(void *p){
    for(auto s=(VkBaseOutStructure*)p;s;s=s->pNext){
        switch(s->sType){
#define SET(tag,type,field) case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_##tag: ((VkPhysicalDevice##type*)s)->field=VK_TRUE;break
        SET(RAY_QUERY_FEATURES_KHR,RayQueryFeaturesKHR,rayQuery);
        SET(RAY_TRACING_PIPELINE_FEATURES_KHR,RayTracingPipelineFeaturesKHR,rayTracingPipeline);
        SET(ACCELERATION_STRUCTURE_FEATURES_KHR,AccelerationStructureFeaturesKHR,accelerationStructure);
#undef SET
#ifdef NATIVE_OFF
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_FEATURES_EXT:{
            auto &v=*(VkPhysicalDeviceOpacityMicromapFeaturesEXT*)s;
            v.micromap=v.micromapCaptureReplay=v.micromapHostCommands=VK_FALSE;
            break;}
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_PROPERTIES_EXT:{
            auto &v=*(VkPhysicalDeviceOpacityMicromapPropertiesEXT*)s;
            v.maxOpacity2StateSubdivisionLevel=v.maxOpacity4StateSubdivisionLevel=0;
            break;}
#endif
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_PROPERTIES_KHR:{
            auto &v=*(VkPhysicalDeviceRayTracingPipelinePropertiesKHR*)s;
            v.shaderGroupHandleSize=32;v.maxRayRecursionDepth=8;v.maxShaderGroupStride=4096;
            v.shaderGroupBaseAlignment=64;v.shaderGroupHandleAlignment=32;
            v.maxRayDispatchInvocationCount=1u<<30;v.maxRayHitAttributeSize=32;break;}
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_PROPERTIES_KHR:{
            auto &v=*(VkPhysicalDeviceAccelerationStructurePropertiesKHR*)s;
            v.maxGeometryCount=v.maxInstanceCount=1u<<24;v.maxPrimitiveCount=1u<<28;
            v.maxPerStageDescriptorAccelerationStructures=v.maxDescriptorSetAccelerationStructures=16;
            v.maxPerStageDescriptorUpdateAfterBindAccelerationStructures=v.maxDescriptorSetUpdateAfterBindAccelerationStructures=16;
            v.minAccelerationStructureScratchOffsetAlignment=256;break;}
        default:break;
        }
    }
}
struct Device {
    VkPhysicalDeviceFeatures2 f{};
    VkPhysicalDeviceVulkan11Features a{};
    VkPhysicalDeviceVulkan12Features b{};
    VkPhysicalDeviceVulkan13Features c{};
    VkPhysicalDeviceSynchronization2Features sync{};
    VkPhysicalDeviceSubgroupSizeControlFeatures subgroup{};
    VkPhysicalDeviceDynamicRenderingFeatures rendering{};
    VkPhysicalDeviceMeshShaderFeaturesNV nvMesh{};
    VkPhysicalDeviceMeshShaderFeaturesEXT extMesh{};
    VkPhysicalDeviceShaderFloat16Int8Features floats{};
    VkPhysicalDeviceBufferDeviceAddressFeatures addresses{};
    VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT graphicsLib{};
    VkPhysicalDeviceDescriptorIndexingFeatures indexing{};
    VkPhysicalDeviceFragmentShadingRateFeaturesKHR shadingRate{};
    VkPhysicalDeviceShaderClockFeaturesKHR clock{};
    VkPhysicalDeviceMaintenance4Features maintenance4{};
    VkPhysicalDeviceDedicatedAllocationImageAliasingFeaturesNV aliasing{};
    VkDeviceMemoryOverallocationCreateInfoAMD overallocation{};
    VkPhysicalDeviceCoherentMemoryFeaturesAMD coherent{};
    VkPhysicalDeviceShaderEarlyAndLateFragmentTestsFeaturesAMD earlyLate{};
#ifdef VK_AMD_anti_lag
    VkPhysicalDeviceAntiLagFeaturesAMD antiLag{};
#endif
    const char *names[256]{};
    bool prepare(VkDeviceCreateInfo &ci){
        if(ci.enabledExtensionCount>256)return false;
        unsigned count=0;
        for(unsigned i=0;i<ci.enabledExtensionCount;i++){
            auto s=ci.ppEnabledExtensionNames[i];
            if(!drop(s))names[count++]=s;
        }
        ci.enabledExtensionCount=count;ci.ppEnabledExtensionNames=names;
        VkBaseOutStructure *head=nullptr,**tail=&head;
        for(auto n=(const VkBaseInStructure*)ci.pNext;n;n=n->pNext){
            switch(n->sType){
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_INVOCATION_REORDER_FEATURES_NV:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_MAINTENANCE_1_FEATURES_KHR:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_POSITION_FETCH_FEATURES_KHR:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_OPACITY_MICROMAP_FEATURES_EXT:
            case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR:continue;
#define KEEP_NODE(tag,x) case VK_STRUCTURE_TYPE_##tag: if(x.sType)return false;x=*(const decltype(x)*)n;*tail=(VkBaseOutStructure*)&x;break
#define KEEP(tag,x) KEEP_NODE(PHYSICAL_DEVICE_##tag,x)
            // Preserve the application's AMD memory policy, including DEFAULT.
            KEEP_NODE(DEVICE_MEMORY_OVERALLOCATION_CREATE_INFO_AMD,overallocation);
            KEEP(COHERENT_MEMORY_FEATURES_AMD,coherent);
            KEEP(SHADER_EARLY_AND_LATE_FRAGMENT_TESTS_FEATURES_AMD,earlyLate);
#ifdef VK_AMD_anti_lag
            KEEP(ANTI_LAG_FEATURES_AMD,antiLag);
#endif
            KEEP(DEDICATED_ALLOCATION_IMAGE_ALIASING_FEATURES_NV,aliasing);
            KEEP(FEATURES_2,f);
            KEEP(VULKAN_1_1_FEATURES,a);
            KEEP(VULKAN_1_2_FEATURES,b);
            KEEP(VULKAN_1_3_FEATURES,c);
            KEEP(SYNCHRONIZATION_2_FEATURES,sync);
            KEEP(SUBGROUP_SIZE_CONTROL_FEATURES,subgroup);
            KEEP(DYNAMIC_RENDERING_FEATURES,rendering);
            KEEP(MESH_SHADER_FEATURES_NV,nvMesh);
            KEEP(MESH_SHADER_FEATURES_EXT,extMesh);
            KEEP(SHADER_FLOAT16_INT8_FEATURES,floats);
            KEEP(BUFFER_DEVICE_ADDRESS_FEATURES,addresses);
            KEEP(GRAPHICS_PIPELINE_LIBRARY_FEATURES_EXT,graphicsLib);
            KEEP(DESCRIPTOR_INDEXING_FEATURES,indexing);
            KEEP(FRAGMENT_SHADING_RATE_FEATURES_KHR,shadingRate);
            KEEP(SHADER_CLOCK_FEATURES_KHR,clock);
            KEEP(MAINTENANCE_4_FEATURES,maintenance4);
#undef KEEP
#undef KEEP_NODE
            default:record("RT Off STOP unknown device feature %d",n->sType);return false;
            }
            tail=&(*tail)->pNext;
        }
        *tail=nullptr;ci.pNext=head;
#ifndef NATIVE_OFF
        b.shaderFloat16=floats.shaderFloat16=VK_FALSE;
#endif
        return true;
    }
};
// SPIR-V 1.0. Empty GLCompute main, local size 1. No resource access.
constexpr uint32_t inert[]={
0x07230203,0x00010000,0,5,0,0x20011,1,0x3000e,0,1,0x5000f,5,3,0x6e69616d,0,
0x60010,3,17,1,1,1,0x20013,1,0x30021,2,1,0x50036,1,3,0,2,0x200f8,4,0x100fd,0x10038};
inline bool rayStage(const VkShaderModuleCreateInfo* s){
    if(!s->pCode || s->codeSize<20 || s->pCode[0]!=0x07230203)return false;
    for(size_t i=5;i<s->codeSize/4;){
        auto n=s->pCode[i]>>16;
        if(!n||n>s->codeSize/4-i)return false;
        if((s->pCode[i]&65535)==15 && n>=4)return s->pCode[i+1]>=5313 && s->pCode[i+1]<=5318;
        i+=n;
    }
    return false;
}
inline VkResult vkCreateRayTracingPipelinesKHR(VkDevice d,VkDeferredOperationKHR op,VkPipelineCache,uint32_t n,
 const VkRayTracingPipelineCreateInfoKHR* info,const VkAllocationCallbacks* a,VkPipeline* out){
    if(!n || !info || !out)return VK_ERROR_INITIALIZATION_FAILED;
    std::fill_n(out,n,VK_NULL_HANDLE);
    for(unsigned k=0;k<n;k++){
        VkShaderModule entry{};
        for(unsigned j=0;j<info[k].stageCount;j++)if(info[k].pStages[j].stage==VK_SHADER_STAGE_RAYGEN_BIT_KHR)
            entry=info[k].pStages[j].module;
        if(!entry)return VK_ERROR_FEATURE_NOT_PRESENT;
        VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        ci.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        ci.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;ci.stage.module=entry;ci.stage.pName="main";
        ci.layout=info[k].layout;
        auto r=DP_CALL(vkCreateComputePipelines,d,VK_NULL_HANDLE,1,&ci,a,&out[k]);
        record("Raster inert RT pipeline groups=%u result=%d",info[k].groupCount,r);
        if(r!=VK_SUCCESS)return r;
    }
    return op?VK_OPERATION_NOT_DEFERRED_KHR:VK_SUCCESS;
}
inline VkResult vkGetRayTracingShaderGroupHandlesKHR(VkDevice,VkPipeline,uint32_t start,uint32_t n,size_t len,void* data){
    if(!data||len<size_t(n)*32)return VK_ERROR_INITIALIZATION_FAILED;
    memset(data,0,size_t(n)*32);
    for(unsigned j=0;j<n;j++){uint32_t group=start+j+1;memcpy((char*)data+size_t(j)*32,&group,4);}
    return VK_SUCCESS;
}
inline VkDeviceSize vkGetRayTracingShaderGroupStackSizeKHR(VkDevice,VkPipeline,uint32_t,VkShaderGroupShaderKHR){return 64;}
inline void vkCmdSetRayTracingPipelineStackSizeKHR(VkCommandBuffer,uint32_t){}
inline void skipped(){rtstats::add(rtstats::trace);static std::atomic<bool> first{true};if(first.exchange(false))record("Raster RT dispatch omitted");}
inline void vkCmdTraceRaysKHR(VkCommandBuffer,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,uint32_t,uint32_t,uint32_t){skipped();}
inline void vkCmdTraceRaysIndirectKHR(VkCommandBuffer,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,const VkStridedDeviceAddressRegionKHR*,VkDeviceAddress){skipped();}
inline void vkCmdTraceRaysIndirect2KHR(VkCommandBuffer,VkDeviceAddress){skipped();}
inline uintptr_t token(){static std::atomic<uintptr_t> next{0x10000};return next.fetch_add(256);}
inline VkResult vkCreateDeferredOperationKHR(VkDevice,const VkAllocationCallbacks*,VkDeferredOperationKHR* o){*o=(VkDeferredOperationKHR)token();return VK_SUCCESS;}
inline void vkDestroyDeferredOperationKHR(VkDevice,VkDeferredOperationKHR,const VkAllocationCallbacks*){}
inline VkResult vkDeferredOperationJoinKHR(VkDevice,VkDeferredOperationKHR){return VK_SUCCESS;}
inline VkResult vkGetDeferredOperationResultKHR(VkDevice,VkDeferredOperationKHR){return VK_SUCCESS;}
inline uint32_t vkGetDeferredOperationMaxConcurrencyKHR(VkDevice,VkDeferredOperationKHR){return 1;}
inline VkResult vkCreateAccelerationStructureKHR(VkDevice,const VkAccelerationStructureCreateInfoKHR*,const VkAllocationCallbacks*,VkAccelerationStructureKHR* o){
    rtstats::add(rtstats::other);*o=(VkAccelerationStructureKHR)token();return VK_SUCCESS;
}
inline void vkDestroyAccelerationStructureKHR(VkDevice,VkAccelerationStructureKHR,const VkAllocationCallbacks*){}
inline VkDeviceAddress vkGetAccelerationStructureDeviceAddressKHR(VkDevice,const VkAccelerationStructureDeviceAddressInfoKHR* i){return uintptr_t(i->accelerationStructure);}
inline void vkGetAccelerationStructureBuildSizesKHR(VkDevice,VkAccelerationStructureBuildTypeKHR,const VkAccelerationStructureBuildGeometryInfoKHR*,const uint32_t*,VkAccelerationStructureBuildSizesInfoKHR* p){
    p->accelerationStructureSize=p->updateScratchSize=p->buildScratchSize=256;
}
inline void vkCmdBuildAccelerationStructuresKHR(VkCommandBuffer,uint32_t n,const VkAccelerationStructureBuildGeometryInfoKHR* b,const VkAccelerationStructureBuildRangeInfoKHR*const*){
    for(uint32_t i=0;i<n;i++)rtstats::add(b[i].type==VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR?rtstats::tlas:rtstats::blas);
}
inline void vkCmdBuildAccelerationStructuresIndirectKHR(VkCommandBuffer,uint32_t,const VkAccelerationStructureBuildGeometryInfoKHR*,const VkDeviceAddress*,const uint32_t*,const uint32_t*const*){rtstats::add(rtstats::asIndirect);}
inline void vkCmdCopyAccelerationStructureKHR(VkCommandBuffer,const VkCopyAccelerationStructureInfoKHR*){}
inline void vkGetDeviceAccelerationStructureCompatibilityKHR(VkDevice,const VkAccelerationStructureVersionInfoKHR*,VkAccelerationStructureCompatibilityKHR* out){*out=VK_ACCELERATION_STRUCTURE_COMPATIBILITY_INCOMPATIBLE_KHR;}

// The engine resolves the complete extension table before loading a level.
// These paths require features that we don't expose. Stop before any fake
// acceleration structure handle can reach a driver or an output is consumed.
[[noreturn]] inline void unsupported(const char* name){
    record("Raster STOP unexpected call %s",name);
    ExitProcess(73);
}
inline VkResult vkBuildAccelerationStructuresKHR(VkDevice,VkDeferredOperationKHR,uint32_t,const VkAccelerationStructureBuildGeometryInfoKHR*,const VkAccelerationStructureBuildRangeInfoKHR*const*){unsupported(__func__);}
inline VkResult vkCopyAccelerationStructureKHR(VkDevice,VkDeferredOperationKHR,const VkCopyAccelerationStructureInfoKHR*){unsupported(__func__);}
inline VkResult vkCopyAccelerationStructureToMemoryKHR(VkDevice,VkDeferredOperationKHR,const VkCopyAccelerationStructureToMemoryInfoKHR*){unsupported(__func__);}
inline VkResult vkCopyMemoryToAccelerationStructureKHR(VkDevice,VkDeferredOperationKHR,const VkCopyMemoryToAccelerationStructureInfoKHR*){unsupported(__func__);}
inline VkResult vkWriteAccelerationStructuresPropertiesKHR(VkDevice,uint32_t,const VkAccelerationStructureKHR*,VkQueryType,size_t,void*,size_t){unsupported(__func__);}
inline void vkCmdCopyAccelerationStructureToMemoryKHR(VkCommandBuffer,const VkCopyAccelerationStructureToMemoryInfoKHR*){unsupported(__func__);}
inline void vkCmdCopyMemoryToAccelerationStructureKHR(VkCommandBuffer,const VkCopyMemoryToAccelerationStructureInfoKHR*){unsupported(__func__);}
// Keep actual query handles for reset, synchronization and destruction.
// A timestamp only marks availability. A stub AS always occupies 256 bytes.
inline std::atomic<VkQueryPool> compact[128]{};
inline bool tracked(VkQueryPool p){
    if(p)for(auto& x:compact)if(x.load()==p)return true;
    return false;
}
inline void vkCmdWriteAccelerationStructuresPropertiesKHR(VkCommandBuffer cb,uint32_t n,const VkAccelerationStructureKHR*,VkQueryType t,VkQueryPool p,uint32_t first){
    if(t!=VK_QUERY_TYPE_ACCELERATION_STRUCTURE_COMPACTED_SIZE_KHR || !tracked(p))unsupported(__func__);
    for(uint32_t i=0;i<n;i++)DP_CALL(vkCmdWriteTimestamp,cb,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,p,first+i);
}
inline void vkDestroyQueryPool(VkDevice d,VkQueryPool p,const VkAllocationCallbacks* a){
    if(p)for(auto& x:compact){auto key=p;if(x.compare_exchange_strong(key,VK_NULL_HANDLE))break;}
    DP_CALL(vkDestroyQueryPool,d,p,a);
}
inline VkResult vkGetQueryPoolResults(VkDevice d,VkQueryPool p,uint32_t start,uint32_t n,size_t size,void* data,VkDeviceSize stride,VkQueryResultFlags flags){
    if(!tracked(p))return DP_CALL(vkGetQueryPoolResults,d,p,start,n,size,data,stride,flags);
    const size_t word=(flags&VK_QUERY_RESULT_64_BIT)?8:4;
    const size_t item=(flags&VK_QUERY_RESULT_WITH_AVAILABILITY_BIT)?2*word:word;
    if(!n || !data || size<item || (n>1 && (stride<item || stride>(size-item)/(n-1))))return VK_ERROR_INITIALIZATION_FAILED;
    auto r=DP_CALL(vkGetQueryPoolResults,d,p,start,n,size,data,stride,flags&~VK_QUERY_RESULT_PARTIAL_BIT);
    if(r==VK_SUCCESS || r==VK_NOT_READY){
        const uint64_t bytes=256;
        for(uint32_t i=0;i<n;i++)memcpy(static_cast<char*>(data)+i*stride,&bytes,word);
    }
    return r;
}
inline void vkCmdCopyQueryPoolResults(VkCommandBuffer cb,VkQueryPool p,uint32_t start,uint32_t n,VkBuffer dst,VkDeviceSize offset,VkDeviceSize stride,VkQueryResultFlags flags){
    if(!tracked(p))return DP_CALL(vkCmdCopyQueryPoolResults,cb,p,start,n,dst,offset,stride,flags);
    uint32_t words[4]={256,1,0,0};
    const bool wide=flags&VK_QUERY_RESULT_64_BIT;
    if(wide){words[1]=0;words[2]=1;}
    const unsigned bytes=(wide?8:4)*((flags&VK_QUERY_RESULT_WITH_AVAILABILITY_BIT)?2:1);
    for(uint32_t i=0;i<n;i++)DP_CALL(vkCmdUpdateBuffer,cb,dst,offset+stride*i,bytes,words);
}
inline VkResult vkGetRayTracingCaptureReplayShaderGroupHandlesKHR(VkDevice,VkPipeline,uint32_t,uint32_t,size_t,void*){unsupported(__func__);}

inline VkShaderStageFlags shaderMask(VkShaderStageFlags flags){
    return flags==VK_SHADER_STAGE_ALL?flags:flags&~ray;
}
inline void vkCmdBindDescriptorSets(VkCommandBuffer cb,VkPipelineBindPoint p,VkPipelineLayout l,uint32_t first,uint32_t n,const VkDescriptorSet* s,uint32_t m,const uint32_t* offsets){
    if(p!=rt)DP_CALL(vkCmdBindDescriptorSets,cb,p,l,first,n,s,m,offsets);
}
inline void vkCmdPushConstants(VkCommandBuffer cb,VkPipelineLayout l,VkShaderStageFlags f,uint32_t off,uint32_t size,const void *v){
    if(auto mask=shaderMask(f))DP_CALL(vkCmdPushConstants,cb,l,mask,off,size,v);
}
inline VkResult vkCreatePipelineLayout(VkDevice d,const VkPipelineLayoutCreateInfo *i,const VkAllocationCallbacks *a,VkPipelineLayout *o){
    auto c=*i;VkPushConstantRange ranges[64];
    if(c.pushConstantRangeCount>64)return VK_ERROR_FEATURE_NOT_PRESENT;
    c.pushConstantRangeCount=0;
    for(uint32_t j=0;j<i->pushConstantRangeCount;j++){
        auto r=i->pPushConstantRanges[j];r.stageFlags=shaderMask(r.stageFlags);
        if(r.stageFlags)ranges[c.pushConstantRangeCount++]=r;
    }
    c.pPushConstantRanges=ranges;
    return DP_CALL(vkCreatePipelineLayout,d,&c,a,o);
}
inline VkResult vkCreateDescriptorSetLayout(VkDevice d,const VkDescriptorSetLayoutCreateInfo* i,const VkAllocationCallbacks* a,VkDescriptorSetLayout* o)try{
    auto c=*i;std::vector<VkDescriptorSetLayoutBinding> v;
    for(unsigned j=0;j<i->bindingCount;j++){
        auto b=i->pBindings[j];
        b.stageFlags=shaderMask(b.stageFlags);
        if(b.descriptorType==as){
            b.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
            b.stageFlags=0;
        }
        v.push_back(b);
    }
    c.pBindings=v.data();
    return DP_CALL(vkCreateDescriptorSetLayout,d,&c,a,o);
}catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
inline VkResult vkCreateDescriptorPool(VkDevice d,const VkDescriptorPoolCreateInfo* i,const VkAllocationCallbacks* a,VkDescriptorPool* o)try{
    auto c=*i;std::vector<VkDescriptorPoolSize> v;
    for(unsigned j=0;j<i->poolSizeCount;j++){
        auto b=i->pPoolSizes[j];if(b.type==as)b.type=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;v.push_back(b);
    }
    c.pPoolSizes=v.data();
    return DP_CALL(vkCreateDescriptorPool,d,&c,a,o);
}catch(...){return VK_ERROR_OUT_OF_HOST_MEMORY;}
inline void vkUpdateDescriptorSets(VkDevice d,uint32_t n,const VkWriteDescriptorSet* w,uint32_t m,const VkCopyDescriptorSet *c){
    uint32_t first=0;
    for(unsigned j=0;j<n;j++)if(w[j].descriptorType==as){
        if(j>first)DP_CALL(vkUpdateDescriptorSets,d,j-first,w+first,0,nullptr);
        first=j+1;
    }
    if(first<n || m)DP_CALL(vkUpdateDescriptorSets,d,n-first,first<n?w+first:nullptr,m,c);
}
inline VkResult vkCreateBuffer(VkDevice d,const VkBufferCreateInfo* i,const VkAllocationCallbacks* a,VkBuffer* o){
    auto c=*i;
    constexpr uint32_t remove=VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR|VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR|VK_BUFFER_USAGE_SHADER_BINDING_TABLE_BIT_KHR;
    c.usage&=~remove;
    if(!c.usage)c.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    return DP_CALL(vkCreateBuffer,d,&c,a,o);
}
template<typename T>T stage(T m){
    constexpr T bits=VK_PIPELINE_STAGE_RAY_TRACING_SHADER_BIT_KHR|VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR;
    return (m&bits)?T((m&~bits)|VK_PIPELINE_STAGE_ALL_COMMANDS_BIT):m;
}
template<typename T>void access(T& v){
    constexpr auto r=VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR,w=VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR;
    if(v&r)v=(v&~T(r))|VK_ACCESS_MEMORY_READ_BIT;
    if(v&w)v=(v&~T(w))|VK_ACCESS_MEMORY_WRITE_BIT;
}
template<typename T>std::vector<T> barriers(uint32_t n,const T* p){
    std::vector<T> out;
    if(n)out.assign(p,p+n);
    for(auto &b:out){
        access(b.srcAccessMask);access(b.dstAccessMask);
        if constexpr(sizeof(b.srcAccessMask)==8){b.srcStageMask=stage(b.srcStageMask);b.dstStageMask=stage(b.dstStageMask);}
    }
    return out;
}
inline void vkCmdPipelineBarrier2(VkCommandBuffer cb,const VkDependencyInfo* p)try{
    auto c=*p;
    auto m=barriers(c.memoryBarrierCount,c.pMemoryBarriers);
    auto b=barriers(c.bufferMemoryBarrierCount,c.pBufferMemoryBarriers);
    auto i=barriers(c.imageMemoryBarrierCount,c.pImageMemoryBarriers);
    c.pMemoryBarriers=m.data();c.pBufferMemoryBarriers=b.data();c.pImageMemoryBarriers=i.data();
    DP_CALL(vkCmdPipelineBarrier2,cb,&c);
}catch(...){record("RT Off STOP barrier allocation");ExitProcess(73);}
inline void vkCmdPipelineBarrier(VkCommandBuffer cb,VkPipelineStageFlags src,VkPipelineStageFlags dst,VkDependencyFlags f,uint32_t nm,const VkMemoryBarrier* pm,uint32_t nb,const VkBufferMemoryBarrier* pb,uint32_t ni,const VkImageMemoryBarrier* pi)try{
    auto m=barriers(nm,pm);auto b=barriers(nb,pb);auto i=barriers(ni,pi);
    DP_CALL(vkCmdPipelineBarrier,cb,stage(src),stage(dst),f,nm,m.data(),nb,b.data(),ni,i.data());
}catch(...){record("RT Off STOP barrier allocation");ExitProcess(73);}
inline void vkCmdWriteTimestamp(VkCommandBuffer cb,VkPipelineStageFlagBits s,VkQueryPool p,uint32_t j){DP_CALL(vkCmdWriteTimestamp,cb,VkPipelineStageFlagBits(stage(uint32_t(s))),p,j);}
inline void vkCmdWriteTimestamp2(VkCommandBuffer cb,VkPipelineStageFlags2 s,VkQueryPool p,uint32_t j){DP_CALL(vkCmdWriteTimestamp2,cb,stage(s),p,j);}
inline VkResult vkCreateQueryPool(VkDevice d,const VkQueryPoolCreateInfo* i,const VkAllocationCallbacks* a,VkQueryPool* o){
    if(i->queryType==VK_QUERY_TYPE_ACCELERATION_STRUCTURE_COMPACTED_SIZE_KHR){
        auto spec=*i;spec.queryType=VK_QUERY_TYPE_TIMESTAMP;
        auto r=DP_CALL(vkCreateQueryPool,d,&spec,a,o);
        if(r!=VK_SUCCESS)return r;
        for(auto& x:compact){
            VkQueryPool empty{};
            if(x.compare_exchange_strong(empty,*o)){
                record("Raster AS compact pool count=%u",i->queryCount);
                return VK_SUCCESS;
            }
        }
        DP_CALL(vkDestroyQueryPool,d,*o,a);*o=VK_NULL_HANDLE;return VK_ERROR_TOO_MANY_OBJECTS;
    }
    if(i->queryType==VK_QUERY_TYPE_ACCELERATION_STRUCTURE_SERIALIZATION_SIZE_KHR){
        record("RT Off STOP unsupported AS compaction");return VK_ERROR_FEATURE_NOT_PRESENT;
    }
    return DP_CALL(vkCreateQueryPool,d,i,a,o);
}
#ifndef _WIN32
inline void vkCmdBindPipeline(VkCommandBuffer cb,VkPipelineBindPoint p,VkPipeline handle){
    if(p!=rt)DP_CALL(vkCmdBindPipeline,cb,p,handle);
}
#endif
} // lab
#undef DP_CALL
#ifdef _WIN32
extern "C" void trace_vkCmdBindDescriptorSets(VkCommandBuffer cb,VkPipelineBindPoint p,VkPipelineLayout l,uint32_t first,uint32_t n,const VkDescriptorSet* s,uint32_t m,const uint32_t* offsets){return lab::vkCmdBindDescriptorSets(cb,p,l,first,n,s,m,offsets);}
extern "C" void trace_vkCmdPushConstants(VkCommandBuffer cb,VkPipelineLayout l,VkShaderStageFlags f,uint32_t off,uint32_t size,const void *v){return lab::vkCmdPushConstants(cb,l,f,off,size,v);}
extern "C" VkResult trace_vkCreatePipelineLayout(VkDevice d,const VkPipelineLayoutCreateInfo *i,const VkAllocationCallbacks *a,VkPipelineLayout *o){return lab::vkCreatePipelineLayout(d,i,a,o);}
extern "C" VkResult trace_vkCreateDescriptorSetLayout(VkDevice d,const VkDescriptorSetLayoutCreateInfo* i,const VkAllocationCallbacks* a,VkDescriptorSetLayout* o){return lab::vkCreateDescriptorSetLayout(d,i,a,o);}
extern "C" VkResult trace_vkCreateDescriptorPool(VkDevice d,const VkDescriptorPoolCreateInfo* i,const VkAllocationCallbacks* a,VkDescriptorPool* o){return lab::vkCreateDescriptorPool(d,i,a,o);}
extern "C" void trace_vkUpdateDescriptorSets(VkDevice d,uint32_t n,const VkWriteDescriptorSet* w,uint32_t m,const VkCopyDescriptorSet *c){return lab::vkUpdateDescriptorSets(d,n,w,m,c);}
extern "C" VkResult trace_vkCreateBuffer(VkDevice d,const VkBufferCreateInfo* i,const VkAllocationCallbacks* a,VkBuffer* o){return lab::vkCreateBuffer(d,i,a,o);}
extern "C" void trace_vkCmdPipelineBarrier2(VkCommandBuffer cb,const VkDependencyInfo* p){return lab::vkCmdPipelineBarrier2(cb,p);}
extern "C" void trace_vkCmdPipelineBarrier(VkCommandBuffer cb,VkPipelineStageFlags src,VkPipelineStageFlags dst,VkDependencyFlags f,uint32_t nm,const VkMemoryBarrier* pm,uint32_t nb,const VkBufferMemoryBarrier* pb,uint32_t ni,const VkImageMemoryBarrier* pi){return lab::vkCmdPipelineBarrier(cb,src,dst,f,nm,pm,nb,pb,ni,pi);}
extern "C" void trace_vkCmdWriteTimestamp(VkCommandBuffer cb,VkPipelineStageFlagBits s,VkQueryPool p,uint32_t j){return lab::vkCmdWriteTimestamp(cb,s,p,j);}
extern "C" void trace_vkCmdWriteTimestamp2(VkCommandBuffer cb,VkPipelineStageFlags2 s,VkQueryPool p,uint32_t j){return lab::vkCmdWriteTimestamp2(cb,s,p,j);}
extern "C" VkResult trace_vkCreateQueryPool(VkDevice d,const VkQueryPoolCreateInfo* i,const VkAllocationCallbacks* a,VkQueryPool* o){return lab::vkCreateQueryPool(d,i,a,o);}
extern "C" void trace_vkDestroyQueryPool(VkDevice d,VkQueryPool p,const VkAllocationCallbacks* a){return lab::vkDestroyQueryPool(d,p,a);}
extern "C" VkResult trace_vkGetQueryPoolResults(VkDevice d,VkQueryPool p,uint32_t start,uint32_t n,size_t size,void* data,VkDeviceSize stride,VkQueryResultFlags flags){return lab::vkGetQueryPoolResults(d,p,start,n,size,data,stride,flags);}
extern "C" void trace_vkCmdCopyQueryPoolResults(VkCommandBuffer cb,VkQueryPool p,uint32_t start,uint32_t n,VkBuffer dst,VkDeviceSize offset,VkDeviceSize stride,VkQueryResultFlags flags){return lab::vkCmdCopyQueryPoolResults(cb,p,start,n,dst,offset,stride,flags);}
#endif
inline PFN_vkVoidFunction amdRoute(const char* name){
#ifdef _WIN32
#define ROUTE(x) if(!strcmp(name,#x)){PFN_##x typed=&lab::x;return (PFN_vkVoidFunction)typed;}
#else
#define ROUTE(x) if(!strcmp(name,#x)){static constexpr char sym[]=#x;PFN_##x typed=&dp::Route<&lab::x>::call<sym>;return (PFN_vkVoidFunction)typed;}
    ROUTE(vkCmdBindPipeline);
#endif
    ROUTE(vkBuildAccelerationStructuresKHR);
    ROUTE(vkCopyAccelerationStructureKHR);
    ROUTE(vkCopyAccelerationStructureToMemoryKHR);
    ROUTE(vkCopyMemoryToAccelerationStructureKHR);
    ROUTE(vkWriteAccelerationStructuresPropertiesKHR);
    ROUTE(vkCmdCopyAccelerationStructureToMemoryKHR);
    ROUTE(vkCmdCopyMemoryToAccelerationStructureKHR);
    ROUTE(vkCmdWriteAccelerationStructuresPropertiesKHR);
    ROUTE(vkGetRayTracingCaptureReplayShaderGroupHandlesKHR);
    ROUTE(vkCreateRayTracingPipelinesKHR);
    ROUTE(vkGetRayTracingShaderGroupHandlesKHR);
    ROUTE(vkGetRayTracingShaderGroupStackSizeKHR);
    ROUTE(vkCmdSetRayTracingPipelineStackSizeKHR);
    ROUTE(vkCmdTraceRaysKHR);
    ROUTE(vkCmdTraceRaysIndirectKHR);
    ROUTE(vkCmdTraceRaysIndirect2KHR);
    ROUTE(vkCreateDeferredOperationKHR);
    ROUTE(vkDestroyDeferredOperationKHR);
    ROUTE(vkDeferredOperationJoinKHR);
    ROUTE(vkGetDeferredOperationResultKHR);
    ROUTE(vkGetDeferredOperationMaxConcurrencyKHR);
    ROUTE(vkCreateAccelerationStructureKHR);
    ROUTE(vkDestroyAccelerationStructureKHR);
    ROUTE(vkGetAccelerationStructureDeviceAddressKHR);
    ROUTE(vkGetAccelerationStructureBuildSizesKHR);
    ROUTE(vkCmdBuildAccelerationStructuresKHR);
    ROUTE(vkCmdBuildAccelerationStructuresIndirectKHR);
    ROUTE(vkCmdCopyAccelerationStructureKHR);
    ROUTE(vkGetDeviceAccelerationStructureCompatibilityKHR);
    ROUTE(vkCmdBindDescriptorSets);
    ROUTE(vkCmdPushConstants);
    ROUTE(vkCreatePipelineLayout);
    ROUTE(vkCreateDescriptorSetLayout);
    ROUTE(vkCreateDescriptorPool);
    ROUTE(vkUpdateDescriptorSets);
    ROUTE(vkCreateBuffer);
    ROUTE(vkCmdPipelineBarrier2);
    ROUTE(vkCmdPipelineBarrier);
    ROUTE(vkCmdWriteTimestamp);
    ROUTE(vkCmdWriteTimestamp2);
    ROUTE(vkDestroyQueryPool);
    ROUTE(vkGetQueryPoolResults);
    ROUTE(vkCmdCopyQueryPoolResults);
    ROUTE(vkCreateQueryPool);
#undef ROUTE
    if(!strcmp(name,"vkCmdPipelineBarrier2KHR"))return amdRoute("vkCmdPipelineBarrier2");
    if(!strcmp(name,"vkCmdWriteTimestamp2KHR"))return amdRoute("vkCmdWriteTimestamp2");
    return nullptr;
}
