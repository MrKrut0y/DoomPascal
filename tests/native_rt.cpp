// Standalone verifier for the exact transform used by the native DLL.
#include "../src/native_rt.hpp"
#include <cstdio>
#include <cassert>
#include <fstream>
#include <cstring>
int main(int argc,char**argv){
    using namespace native_rt;
    if(argc==1){
        std::vector<uint32_t> a{0x07230203,0x10600,0,128,0,0x20011,4472,
          0x40015,2,32,0,0x4002b,2,4,0,0x90000+4473,11,12,13,14,15,16,17,18,
          0xc0000+4445,1,2,3,4,5,6,7,8,9,10,11},b;
        auto r=reduce(a.data(),a.size()*4,b);
        assert(r.sites==1 && !r.skipped && b[19]==4 && a[19]==14);
        a[19]=4;assert(a==b);
        assert(!reduce(a.data(),a.size()*4,b).sites);
        a[19]=14;a[14]=7;
        assert(reduce(a.data(),a.size()*4,b).skipped);
        a[14]=0;a.push_back(0);
        assert(reduce(a.data(),a.size()*4,b).skipped);
        puts("PASS ray query mask, original bytes, trace operands, missing zero and malformed input");
        return 0;
    }
    if(argc!=3)return 1;
    std::ifstream f(argv[1],std::ios::binary|std::ios::ate);
    if(!f)return 2;
    size_t size=f.tellg();
    if(!size || size>4194304 || size%4)return 3;
    std::vector<uint32_t> words(size/4),out;
    f.seekg(0);
    if(!f.read((char*)words.data(),size))return 4;
    auto edit=reduce(words.data(),size,out);
    printf("%u %d\n",edit.sites,edit.skipped);
    if(edit.sites){
        std::ofstream dst(argv[2],std::ios::binary);
        if(!dst.write((const char*)out.data(),size))return 5;
    }
}
