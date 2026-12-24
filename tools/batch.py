"""Offline experiment. Model every inline query as a miss, keeping real RT stages.
This is an intentionally lossy visibility approximation, never loaded by the proxy.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import json,re,subprocess,hashlib
from promote import call,validate,dis,parse,promote,interface

def no_hits(lines):
    defs=parse(lines)
    rt=any(l.strip()=='OpCapability RayTracingKHR' for l in lines)
    rq=any(l.strip()=='OpCapability RayQueryKHR' for l in lines)
    if not rq:return lines,{}
    f,=[i for i,v in defs.items() if v==['OpTypeFloat','32']]
    qtypes={i for i,v in defs.items() if v[0]=='OpTypeRayQueryKHR'}
    qptr={i for i,v in defs.items() if v[0]=='OpTypePointer' and v[-1] in qtypes}
    if any(defs[i][1]!='Private' for i in qptr):raise ValueError('non-private query')
    ops=Counter();out=[];constants=[]
    for l in lines:
        s=l.split()
        if not s:continue
        if s==['OpCapability','RayQueryKHR']:
            if not rt:out.append('OpCapability RayTracingKHR')
        elif s==['OpExtension','"SPV_KHR_ray_query"']:
            if not rt:out.append('OpExtension "SPV_KHR_ray_tracing"')
        elif s[0] in qtypes:continue
        elif s[0] in qptr:out.append(f'{s[0]} = OpTypePointer Private {f}')
        elif s[0]=='OpRayQueryInitializeKHR':
            ops['Initialize']+=1
            out.append(f'OpStore {s[1]} {s[-1]}')
        elif s[0]=='OpRayQueryConfirmIntersectionKHR':
            ops['ConfirmIntersection']+=1
        elif len(s)>4 and s[2].startswith('OpRayQuery'):
            op=s[2][10:-3];ops[op]+=1
            if op=='GetIntersectionT':
                out.append(f'{s[0]} = OpLoad {f} {s[4]}')
            elif op=='Proceed' or op.startswith('GetIntersection'):
                # A false Proceed ends traversal. Committed type=0 means none.
                # Candidate attributes exist solely to keep unreachable code typed.
                constants.append(f'{s[0]} = OpConstantNull {s[3]}')
            else:raise ValueError('unhandled query '+op)
        elif 'RayQuery' in l:raise ValueError('unhandled query')
        else:out.append(l)
    first=next(i for i,l in enumerate(out) if ' = OpFunction ' in l)
    return out[:first]+constants+out[first:],dict(ops)

def shared_ceiling(types):
    # Local GP102 reports 49152 B. Workgroup arrays use a conservative 16-byte
    # stride for vec3 and sum independently aligned root allocations.
    def size(i):
        t=types[i]
        # Budget a word for a logical flag. Standalone variables below
        # receive a full 16-byte slot. This is an estimate, not a host ABI.
        if t[0]=='OpTypeBool':return 4
        if t[0] in ('OpTypeFloat','OpTypeInt'):return max(4,int(t[1])//8)
        if t[0]=='OpTypeVector':return size(t[1])*(4 if t[2]=='3' else int(t[2]))
        if t[0]=='OpTypeArray' and types[t[2]][0]=='OpConstant':
            return size(t[1])*int(types[t[2]][2],0)
        if t[0]=='OpTypeStruct':return sum((size(m)+15)//16*16 for m in t[1:])
        raise ValueError('unknown shared memory layout '+t[0])
    return sum((size(types[v[1]][2])+15)//16*16 for v in types.values()
               if v[0]=='OpVariable' and v[2]=='Workgroup')

def analyze(file):
    row={'hash':file.stem.split('-')[-1],'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    try:
        validate(file)
        src=dis(file)
        row['stage']=next(l.split()[1] for l in src if 'OpEntryPoint' in l)
        row['fp16']=any('OpCapability Float16' in l for l in src)
        row['query']=any('OpCapability RayQueryKHR' in l for l in src)
        tmp,row['operations']=no_hits(src)
        if row['fp16']:
            asm,row['conversions'],protected=promote(tmp,False)
        else:asm='\n'.join(tmp)+'\n';protected=set()
        output=Path('build/batch')/file.name
        text=output.with_suffix('.spvasm')
        text.write_text(asm)
        call('as','--target-env','spv1.6','--preserve-numeric-ids',text,'-o',output)
        validate(output)
        dst=dis(output)
        if any('RayQuery' in l or 'OpCapability Float16' in l for l in dst):raise ValueError('capability left')
        if interface(src)!=interface(dst):raise ValueError('entry point or decoration changed')
        before,after=parse(src),parse(dst)
        if row['stage']=='GLCompute':
            row['shared_estimate']=shared_ceiling(after)
            if row['shared_estimate']>49152:raise ValueError('GP102 shared memory limit')
        if any(before[i]!=after[i] for i in protected):raise ValueError('buffer layout changed')
        row['converted_sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
        row['validation']='PASS'
    except Exception as e:
        row['validation']='STOP'
        row['reason']=(getattr(e,'stderr',None) or str(e) or type(e).__name__)[:240]
    return row
if __name__=='__main__':
    Path('build/batch').mkdir(exist_ok=True)
    files=sorted(Path('logs/batch').glob('doom-vk-14104-*.spv'))
    assert files
    with ThreadPoolExecutor(4) as pool:
        data=list(pool.map(analyze,files))
    Path('evidence/batch.json').write_text(json.dumps(data,indent=2)+'\n')
    print(Counter((r.get('stage'),r['validation']) for r in data))
    print(Counter(re.sub(r'\d+','N',r['reason'].splitlines()[0]) for r in data if 'reason' in r).most_common(10))
    if any('reason' in r for r in data):raise SystemExit(1)
