"""Generate Windows RT Off startup wrappers with the signatures from vk.xml."""
import xml.etree.ElementTree as ET

COMMANDS = set(('''
vkCreateInstance vkCreateDevice vkGetDeviceQueue vkGetDeviceQueue2
vkCreateSwapchainKHR vkGetSwapchainImagesKHR vkAcquireNextImageKHR vkAcquireNextImage2KHR
vkCreateImage vkCreateImageView vkCreateBuffer vkCreateBufferView vkCreateSampler
vkGetImageMemoryRequirements vkGetImageMemoryRequirements2
vkGetBufferMemoryRequirements vkGetBufferMemoryRequirements2
vkAllocateMemory vkBindBufferMemory vkBindImageMemory vkBindBufferMemory2 vkBindImageMemory2
vkMapMemory vkFlushMappedMemoryRanges vkInvalidateMappedMemoryRanges
vkCreateDescriptorSetLayout vkCreateDescriptorPool vkAllocateDescriptorSets vkUpdateDescriptorSets
vkCreatePipelineLayout vkCreatePipelineCache vkCreateShaderModule vkCreateComputePipelines
vkCreateGraphicsPipelines vkCreateRenderPass vkCreateRenderPass2 vkCreateFramebuffer
vkCreateCommandPool vkAllocateCommandBuffers vkBeginCommandBuffer vkEndCommandBuffer
vkCreateQueryPool vkCreateFence vkWaitForFences vkCreateSemaphore vkCreateEvent
vkQueueSubmit vkQueueSubmit2 vkQueueWaitIdle vkDeviceWaitIdle vkQueuePresentKHR
vkWaitSemaphores vkGetFenceStatus vkGetSemaphoreCounterValue vkSignalSemaphore
vkGetQueryPoolResults vkResetFences vkDestroySwapchainKHR vkFreeMemory vkQueueBindSparse
vkResetCommandPool vkResetCommandBuffer vkGetEventStatus
vkDestroyImage vkDestroyImageView vkDestroyBuffer vkDestroyBufferView vkDestroyFramebuffer
vkDestroyPipeline vkDestroyPipelineLayout vkDestroyRenderPass vkDestroySampler
vkDestroyDescriptorPool vkResetDescriptorPool vkFreeDescriptorSets
vkDestroyCommandPool vkFreeCommandBuffers vkUnmapMemory
''').split())


def generate(registry, output, wrapped):
    # Keep the proxy's existing transformations for both imports and proc lookups.
    xml = ET.parse(registry)
    lines = []
    found = set()
    for cmd in xml.findall('./commands/command'):
        name = cmd.findtext('proto/name')
        if name not in COMMANDS or cmd.get('api','vulkan') != 'vulkan':
            continue
        kind = cmd.findtext('proto/type')
        assert kind in ('VkResult', 'void') and name not in found
        params = [p for p in cmd.findall('param') if p.get('api','vulkan') == 'vulkan']
        declarations = ', '.join(''.join(p.itertext()).strip() for p in params)
        args = ', '.join(p.findtext('name') for p in params)
        fn = 'trace_'+name if name in wrapped else name
        lines.append(f'DP_START_{kind}({name}, {fn}, ({declarations}), ({args}))')
        found.add(name)
    assert found == COMMANDS, COMMANDS-found
    output.write_text(chr(10).join(lines)+chr(10),encoding='ascii')
