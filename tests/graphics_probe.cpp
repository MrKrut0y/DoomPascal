// Windows RT Off graphics diagnostics. No game assets, swapchain or queue submissions.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan_core.h>
#include <cassert>
#include <cstdio>
#include <thread>
#include <atomic>
#include "shaders.inc"

#define LOAD(name) auto name=(PFN_##name)GetProcAddress(dll,#name);assert(name)
int main(){
    auto dll=LoadLibraryExW(L"amd.dll",nullptr,LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    assert(dll);
    LOAD(vkCreateInstance);LOAD(vkEnumeratePhysicalDevices);LOAD(vkGetPhysicalDeviceProperties);
    LOAD(vkGetPhysicalDeviceQueueFamilyProperties);LOAD(vkCreateDevice);LOAD(vkGetDeviceProcAddr);
    LOAD(vkCreatePipelineLayout);LOAD(vkCreateRenderPass);LOAD(vkCreateShaderModule);
    LOAD(vkDestroyShaderModule);LOAD(vkDestroyPipeline);LOAD(vkDestroyPipelineLayout);
    LOAD(vkDestroyRenderPass);LOAD(vkDestroyDevice);LOAD(vkDestroyInstance);
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion=VK_API_VERSION_1_3;
    VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};ic.pApplicationInfo=&app;
    VkInstance instance{};
    assert(vkCreateInstance(&ic,nullptr,&instance)==VK_SUCCESS);
    uint32_t count=16,family=0;
    VkPhysicalDevice cards[16]{},gpu{};
    assert(vkEnumeratePhysicalDevices(instance,&count,cards)==VK_SUCCESS);
    for(unsigned i=0;i<count;i++){
        VkPhysicalDeviceProperties p{};
        vkGetPhysicalDeviceProperties(cards[i],&p);
        if((p.vendorID!=0x1002 && p.vendorID!=0x8086) || p.apiVersion<VK_API_VERSION_1_3)continue;
        VkQueueFamilyProperties families[64]{};
        uint32_t nf=64;
        vkGetPhysicalDeviceQueueFamilyProperties(cards[i],&nf,families);
        for(family=0;family<nf;family++)if(families[family].queueFlags&VK_QUEUE_GRAPHICS_BIT)break;
        if(family==nf)continue;
        gpu=cards[i];
        printf("%s %04x:%04x\n",p.deviceName,p.vendorID,p.deviceID);
        break;
    }
    assert(gpu);
    float priority=1;
    VkDeviceQueueCreateInfo queue{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    queue.queueFamilyIndex=family;queue.queueCount=1;queue.pQueuePriorities=&priority;
    VkDeviceCreateInfo dc{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    dc.queueCreateInfoCount=1;dc.pQueueCreateInfos=&queue;
    VkDevice d{};
    assert(vkCreateDevice(gpu,&dc,nullptr,&d)==VK_SUCCESS);
    auto create=(PFN_vkCreateGraphicsPipelines)vkGetDeviceProcAddr(d,"vkCreateGraphicsPipelines");
    assert(create);
    VkPipelineLayoutCreateInfo lc{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    VkPipelineLayout layout{};
    assert(vkCreatePipelineLayout(d,&lc,nullptr,&layout)==VK_SUCCESS);
    VkAttachmentDescription color{};
    color.format=VK_FORMAT_R8G8B8A8_UNORM;color.samples=VK_SAMPLE_COUNT_1_BIT;
    color.loadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE;color.finalLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
    VkAttachmentReference ref{0,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub{};sub.colorAttachmentCount=1;sub.pColorAttachments=&ref;
    VkRenderPassCreateInfo rc{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    rc.attachmentCount=1;rc.pAttachments=&color;rc.subpassCount=1;rc.pSubpasses=&sub;
    VkRenderPass pass{};
    assert(vkCreateRenderPass(d,&rc,nullptr,&pass)==VK_SUCCESS);
    VkPipelineShaderStageCreateInfo stages[2]{};
    for(unsigned i=0;i<2;i++){
        auto& s=stages[i];s.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        s.stage=i?VK_SHADER_STAGE_FRAGMENT_BIT:VK_SHADER_STAGE_VERTEX_BIT;s.pName="main";
        VkShaderModuleCreateInfo ci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        ci.pCode=i?frag:vert;ci.codeSize=i?sizeof(frag):sizeof(vert);
        assert(vkCreateShaderModule(d,&ci,nullptr,&s.module)==VK_SUCCESS);
    }
    VkPipelineVertexInputStateCreateInfo vi{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    ia.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkViewport viewport{0,0,32,32,0,1};VkRect2D rect{{0,0},{32,32}};
    VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount=vp.scissorCount=1;vp.pViewports=&viewport;vp.pScissors=&rect;
    VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};rs.lineWidth=1;
    VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState mask{};mask.colorWriteMask=15;
    VkPipelineColorBlendStateCreateInfo cb{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    cb.attachmentCount=1;cb.pAttachments=&mask;
    VkGraphicsPipelineCreateInfo ci{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
    ci.stageCount=2;ci.pStages=stages;ci.renderPass=pass;ci.layout=layout;
    ci.pVertexInputState=&vi;ci.pInputAssemblyState=&ia;ci.pViewportState=&vp;
    ci.pRasterizationState=&rs;ci.pMultisampleState=&ms;ci.pColorBlendState=&cb;
    std::atomic<unsigned> ready{};
    auto work=[&](){
        VkGraphicsPipelineCreateInfo batch[]{ci,ci};
        auto back=rs;back.cullMode=VK_CULL_MODE_BACK_BIT;batch[1].pRasterizationState=&back;
        ++ready;while(ready.load()!=2)std::this_thread::yield();
        for(unsigned j=0;j<4;j++){
            VkPipeline pipelines[2]{};
            assert(create(d,VK_NULL_HANDLE,2,batch,nullptr,pipelines)==VK_SUCCESS);
            for(auto pipeline:pipelines)vkDestroyPipeline(d,pipeline,nullptr);
        }
    };
    std::thread second(work);work();second.join();
    for(auto s:stages)vkDestroyShaderModule(d,s.module,nullptr);
    vkDestroyRenderPass(d,pass,nullptr);vkDestroyPipelineLayout(d,layout,nullptr);
    vkDestroyDevice(d,nullptr);vkDestroyInstance(instance,nullptr);
    puts("PASS: 16 graphics pipelines, 8 calls on two threads");
}
