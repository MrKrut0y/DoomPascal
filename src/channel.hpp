#pragma once
#include <string>
#ifdef PORTABLE
#include "preload.hpp"
#else
#include "../build/channel_path.hpp"
#endif
// Single-use names in a private workspace folder. No network or process launch.
static bool translate(const uint32_t *input,size_t bytes,std::vector<uint32_t>& result,bool validateRay=false){
    if(bytes<20 || bytes%4 || bytes>4194304 || input[0]!=0x07230203)return false;
    static std::atomic<unsigned> serial{};
    auto id=serial.fetch_add(1);
#ifdef PORTABLE
    wchar_t root[MAX_PATH]{};
    DWORD len=GetEnvironmentVariableW(L"LOCALAPPDATA",root,MAX_PATH);
    if(!len || len>MAX_PATH-90)return false;
    std::wstring queuePath=std::wstring(root)+L"\\DoomPascalAlpha1\\build\\channel-v3\\";
    static const WarmCache cache(queuePath);
    if(!validateRay && cache.lookup(input,bytes,result))return true;
#else
    if(id>=400)return false;
#endif
    std::wstring base=queuePath+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64())+L"-"+std::to_wstring(id);
    if(validateRay)base+=L"-ray";
    auto tmp=base+L".writing",request=base+L".request",out=base+L".output",fail=base+L".failed";
    HANDLE h=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(h==INVALID_HANDLE_VALUE)return false;
    DWORD written=0;
    bool ok=WriteFile(h,input,(DWORD)bytes,&written,nullptr) && written==bytes;
    CloseHandle(h);
    if(!ok || !MoveFileW(tmp.c_str(),request.c_str()))return false;
    auto start=GetTickCount64();
    while(GetTickCount64()-start<45000){
        if(GetFileAttributesW(fail.c_str())!=INVALID_FILE_ATTRIBUTES)return false;
        if(GetFileAttributesW(out.c_str())==INVALID_FILE_ATTRIBUTES){Sleep(5);continue;}
        h=CreateFileW(out.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(h==INVALID_HANDLE_VALUE){
            if(GetLastError()==ERROR_SHARING_VIOLATION || GetLastError()==ERROR_ACCESS_DENIED){Sleep(15);continue;}
            return false;
        }
        DWORD n=GetFileSize(h,nullptr);
        if(n<20 || n%4 || n>8388608){CloseHandle(h);return false;}
        result.resize(n/4);
        DWORD read=0;
        ok=ReadFile(h,result.data(),n,&read,nullptr) && read==n;
        CloseHandle(h);
        return ok;
    }
    return false;
}
