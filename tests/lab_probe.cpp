// Standalone Radeon lab. Uses only a synthetic module. No Steam or game file access.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan_core.h>
#include <cstdio>
#include <cstring>
#include "build/amd-fixture/fixture.hpp"

#define LOAD(f) auto f=reinterpret_cast<PFN_##f>(GetProcAddress(module,#f)); if(!f){puts("Missing " #f);return 2;}
#define CALL(f,...) do{VkResult r=f(__VA_ARGS__); if(r!=VK_SUCCESS){printf(#f " failed (%d)\n",int(r));return 3;}}while(false)

int run(){
    auto module=LoadLibraryExW(L"lab-test.dll",nullptr,LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!module){puts("No Vulkan loader");return 1;}
    LOAD(vkCreateInstance) LOAD(vkDestroyInstance) LOAD(vkEnumeratePhysicalDevices)
    LOAD(vkGetPhysicalDeviceProperties) LOAD(vkGetPhysicalDeviceQueueFamilyProperties)
    LOAD(vkCreateDevice) LOAD(vkDestroyDevice) LOAD(vkGetDeviceQueue)
    LOAD(vkCreateBuffer) LOAD(vkGetBufferMemoryRequirements) LOAD(vkGetPhysicalDeviceMemoryProperties)
    LOAD(vkAllocateMemory) LOAD(vkMapMemory) LOAD(vkBindBufferMemory)
    LOAD(vkCreateDescriptorSetLayout) LOAD(vkCreatePipelineLayout) LOAD(vkCreateDescriptorPool)
    LOAD(vkAllocateDescriptorSets) LOAD(vkUpdateDescriptorSets)
    LOAD(vkCreateShaderModule) LOAD(vkCreateComputePipelines)
    LOAD(vkCreateCommandPool) LOAD(vkAllocateCommandBuffers) LOAD(vkBeginCommandBuffer)
    LOAD(vkCmdBindPipeline) LOAD(vkCmdBindDescriptorSets) LOAD(vkCmdDispatch)
    LOAD(vkCmdPipelineBarrier) LOAD(vkEndCommandBuffer) LOAD(vkQueueSubmit) LOAD(vkQueueWaitIdle)
    LOAD(vkDestroyCommandPool) LOAD(vkDestroyDescriptorPool) LOAD(vkDestroyPipeline)
    LOAD(vkDestroyShaderModule) LOAD(vkDestroyPipelineLayout) LOAD(vkDestroyDescriptorSetLayout)
    LOAD(vkUnmapMemory) LOAD(vkFreeMemory) LOAD(vkDestroyBuffer)
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName="DoomPascal AMD synthetic compute probe";
    app.apiVersion=VK_API_VERSION_1_3;
    VkInstanceCreateInfo ici{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ici.pApplicationInfo=&app;
    VkInstance instance{};
    CALL(vkCreateInstance,&ici,nullptr,&instance);
    uint32_t count=32;
    VkPhysicalDevice cards[32]{},gpu{};
    CALL(vkEnumeratePhysicalDevices,instance,&count,cards);
    for(uint32_t i=0;i<count;i++){
        VkPhysicalDeviceProperties p{};
        vkGetPhysicalDeviceProperties(cards[i],&p);
        if(p.vendorID!=0x1002)continue;
        printf("AMD %s %04x:%04x Vulkan %u.%u.%u\n",p.deviceName,p.vendorID,p.deviceID,
            VK_API_VERSION_MAJOR(p.apiVersion),VK_API_VERSION_MINOR(p.apiVersion),VK_API_VERSION_PATCH(p.apiVersion));
        if(p.apiVersion<VK_API_VERSION_1_3)continue;
        gpu=cards[i];
        if(p.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU)break;
    }
    if(!gpu){puts("Need an AMD device with Vulkan 1.3");return 4;}
    VkQueueFamilyProperties families[64]{};
    count=64;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,families);
    uint32_t family=0;
    for(;family<count;family++)if(families[family].queueFlags&VK_QUEUE_COMPUTE_BIT)break;
    if(family==count)return 5;
    float priority=1.f;
    VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    q.queueFamilyIndex=family;q.queueCount=1;q.pQueuePriorities=&priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    di.queueCreateInfoCount=1;di.pQueueCreateInfos=&q;
    VkPhysicalDeviceRayTracingPipelineFeaturesKHR rt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR acc{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR};
    VkPhysicalDeviceVulkan12Features v{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    VkPhysicalDeviceFeatures2 ft{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
    ft.pNext=&v;v.pNext=&rt;rt.pNext=&acc;
    LOAD(vkGetPhysicalDeviceFeatures2)
    vkGetPhysicalDeviceFeatures2(gpu,&ft);
    if(!rt.rayTracingPipeline || !acc.accelerationStructure)return 7;
    const char* ext[]={"VK_KHR_ray_tracing_pipeline","VK_KHR_acceleration_structure","VK_KHR_ray_query","VK_KHR_deferred_host_operations"};
    di.enabledExtensionCount=4;di.ppEnabledExtensionNames=ext;
    di.pNext=&ft;ft.features={};v={VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};v.pNext=&rt;
    VkDevice d{};
    CALL(vkCreateDevice,gpu,&di,nullptr,&d);
    VkQueue queue{};
    vkGetDeviceQueue(d,family,0,&queue);
    constexpr uint32_t N=64;
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bi.size=N*4;bi.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    VkBuffer buffer{};
    CALL(vkCreateBuffer,d,&bi,nullptr,&buffer);
    VkMemoryRequirements req{};
    vkGetBufferMemoryRequirements(d,buffer,&req);
    VkPhysicalDeviceMemoryProperties mp{};
    vkGetPhysicalDeviceMemoryProperties(gpu,&mp);
    VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ai.allocationSize=req.size;
    const auto flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    for(;ai.memoryTypeIndex<mp.memoryTypeCount;ai.memoryTypeIndex++){
        auto i=ai.memoryTypeIndex;
        if((req.memoryTypeBits&(1u<<i)) && (mp.memoryTypes[i].propertyFlags&flags)==flags)break;
    }
    if(ai.memoryTypeIndex==mp.memoryTypeCount)return 6;
    VkDeviceMemory mem{};
    CALL(vkAllocateMemory,d,&ai,nullptr,&mem);
    CALL(vkBindBufferMemory,d,buffer,mem,0);
    void* data=nullptr;
    CALL(vkMapMemory,d,mem,0,bi.size,0,&data);
    memset(data,0,bi.size);
    VkDescriptorSetLayoutBinding binding{0,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr};
    VkDescriptorSetLayoutCreateInfo sl{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    VkDescriptorSetLayoutBinding bs[]={binding,{1,VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR,1,VK_SHADER_STAGE_RAYGEN_BIT_KHR,nullptr}};
    sl.bindingCount=2;sl.pBindings=bs;
    VkDescriptorSetLayout layout{};
    CALL(vkCreateDescriptorSetLayout,d,&sl,nullptr,&layout);
    VkPipelineLayoutCreateInfo pli{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    pli.setLayoutCount=1;pli.pSetLayouts=&layout;
    VkPipelineLayout pl{};
    CALL(vkCreatePipelineLayout,d,&pli,nullptr,&pl);
    VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1};
    VkDescriptorPoolCreateInfo dpi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dpi.maxSets=1;VkDescriptorPoolSize sizes[]={size,{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR,1}};
    dpi.poolSizeCount=2;dpi.pPoolSizes=sizes;
    VkDescriptorPool pool{};
    CALL(vkCreateDescriptorPool,d,&dpi,nullptr,&pool);
    VkDescriptorSetAllocateInfo dai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    dai.descriptorPool=pool;dai.descriptorSetCount=1;dai.pSetLayouts=&layout;
    VkDescriptorSet set{};
    CALL(vkAllocateDescriptorSets,d,&dai,&set);
    VkDescriptorBufferInfo db{buffer,0,bi.size};
    VkWriteDescriptorSet wr{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
    wr.dstSet=set;wr.descriptorCount=1;wr.descriptorType=binding.descriptorType;wr.pBufferInfo=&db;
    VkWriteDescriptorSet ws[]={wr,wr};
    ws[1].descriptorType=VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR;ws[1].dstBinding=1;
    vkUpdateDescriptorSets(d,2,ws,0,nullptr);
    LOAD(vkGetDeviceProcAddr)
#define RTLOAD(x) auto x=(PFN_##x)vkGetDeviceProcAddr(d,#x);if(!x)return 8
    RTLOAD(vkCreateRayTracingPipelinesKHR);
    RTLOAD(vkCmdTraceRaysKHR);
    RTLOAD(vkCreateDeferredOperationKHR);
    RTLOAD(vkDestroyDeferredOperationKHR);
    RTLOAD(vkGetDeferredOperationResultKHR);
    RTLOAD(vkGetRayTracingShaderGroupHandlesKHR);
    RTLOAD(vkGetAccelerationStructureBuildSizesKHR);
    VkAccelerationStructureBuildSizesInfoKHR sizesInfo{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    vkGetAccelerationStructureBuildSizesKHR(d,VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR,nullptr,nullptr,&sizesInfo);
    if(sizesInfo.accelerationStructureSize!=256)return 9;
    uint32_t ray[]={0x07230203,0x10000,0,2,0,0x5000f,5313,1,0x6e69616d,0}; // Only the stage marker is read.
    VkShaderModuleCreateInfo rayInfo{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    rayInfo.codeSize=sizeof(ray);rayInfo.pCode=ray;
    VkShaderModule rs{};CALL(vkCreateShaderModule,d,&rayInfo,nullptr,&rs);
    VkPipelineShaderStageCreateInfo stage{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};
    stage.module=rs;stage.stage=VK_SHADER_STAGE_RAYGEN_BIT_KHR;stage.pName="main";
    VkRayTracingPipelineCreateInfoKHR pk{VK_STRUCTURE_TYPE_RAY_TRACING_PIPELINE_CREATE_INFO_KHR};
    pk.stageCount=1;pk.pStages=&stage;pk.layout=pl;pk.groupCount=1;
    VkDeferredOperationKHR op{};CALL(vkCreateDeferredOperationKHR,d,nullptr,&op);
    VkPipeline rp{};
    if(vkCreateRayTracingPipelinesKHR(d,op,VK_NULL_HANDLE,1,&pk,nullptr,&rp)!=VK_OPERATION_NOT_DEFERRED_KHR)return 10;
    CALL(vkGetDeferredOperationResultKHR,d,op);
    vkDestroyDeferredOperationKHR(d,op,nullptr);
    uint32_t bytes[8]{};CALL(vkGetRayTracingShaderGroupHandlesKHR,d,rp,0,1,sizeof(bytes),bytes);
    if(bytes[0]!=1)return 11;
    puts("PASS lab features, RT descriptors, deferred pipeline, group handles");
    VkShaderModuleCreateInfo sci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    sci.codeSize=sizeof(code);sci.pCode=code;
    VkShaderModule shader{};
    CALL(vkCreateShaderModule,d,&sci,nullptr,&shader);
    VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    ci.layout=pl;ci.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    ci.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;ci.stage.module=shader;ci.stage.pName="main";
    VkPipeline pipeline{};
    CALL(vkCreateComputePipelines,d,VK_NULL_HANDLE,1,&ci,nullptr,&pipeline);
    VkCommandPoolCreateInfo cpi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    cpi.queueFamilyIndex=family;
    VkCommandPool cp{};
    CALL(vkCreateCommandPool,d,&cpi,nullptr,&cp);
    VkCommandBufferAllocateInfo cai{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    cai.commandPool=cp;cai.commandBufferCount=1;
    VkCommandBuffer cb{};
    CALL(vkAllocateCommandBuffers,d,&cai,&cb);
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CALL(vkBeginCommandBuffer,cb,&begin);
    vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
    vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pl,0,1,&set,0,nullptr);
    vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_RAY_TRACING_KHR,rp);
    vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_RAY_TRACING_KHR,pl,0,1,&set,0,nullptr);
    vkCmdTraceRaysKHR(cb,nullptr,nullptr,nullptr,nullptr,1,1,1);
    vkCmdDispatch(cb,N,1,1);
    VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);
    CALL(vkEndCommandBuffer,cb);
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount=1;submit.pCommandBuffers=&cb;
    CALL(vkQueueSubmit,queue,1,&submit,VK_NULL_HANDLE);
    CALL(vkQueueWaitIdle,queue);
    uint32_t good=0;
    for(uint32_t i=0;i<N;i++)if(static_cast<uint32_t*>(data)[i]==1234+i)++good;
    printf("%s %u/%u synthetic raygen -> compute, zero payload, no RT extensions enabled\n",good==N?"PASS":"FAIL",good,N);
    vkDestroyPipeline(d,rp,nullptr);vkDestroyShaderModule(d,rs,nullptr);
    vkDestroyCommandPool(d,cp,nullptr);vkDestroyPipeline(d,pipeline,nullptr);
    vkDestroyShaderModule(d,shader,nullptr);vkDestroyDescriptorPool(d,pool,nullptr);
    vkDestroyPipelineLayout(d,pl,nullptr);vkDestroyDescriptorSetLayout(d,layout,nullptr);
    vkUnmapMemory(d,mem);vkDestroyBuffer(d,buffer,nullptr);vkFreeMemory(d,mem,nullptr);
    vkDestroyDevice(d,nullptr);vkDestroyInstance(instance,nullptr);
    return good==N?0:7;
}
int main(){
    puts("DoomPascal AMD lab | synthetic compute check only | not a game launcher");
    int r=run();
    if(r)printf("Test failed: %d\n",r);
    if(GetConsoleWindow() && GetStdHandle(STD_INPUT_HANDLE) && GetFileType(GetStdHandle(STD_INPUT_HANDLE))==FILE_TYPE_CHAR){
        DWORD ids[2];if(GetConsoleProcessList(ids,2)==1){puts("Press Enter to close.");getchar();}
    }
    return r;
}