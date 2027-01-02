// Stand-ins for the driver's pipeline cache calls in tests with a fake device.
#pragma once
static const VkPipelineCache fakeCache=(VkPipelineCache)77;
static int cachesMade=0;
extern "C" {
VkResult VKAPI_CALL vkCreatePipelineCache(VkDevice,const VkPipelineCacheCreateInfo*,const VkAllocationCallbacks*,VkPipelineCache* out){
    cachesMade++;*out=fakeCache;return VK_SUCCESS;
}
VkResult VKAPI_CALL vkGetPipelineCacheData(VkDevice,VkPipelineCache,size_t* size,void*){*size=0;return VK_SUCCESS;}
void VKAPI_CALL vkDestroyPipelineCache(VkDevice,VkPipelineCache,const VkAllocationCallbacks*){}
}
