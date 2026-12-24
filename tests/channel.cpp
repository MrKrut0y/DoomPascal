#include <windows.h>
#include <atomic>
#include <vector>
#include <cstdio>
#include <cstdint>
#include "../src/channel.hpp"
int main(int argc,char **argv){
    if(argc!=3)return 1;
    auto read=[](const char* path){
        FILE *f=fopen(path,"rb");
        if(!f)exit(2);
        fseek(f,0,SEEK_END);size_t count=ftell(f)/4;
        rewind(f);std::vector<uint32_t> b(count);
        if(fread(b.data(),4,count,f)!=count)exit(3);
        fclose(f);return b;
    };
    auto in=read(argv[1]);auto ref=read(argv[2]);std::vector<uint32_t> out;
    if(!translate(in.data(),in.size()*4,out) || out!=ref)return 4;
    puts("PASS real module converted identical to offline result");
}
