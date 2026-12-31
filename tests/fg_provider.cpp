#include <stdint.h>
extern "C" {
__declspec(dllexport) uint32_t ffxConfigure(void*,const unsigned char* d){
    if(!d)return 909;
    if(*(const uint64_t*)d!=0x20002)return 999;
    if(d[56])return 888;
    return d[57]==1 && *(const uint64_t*)(d+136)==44 ? 0 : 998;
}
__declspec(dllexport) int ffxQuery(){return 7;}
__declspec(dllexport) int ffxCreateContext(){return 8;}
__declspec(dllexport) int ffxDispatch(){return 9;}
__declspec(dllexport) int ffxDestroyContext(){return 10;}
}
