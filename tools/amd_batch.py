"""RT Off experiment. Strip unused AS objects only after inline query lowering."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import json,re,subprocess,hashlib
from promote import call,validate,dis,parse,promote,interface

from batch import no_hits,shared_ceiling

def without_as(lines):
    defs=parse(lines)
    omit={i for i,d in defs.items() if d[0]=='OpTypeAccelerationStructureKHR'}
    for i,d in defs.items():
        if (d[0]=='OpTypePointer' and d[-1] in omit) or (d[0] in ('OpVariable','OpLoad') and d[1] in omit):
            omit.add(i)
    result=[]
    for line in lines:
        w=line.split()
        if not w or w[0] in omit:continue
        if w[0] in ('OpName','OpDecorate') and w[1] in omit:continue
        if w[0]=='OpEntryPoint':line=' '.join(x for x in w if x not in omit)
        elif omit.intersection(w):raise ValueError('AS used outside a lowered query')
        if 'OpCapability RayTracingKHR' in line or 'SPV_KHR_ray_tracing' in line:continue
        result.append(line)
    return result

def analyze(file,keep_fp16=False,target=Path('build/amd2')):
    row={'hash':file.stem.split('-')[-1],'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    try:
        validate(file)
        src=dis(file)
        row['stage']=next(l.split()[1] for l in src if 'OpEntryPoint' in l)
        row['fp16']=any('OpCapability Float16' in l for l in src)
        row['query']=any('OpCapability RayQueryKHR' in l for l in src)
        if row['stage'] not in ('Vertex','Fragment','GLCompute') and not (keep_fp16 and row['stage'] in ('MeshNV','MeshEXT','TaskNV','TaskEXT','Geometry','TessellationControl','TessellationEvaluation')):raise ValueError('not a raster or compute shader')
        tmp,row['operations']=no_hits(src)
        tmp=without_as(tmp)
        if row['fp16'] and not keep_fp16:
            asm,row['conversions'],protected=promote(tmp,False)
        else:asm='\n'.join(tmp)+'\n';protected=set()
        output=target/file.name
        text=output.with_suffix('.spvasm')
        text.write_text(asm)
        call('as','--target-env','spv1.6','--preserve-numeric-ids',text,'-o',output)
        validate(output)
        dst=dis(output)
        if any('RayTracing' in l or 'AccelerationStructure' in l or 'RayQuery' in l or (not keep_fp16 and 'OpCapability Float16' in l) for l in dst):raise ValueError('capability left')
        if interface(tmp)!=[' '.join(l.split()) if 'OpEntryPoint' in l else l for l in interface(dst)]:raise ValueError('entry point or decoration changed')
        before,after=parse(src),parse(dst)
        if row['stage']=='GLCompute':
            row['shared_estimate']=shared_ceiling(after)
            if not keep_fp16 and row['shared_estimate']>49152:raise ValueError('GP102 shared memory limit')
        if any(before[i]!=after[i] for i in protected):raise ValueError('buffer layout changed')
        row['converted_sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
        row['validation']='PASS'
    except Exception as e:
        row['validation']='STOP'
        row['reason']=(getattr(e,'stderr',None) or str(e) or type(e).__name__)[:240]
    return row
