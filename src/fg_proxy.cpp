#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cstdint>
#include <cstring>
#include <cstddef>
#include "fg_gate.hpp"
#include "../build/fg_layout.inc"

// Windows x64, FidelityFX VK loader verified by the launcher. Only the
// 0x20002 frame-generation descriptor is copied. Its pNext remains borrowed.
struct Header { uint64_t type; const void* next; };
struct Config {
    Header header;
    void* swapchain;
    void* presentCallback; void* presentUser;
    void* generateCallback; void* generateUser;
    uint8_t enabled, async; unsigned char padding[6];
    unsigned char hud[48];
    uint32_t flags;
    uint8_t generatedOnly; unsigned char padding2[3];
    int32_t rect[4];
    uint64_t frameID;
};
static_assert(sizeof(Config)==144 && offsetof(Config,enabled)==56 && offsetof(Config,frameID)==136);
extern "C" __declspec(dllimport) uint32_t ffxConfigure(void*,const Header*);
namespace {
enum Field { seen, requests, nativeOff, held, released, changes, errors, phase, samples,
             manual, foreground, unsupported, lastMs, attempts, finished, rebuilds, toggles, fieldCount };
static_assert(fieldCount==FG_FIELDS);
struct Link {
    volatile LONG64* root=nullptr;
    Link(){
        wchar_t path[MAX_PATH]{};
        auto n=GetEnvironmentVariableW(L"LOCALAPPDATA",path,MAX_PATH);
        if(!n || n>=MAX_PATH-64)return;
        wcscat(path,L"\\DoomPascalAlpha1\\build\\channel-v3\\profile-cpu-preview3");
        HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
        if(f==INVALID_HANDLE_VALUE)return;
        char key[32];DWORD got=0;
        BOOL ok=ReadFile(f,key,sizeof(key),&got,nullptr); CloseHandle(f);
        if(!ok || got!=sizeof(key))return;
        wchar_t tag[64]=L"Local\\DoomPascalRT-";auto i=wcslen(tag);
        for(char c:key){
            if(!((c>='a'&&c<='f')||(c>='0'&&c<='9')))return;
            tag[i++]=wchar_t(c);
        }
        HANDLE map=OpenFileMappingW(FILE_MAP_WRITE,FALSE,tag);
        if(!map)return;
        root=static_cast<LONG64*>(MapViewOfFile(map,FILE_MAP_WRITE,0,0,(FG_BASE+FG_FIELDS)*8));
        CloseHandle(map);
    }
    ~Link(){if(root)UnmapViewOfFile(const_cast<LONG64*>(root));}
};
SRWLOCK lock=SRWLOCK_INIT;
fg4::Gate gate;
bool keyDown=false;
}
extern "C" uint32_t configure4(void* ctx,const Header* desc){
    if(!desc || desc->type!=0x20002 || !ctx)return ffxConfigure(ctx,desc);
    static Link mapping;
    auto root=mapping.root;
    if(!root || root[FG_BASE-1]!=FG_MAGIC)return ffxConfigure(ctx,desc);
    auto v=root+FG_BASE;
    Config copy;
    memcpy(&copy,desc,sizeof(copy));
    InterlockedIncrement64(v+seen);
    if(!copy.swapchain || copy.enabled>1 || copy.generatedOnly || (copy.flags&8)){
        InterlockedIncrement64(v+unsupported);
        return ffxConfigure(ctx,desc);
    }
    DWORD pid=0;
    GetWindowThreadProcessId(GetForegroundWindow(),&pid);
    bool focus=pid==GetCurrentProcessId();
    LASTINPUTINFO input{sizeof(LASTINPUTINFO),0};
    if(focus)GetLastInputInfo(&input);
    // Poll only the documented control chord while DOOM is in front.
    bool down=focus && (GetAsyncKeyState(VK_CONTROL)&0x8000) && (GetAsyncKeyState(VK_F8)&0x8000);
    AcquireSRWLockExclusive(&lock);
    auto old=gate.phase;
    auto now=GetTickCount64();
    const auto p=root[1], e=root[2];
    bool toggle=down && !keyDown; keyDown=down;
    auto generation=uint64_t(root[FG_CREATES]);
    bool enabled=gate.apply({now,copy.frameID,uint64_t(p>=e?p-e:0),generation,
        uintptr_t(copy.swapchain),uintptr_t(ctx),input.dwTime,bool(copy.enabled),focus,toggle});
    if(toggle)InterlockedIncrement64(v+toggles);
    InterlockedIncrement64(v+(copy.enabled?requests:nativeOff));
    if(copy.enabled && !enabled)InterlockedIncrement64(v+held);
    if(old!=gate.phase){
        InterlockedIncrement64(v+changes);
        if(enabled)InterlockedIncrement64(v+released);
    }
    v[phase]=gate.phase;v[samples]=gate.good;v[manual]=gate.manual;
    v[foreground]=focus;v[lastMs]=now;v[rebuilds]=generation;
    ReleaseSRWLockExclusive(&lock);
    // The SDK handles its own synchronization. Never wait for the GPU here.
    InterlockedIncrement64(v+attempts);
    auto original=copy.enabled;
    copy.enabled=enabled;
    auto result=ffxConfigure(ctx,original!=copy.enabled?&copy.header:desc);
    if(result)InterlockedIncrement64(v+errors);
    InterlockedIncrement64(v+finished);
    return result;
}
