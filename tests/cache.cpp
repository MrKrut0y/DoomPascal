#include "../build/cache.hpp"
#include <cassert>
#include <vector>
#include <cstdio>
int main(){
    for(auto &p:table){
        auto src=cache_data+p.src;
        assert(lookup(src,p.size)==&p);
        assert(lookup(src,p.size-1)==nullptr);
        std::vector<unsigned char> changed(src,src+p.size);
        changed.back()^=1;
        assert(lookup(changed.data(),p.size)==nullptr);
        assert(p.length>20 && !memcmp(cache_data+p.dst,"\x03\x02\x23\x07",4));
    }
    printf("PASS byte match and rejection checks on %zu module pairs\n",sizeof(table)/sizeof(Pair));
}
