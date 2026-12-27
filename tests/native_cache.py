"""Run against private local originals only. No game modules in the distribution."""
import os,sys,hashlib,json,subprocess,tempfile,collections,struct
from pathlib import Path
home=Path(os.environ['LOCALAPPDATA'])/'DoomPascalAlpha1'
rows={r['sha256']:r for r in map(json.loads,(home/'evidence/local.jsonl').read_text().splitlines()) if r.get('validation')=='PASS'}
stats=collections.Counter()
def parse(data):
    a=struct.unpack('<%dI'%(len(data)//4),data)
    j=5; mask=set();zeros=set();types=set()
    while j<len(a):
        op=a[j]&65535;n=a[j]>>16
        assert n and j+n<=len(a)
        if op==21 and a[j+2:j+4]==(32,0):types.add(a[j+1])
        if op==43 and a[j+1] in types and a[j+3]==0:zeros.add(a[j+2])
        if op==4473:mask.add(j+4)
        j+=n
    return a,mask,zeros
with tempfile.TemporaryDirectory(dir='build') as tmp:
    dst=Path(tmp)/'out.spv'
    for k,row in rows.items():
        src=home/'logs/runtime'/('module-'+k+'.spv')
        raw=src.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==k
        a,mask,zeros=parse(raw)
        sites,skipped=map(int,subprocess.check_output(['build/native-test.exe',src,dst]).split())
        stats['read']+=1
        if mask:stats['query_inputs']+=1
        if skipped:stats['skipped']+=1
        if not sites:continue
        b=parse(dst.read_bytes())[0]
        assert len(a)==len(b)
        delta={i for i in range(len(a)) if a[i]!=b[i]}
        assert delta<=mask and len(delta)==sites and all(b[j] in zeros for j in delta)
        subprocess.run(['build/spvtools/spirv-val.exe','--target-env','vulkan1.4','--scalar-block-layout',dst],check=True)
        stats['validated']+=1
        stats['edits']+=sites
        if row['fp16']:stats['retained_fp16']+=1
        dst.unlink()
print(stats)
assert stats['validated']>0
