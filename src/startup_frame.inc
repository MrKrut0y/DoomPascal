// Frame setup between the final idle wait and acquiring the first image.
DP_START_VkResult(vkResetFences,vkResetFences,(VkDevice d,uint32_t n,const VkFence* f),(d,n,f))
DP_START_VkResult(vkGetFenceStatus,vkGetFenceStatus,(VkDevice d,VkFence f),(d,f))
DP_START_VkResult(vkGetSemaphoreCounterValue,vkGetSemaphoreCounterValue,(VkDevice d,VkSemaphore s,uint64_t* p),(d,s,p))
DP_START_VkResult(vkWaitSemaphores,vkWaitSemaphores,(VkDevice d,const VkSemaphoreWaitInfo* i,uint64_t t),(d,i,t))
DP_START_VkResult(vkResetCommandPool,vkResetCommandPool,(VkDevice d,VkCommandPool p,VkCommandPoolResetFlags f),(d,p,f))
DP_START_VkResult(vkResetCommandBuffer,vkResetCommandBuffer,(VkCommandBuffer b,VkCommandBufferResetFlags f),(b,f))
DP_START_VkResult(vkResetDescriptorPool,vkResetDescriptorPool,(VkDevice d,VkDescriptorPool p,VkDescriptorPoolResetFlags f),(d,p,f))
DP_START_void(vkResetQueryPool,vkResetQueryPool,(VkDevice d,VkQueryPool p,uint32_t a,uint32_t n),(d,p,a,n))
