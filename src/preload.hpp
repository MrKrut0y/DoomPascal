#pragma once
#include <cstring>

// The mapped bytes are immutable except for a statistics counter. The launcher
// validates both SHA-256 digests before publishing. Match every source byte.
struct WarmCache {
    struct Entry { uint32_t offset, size, target, length; };
    const unsigned char* bytes=nullptr;
    volatile LONG* stats=nullptr;
    uint32_t count=0;

    explicit WarmCache(const std::wstring& dir) {
        HANDLE file=CreateFileW((dir+L"memory-v3").c_str(),GENERIC_READ,FILE_SHARE_READ,
                               nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(file==INVALID_HANDLE_VALUE)return;
        struct Locator { char token[32]; uint32_t size; } info{};
        DWORD read=0;
        bool ok=ReadFile(file,&info,sizeof(info),&read,nullptr);
        CloseHandle(file);
        if(!ok || read!=sizeof(info) || info.size<32 || info.size>192u*1024*1024)return;
        std::wstring name=L"Local\\DoomPascal3-";
        for(char c:info.token){
            if(!(('0'<=c && c<='9') || ('a'<=c && c<='f')))return;
            name+=wchar_t(c);
        }
        HANDLE mapping=OpenFileMappingW(FILE_MAP_READ|FILE_MAP_WRITE,FALSE,name.c_str());
        if(!mapping)return;
        bytes=static_cast<const unsigned char*>(MapViewOfFile(mapping,FILE_MAP_READ,0,0,info.size));
        stats=static_cast<LONG*>(MapViewOfFile(mapping,FILE_MAP_WRITE,0,0,16));
        CloseHandle(mapping);
        if(!bytes)return;
        const auto* h=reinterpret_cast<const uint32_t*>(bytes);
        if(h[0]!=0x33504344 || h[1]!=info.size || h[2]>4096 || 16+16*h[2]>info.size)return;
        auto n=h[2];
        for(uint32_t i=0;i<n;i++){
            auto e=entry(i);
            if(e.offset<16+16*n || e.offset>info.size || e.size<20 || e.size>4194304 ||
               e.size>info.size-e.offset || e.target!=e.offset+e.size || e.length<20 ||
               e.length>8388608 || e.length>info.size-e.target ||
               ((e.offset|e.size|e.length)&3))return;
        }
        count=n;
    }
    Entry entry(uint32_t i) const {
        Entry e;
        std::memcpy(&e,bytes+16+16*i,sizeof(e));
        return e;
    }
    ~WarmCache(){
        if(bytes)UnmapViewOfFile(bytes);
        if(stats)UnmapViewOfFile(const_cast<LONG*>(stats));
    }
    bool lookup(const uint32_t* input,size_t size,std::vector<uint32_t>& out) const {
        for(uint32_t i=0;i<count;i++){
            auto e=entry(i);
            if(e.size!=size || std::memcmp(bytes+e.offset,input,size)!=0)continue;
            out.resize(e.length/4);
            std::memcpy(out.data(),bytes+e.target,e.length);
            if(stats)InterlockedIncrement(stats+3);
            return true;
        }
        return false;
    }
};
