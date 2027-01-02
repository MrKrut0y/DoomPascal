#define WIN32_LEAN_AND_MEAN
#include <windows.h>
int main(){
    auto dll=LoadLibraryExW(L"lab.dll",nullptr,LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll) return 1;
    auto get=reinterpret_cast<FARPROC(*)(void*,const char*)>(GetProcAddress(dll,"vkGetInstanceProcAddr"));
    if(!get || !get(nullptr,"vkCreateInstance")) return 2;
    return FreeLibrary(dll)?0:3;
}
