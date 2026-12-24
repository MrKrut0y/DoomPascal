"""Build a local, non-redistributable byte-pair table for the exact captured modules."""
from pathlib import Path
import hashlib,json,subprocess
from concurrent.futures import ThreadPoolExecutor
from promote import validate
def build_table(runtime=False):
    rows=json.loads(Path('evidence/batch.json').read_text())
    extra=Path('evidence/runtime-rechecked.jsonl')
    if runtime and extra.exists():
        rows.extend(json.loads(line) for line in extra.read_text().splitlines())
    assert rows and all(r['validation']=='PASS' for r in rows)
    code=['.section .rdata,"dr"','.balign 16','.global cache_data','cache_data:']
    header=['#pragma once','#include <cstring>','#include <cstdint>',
            'extern "C" const unsigned char cache_data[];',
            'struct Pair {size_t src,size,dst,length;};','static constexpr Pair table[]={']
    pos=0;files=[];seen=set()
    for r in rows:
        if r['sha256'] in seen:continue
        seen.add(r['sha256'])
        if len(r['hash'])==64:src=Path('logs/runtime')/f"module-{r['sha256']}.spv"
        else:src,=Path('logs/batch').glob(f"*-{r['hash']}.spv")
        dst=Path('build/batch')/src.name
        offsets=[]
        for f,sha in [(src,r['sha256']),(dst,r['converted_sha256'])]:
            b=f.read_bytes()
            assert len(b)%4==0 and hashlib.sha256(b).hexdigest()==sha
            files.append(f)
            code.append(f'.incbin "{f.as_posix()}"')
            offsets.extend([pos,len(b)]);pos+=len(b)
        header.append('{'+','.join(map(str,offsets))+'},')
    with ThreadPoolExecutor(5) as pool:list(pool.map(validate,files))
    header.extend(['};', '''static const Pair *lookup(const void *src,size_t size){
        for(auto &p:table) if(size==p.size && memcmp(src,cache_data+p.src,p.size)==0)return &p;
        return nullptr;
    }'''])
    Path('build/cache.s').write_text('\n'.join(code)+'\n')
    Path('build/cache.hpp').write_text('\n'.join(header)+'\n')
    subprocess.run(['g++','-c','build/cache.s','-o','build/cache.o'],check=True)
    subprocess.run(['g++','-O2','-static','tests/cache.cpp','build/cache.o','-o','build/cache-test.exe'],check=True)
    subprocess.run(['build/cache-test.exe'],check=True)
