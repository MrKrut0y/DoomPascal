#include <vulkan/vulkan_core.h>
#include <cmath>
#include <cstdio>
#include <vector>
#include <algorithm>
#define OK(x) do{VkResult e=(x);if(e!=VK_SUCCESS){printf("FAIL line %d VkResult %d\n",__LINE__,int(e));return 1;}}while(0)
int main(){
    constexpr uint32_t width=1920,height=1080,pixels=width*height;
    constexpr VkDeviceSize span=pixels*16;
    FILE *file=fopen("build/ambient.spv","rb");if(!file)return 2;
    std::vector<uint32_t> code(1024);
    size_t bytes=fread(code.data(),1,4096,file);fclose(file);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};app.apiVersion=VK_API_VERSION_1_2;
    VkInstanceCreateInfo info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};info.pApplicationInfo=&app;
    VkInstance instance;OK(vkCreateInstance(&info,nullptr,&instance));
    uint32_t n=0;OK(vkEnumeratePhysicalDevices(instance,&n,nullptr));if(!n)return 2;
    std::vector<VkPhysicalDevice> devices(n);OK(vkEnumeratePhysicalDevices(instance,&n,devices.data()));
    auto gpu=devices.front();VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(gpu,&props);
    if(props.deviceID!=0x1b06 || props.vendorID!=0x10de || span%props.limits.minStorageBufferOffsetAlignment || span>props.limits.maxStorageBufferRange)return 3;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,nullptr);
    std::vector<VkQueueFamilyProperties> families(n);vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,families.data());
    uint32_t family=0;while(family<n && !(families[family].queueFlags&VK_QUEUE_COMPUTE_BIT))family++;
    if(family==n)return 4;
    float priority=1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};qi.queueFamilyIndex=family;qi.queueCount=1;qi.pQueuePriorities=&priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};di.queueCreateInfoCount=1;di.pQueueCreateInfos=&qi;
    VkDevice d;OK(vkCreateDevice(gpu,&di,nullptr,&d));
    VkQueue q;vkGetDeviceQueue(d,family,0,&q);
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};bi.size=2*span;bi.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    VkBuffer buffer;OK(vkCreateBuffer(d,&bi,nullptr,&buffer));
    VkMemoryRequirements req;vkGetBufferMemoryRequirements(d,buffer,&req);
    VkPhysicalDeviceMemoryProperties mem;vkGetPhysicalDeviceMemoryProperties(gpu,&mem);
    constexpr auto mask=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    unsigned t=0;while(t<mem.memoryTypeCount && (!(req.memoryTypeBits & (1u<<t)) || (mem.memoryTypes[t].propertyFlags&mask)!=mask))++t;
    if(t==mem.memoryTypeCount)return 5;
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};ai.allocationSize=req.size;ai.memoryTypeIndex=t;
    VkDeviceMemory memory;OK(vkAllocateMemory(d,&ai,nullptr,&memory));OK(vkBindBufferMemory(d,buffer,memory,0));
    void *mapped;OK(vkMapMemory(d,memory,0,VK_WHOLE_SIZE,0,&mapped));
    auto src=static_cast<float*>(mapped);auto dst=src+4*pixels;
    for(unsigned i=0;i<pixels;i++){
        src[4*i]=(i%width)/float(width);src[4*i+1]=(i/width)/float(height);src[4*i+2]=0.75f;
        src[4*i+3]=int(i%201)*0.01f-1.0f;
    }
    std::fill_n(dst,4*pixels,-2.0f);
    VkDescriptorSetLayoutBinding bindings[2]{};
    for(unsigned i=0;i<2;i++)bindings[i]={i,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr};
    VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};li.bindingCount=2;li.pBindings=bindings;
    VkDescriptorSetLayout setLayout;OK(vkCreateDescriptorSetLayout(d,&li,nullptr,&setLayout));
    VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,2};
    VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};pi.maxSets=1;pi.poolSizeCount=1;pi.pPoolSizes=&size;
    VkDescriptorPool pool;OK(vkCreateDescriptorPool(d,&pi,nullptr,&pool));
    VkDescriptorSetAllocateInfo si{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};si.descriptorPool=pool;si.descriptorSetCount=1;si.pSetLayouts=&setLayout;
    VkDescriptorSet set;OK(vkAllocateDescriptorSets(d,&si,&set));
    for(unsigned i=0;i<2;i++){
        VkDescriptorBufferInfo range{buffer,i*span,span};
        VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};write.dstSet=set;write.dstBinding=i;
        write.descriptorCount=1;write.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;write.pBufferInfo=&range;
        vkUpdateDescriptorSets(d,1,&write,0,nullptr);
    }
    VkPushConstantRange push{VK_SHADER_STAGE_COMPUTE_BIT,0,4};
    VkPipelineLayoutCreateInfo layoutInfo{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};layoutInfo.setLayoutCount=1;layoutInfo.pSetLayouts=&setLayout;
    layoutInfo.pushConstantRangeCount=1;layoutInfo.pPushConstantRanges=&push;
    VkPipelineLayout layout;OK(vkCreatePipelineLayout(d,&layoutInfo,nullptr,&layout));
    VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};mi.codeSize=bytes;mi.pCode=code.data();
    VkShaderModule shader;OK(vkCreateShaderModule(d,&mi,nullptr,&shader));
    VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};ci.layout=layout;
    ci.stage={VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_COMPUTE_BIT,shader,"main",nullptr};
    VkPipeline pipeline;OK(vkCreateComputePipelines(d,VK_NULL_HANDLE,1,&ci,nullptr,&pipeline));
    VkCommandPoolCreateInfo cpi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};cpi.queueFamilyIndex=family;
    VkCommandPool cp;OK(vkCreateCommandPool(d,&cpi,nullptr,&cp));
    VkCommandBufferAllocateInfo cbi{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};cbi.commandPool=cp;cbi.commandBufferCount=1;
    VkCommandBuffer cmd;OK(vkAllocateCommandBuffers(d,&cbi,&cmd));
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};OK(vkBeginCommandBuffer(cmd,&begin));
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
    vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,layout,0,1,&set,0,nullptr);
    vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_COMPUTE_BIT,0,4,&width);
    vkCmdDispatch(cmd,width/8,height/8,1);
    VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);
    OK(vkEndCommandBuffer(cmd));
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};submit.commandBufferCount=1;submit.pCommandBuffers=&cmd;
    OK(vkQueueSubmit(q,1,&submit,VK_NULL_HANDLE));OK(vkQueueWaitIdle(q));
    float maxError=0;
    for(unsigned i=0;i<pixels;i++)for(unsigned c=0;c<4;c++){
        float ref=c==3?1.0f:src[i*4+c]*(0.20f+0.10f*src[i*4+3]);
        float err=std::abs(ref-dst[i*4+c]);
        maxError=std::isfinite(err)?std::max(maxError,err):INFINITY;
    }
    vkUnmapMemory(d,memory);vkDestroyCommandPool(d,cp,nullptr);vkDestroyPipeline(d,pipeline,nullptr);
    vkDestroyShaderModule(d,shader,nullptr);vkDestroyPipelineLayout(d,layout,nullptr);vkDestroyDescriptorPool(d,pool,nullptr);
    vkDestroyDescriptorSetLayout(d,setLayout,nullptr);vkDestroyBuffer(d,buffer,nullptr);vkFreeMemory(d,memory,nullptr);
    vkDestroyDevice(d,nullptr);vkDestroyInstance(instance,nullptr);
    printf("%s | %ux%u | %u synthetic pixels | max abs error %.9g | %s\n",props.deviceName,width,height,pixels,maxError,maxError<1e-6?"PASS":"FAIL");
    return maxError<1e-6?0:1;
}
