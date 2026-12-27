#include <windows.h>
#include <atomic>
#include <vector>
#include <cstdio>
#include <cstdint>
#include "../src/channel.hpp"
#include "../src/rtprobe.hpp"
#include <cstring>
int main(int argc,char **argv){
    if(argc<3 || argc%2==0)return 1;
    auto read=[](const char* path){
        FILE *f=fopen(path,"rb");
        if(!f)exit(2);
        fseek(f,0,SEEK_END);size_t count=ftell(f)/4;
        rewind(f);std::vector<uint32_t> b(count);
        if(fread(b.data(),4,count,f)!=count)exit(3);
        fclose(f);return b;
    };
    if(argc==3 && !strcmp(argv[1],"--ray")){
        FILE* list=fopen(argv[2],"r");
        if(!list)return 5;
        char path[512];
        while(fgets(path,sizeof(path),list)){
            path[strcspn(path,"\r\n")]=0;
            auto input=read(path);
            std::vector<uint32_t> modified,verified;
            unsigned n=rtprobe::mask(input.data(),input.size()*4,modified);
            if(!n)continue;
            if(!translate(modified.data(),modified.size()*4,verified,true) || verified!=modified)return 6;
            std::vector<uint32_t> again;
            if(rtprobe::mask(modified.data(),modified.size()*4,again))return 7;
            printf("%s %u\n",path,n);
        }
        fclose(list);
        return 0;
    }
    for(int i=1;i<argc;i+=2){
        auto in=read(argv[i]);auto ref=read(argv[i+1]);std::vector<uint32_t> out;
        if(!translate(in.data(),in.size()*4,out) || out!=ref)return 4;
    }
    printf("PASS %d conversions matched byte for byte\n",argc/2);
}
