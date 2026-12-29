#pragma once
// App-local heap estimates. Query only from a live device call, never from
// a launcher thread that might outlive the Vulkan instance.
namespace lab_memory {
inline std::atomic<VkPhysicalDevice> target{};
inline std::atomic<bool> budget{};
inline std::atomic<unsigned> adapterType{};
inline std::atomic<ULONGLONG> next{};
inline std::atomic_flag writer=ATOMIC_FLAG_INIT;
inline void sample(){
    auto gpu=target.load();
    if(!gpu)return;
    auto now=GetTickCount64();
    if(now<next.load(std::memory_order_relaxed) || writer.test_and_set())return;
    if(now>=next.load(std::memory_order_relaxed)){
        next.store(now+1000,std::memory_order_relaxed);
        if(auto data=rtstats::counters()){
            auto row=data+rtstats::count+4+rtstats::shaderRows*rtstats::shaderWords+rtstats::logWords+897;
            VkPhysicalDeviceMemoryBudgetPropertiesEXT b{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT};
            VkPhysicalDeviceMemoryProperties2 info{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2};
            if(budget.load())info.pNext=&b;
            vkGetPhysicalDeviceMemoryProperties2(gpu,&info);
            VkDeviceSize used=0,limit=0,capacity=0;
            auto& m=info.memoryProperties;
            for(uint32_t i=0;i<m.memoryHeapCount && i<VK_MAX_MEMORY_HEAPS;i++){
                if(!(m.memoryHeaps[i].flags&VK_MEMORY_HEAP_DEVICE_LOCAL_BIT))continue;
                capacity+=m.memoryHeaps[i].size;
                used+=b.heapUsage[i];limit+=b.heapBudget[i];
            }
            InterlockedIncrement64(row);
            row[1]=GetTickCount64();row[2]=capacity;row[3]=used;
            row[4]=limit;row[5]=adapterType.load();
            InterlockedIncrement64(row);
        }
    }
    writer.clear();
}
inline void start(VkPhysicalDevice gpu,const VkPhysicalDeviceProperties& properties){
    adapterType.store(properties.deviceType);
    auto info=compat::inspect(gpu,vkGetPhysicalDeviceProperties,
                              vkEnumerateDeviceExtensionProperties,vkGetPhysicalDeviceFeatures2);
    budget.store(info.queried && info.memoryBudget);
    target.store(gpu);
    sample();
}
}
