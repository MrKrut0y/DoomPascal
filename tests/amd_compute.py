"""Local offline AMD study. Never publish shader files. No live replacement."""
from pathlib import Path
import sys,collections,os,json,re,tempfile,subprocess
sys.path.insert(0,'tools')
import promote as p
home=Path(os.environ['LOCALAPPDATA'])/'DoomPascalAlpha1'
def lower(src,work):
    if b'SPV_KHR_ray_tracing' not in src.read_bytes():return 'other'
    lines=p.dis(src)
    stage=next(l.split()[1] for l in lines if 'OpEntryPoint' in l)
    if not any('OpCapability RayTracingKHR' in l for l in lines):return 'other'
    if stage not in ('RayGenerationKHR','GLCompute','Vertex','Fragment'):return stage+' omitted'
    if any('OpHitObject' in l for l in lines):return stage+' NV hit objects'
    defs=p.parse(lines)
    omit={k for k,d in defs.items() if d[0]=='OpTypeAccelerationStructureKHR'}
    ptr={k for k,d in defs.items() if d[0]=='OpTypePointer' and d[-1] in omit}
    omit|=ptr
    omit.update(k for k,d in defs.items() if d[0] in ('OpVariable','OpLoad') and d[1] in omit)
    nulls={}
    new=[]
    for line in lines:
        w=line.split()
        if not w:continue
        if w[0]=='OpTraceRayKHR':
            # Placeholder for a future miss stage. Explicitly initialize the payload.
            payload=w[-1]
            ty=defs[defs[payload][1]][-1]
            nulls[ty]='%zero_'+ty[1:]
            new.append('OpStore '+payload+' '+nulls[ty])
            continue
        if w[0] in omit:continue
        if w[0] in ('OpName','OpDecorate') and w[1] in omit:continue
        if w[0]=='OpEntryPoint':line=' '.join(x for x in w if x not in omit)
        elif omit.intersection(w):return stage+' unexpected descriptor reference'
        if 'OpCapability RayTracingKHR' in line or 'SPV_KHR_ray_tracing' in line:continue
        if w[0]=='OpDecorate' and w[2]=='Location' and stage=='RayGenerationKHR':continue
        line=line.replace('RayPayloadKHR','Private').replace('LaunchIdKHR','GlobalInvocationId').replace('RayGenerationKHR','GLCompute')
        new.append(line)
        if w[0]=='OpEntryPoint' and stage=='RayGenerationKHR':
            new.append('OpExecutionMode '+w[2]+' LocalSize 1 1 1')
    if not any('OpCapability Shader' in l for l in new):new.insert(0,'OpCapability Shader')
    ip=next(j for j,l in enumerate(new) if ' = OpFunction ' in l)
    new[ip:ip]=[name+' = OpConstantNull '+ty for ty,name in nulls.items()]
    asm=work/'in.asm';obj=work/'in.spv';opt=work/'out.spv'
    asm.write_text('\n'.join(new)+'\n')
    p.call('as','--target-env','spv1.6','--preserve-numeric-ids',asm,'-o',obj)
    p.call('val','--target-env','vulkan1.3','--scalar-block-layout',obj)
    return stage+' PASS'
if __name__=='__main__':
    rows={x['sha256']:x for x in map(json.loads,(home/'evidence/local.jsonl').read_text().splitlines()) if x.get('validation')=='PASS'}
    counts=collections.Counter()
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        for k,row in rows.items():
            src=home/'build/batch'/('module-'+k+'.spv')
            if not src.is_file():continue
            try:counts[lower(src,Path(tmp))]+=1
            except subprocess.CalledProcessError as e:
                err=re.sub(r'%?\d+','N',e.stderr.splitlines()[0])[:170]
                counts[err]+=1
    print(counts)
