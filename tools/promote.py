"""Conservative offline widening for captured SPIR-V 1.6 shaders.
Keep the original half type for direct members of decorated blocks.
No live replacement, no claim of numerical equivalence.
"""
from pathlib import Path
import re,subprocess,collections,hashlib,json
tools=Path('build/spvtools')
env='vulkan1.4'
def call(tool,*args):
    return subprocess.run([tools/f'spirv-{tool}.exe',*args],capture_output=True,check=True,text=True,timeout=30,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout
def validate(f):
    call('val','--target-env',env,'--scalar-block-layout',f)
def dis(f):
    return call('dis','--raw-id','--no-header',f).splitlines()
def parse(lines):
    return {s[0]:s[2:] for l in lines if len(s:=l.split())>=3 and s[1]=='='}
def interface(lines):
    return [l.strip() for l in lines if re.search(r'\b(OpDecorate|OpMemberDecorate|OpEntryPoint)\b',l)]
def promote(lines,raygen_only=True):
    defs=parse(lines)
    blocks={s[1] for l in lines if len(s:=l.split())==3 and s[0]=='OpDecorate' and s[2] in ('Block','BufferBlock')}
    if raygen_only and not any('OpEntryPoint RayGeneration' in l for l in lines): raise ValueError('outside raygen family')
    if any('OpCapability RayQuery' in l for l in lines):raise ValueError('query needs lowering first')
    def scalar(width):
        x,=[i for i,v in defs.items() if v==['OpTypeFloat',width]]
        return x
    h=scalar('16');f=scalar('32')
    half={h}|{i for i,v in defs.items() if v[:2]==['OpTypeVector',h]}
    alias={h:f}
    for i in half-{h}:
        alias[i],=[k for k,v in defs.items() if v==['OpTypeVector',f,defs[i][2]]]
    for i,v in defs.items():
        if v[0]=='OpTypeMatrix' and v[1] in half:
            same=[k for k,a in defs.items() if a==['OpTypeMatrix',alias[v[1]],v[2]]]
            if same:alias[i]=same[0]
    protected=set()
    blocks.update(s[1] for l in lines if (s:=l.split()) and s[0]=='OpMemberDecorate' and 'Offset' in s)
    external=set()
    for i in blocks:
        if i in defs and half.intersection(defs[i]):
            protected.add(i)
    # Fail closed if a changed composite escapes local storage or has a physical layout.
    changed=set(half)
    for i,v in defs.items():
        if not changed.intersection(v[1:]):continue
        if v[0]=='OpTypeStruct' and i not in protected:
            if any(l.strip().startswith(f'OpMemberDecorate {i} ') for l in lines):raise ValueError('decorated nested struct')
            changed.add(i)
        if v[0]=='OpTypePointer' and v[1] not in ('Function','Private','Workgroup'):
            if v[1] not in ('PhysicalStorageBuffer','Uniform','StorageBuffer') or v[2] not in half:raise ValueError('external half pointer')
            protected.add(i);external.add(i)
        if v[0] in ('OpTypeArray','OpTypeRuntimeArray'):
            if any(l.strip().startswith(f'OpDecorate {i} ArrayStride') for l in lines):
                protected.add(i);continue
            if v[0]=='OpTypeRuntimeArray':raise ValueError('runtime array without stride')
            changed.add(i)
        if v[0]=='OpTypeMatrix':changed.add(i)
        if v[0]=='OpTypeImage':raise ValueError('half image')
    if any(changed.intersection(defs[i][1:])-half for i in blocks if i in defs):raise ValueError('nested block member')
    types={}
    for i,v in defs.items():
        if v[0] not in ['OpTypePointer','OpTypeFunction']:continue
        if i in protected:continue
        key=tuple(alias.get(x,x) for x in v)
        if key in types:alias[i]=types[key]
        else:types[key]=i
    out=[];copies=0;stores=0
    # Pure floating point modules may declare neither unsigned integers nor GLSL helpers.
    uint=next((i for i,v in defs.items() if v==['OpTypeInt','32','0']),None)
    glsl=next((i for i,v in defs.items() if v==['OpExtInstImport','"GLSL.std.450"']),None)
    vec2=next((i for i,v in defs.items() if v==['OpTypeVector',f,'2']),None)
    # A whole-struct load containing storage-only halves is invalid without
    # arithmetic Float16. Read each field using its original buffer layout.
    extra={};split={};omit=set()
    def declare(key,op):
        if op.startswith('OpConstant None '):raise ValueError('missing index type')
        if key not in extra:extra[key]=f'{key} = {op}'
        return key
    def storage_pointer(a):
        pt=next((k for k,t in defs.items() if t==['OpTypePointer','StorageBuffer',a]),None)
        return pt or declare('%fieldptr'+a[1:],f'OpTypePointer StorageBuffer {a}')
    split_stores={}
    for dest,v in defs.items():
        if v[0]!='OpCopyLogical':continue
        raw=defs[v[2]]
        if v[1] in protected and raw[1] not in protected:
            fields=defs[v[1]]
            if fields!=defs[raw[1]] or fields[0]!='OpTypeStruct':
                raise ValueError('nonmatching aggregate store')
            stores_to=[s[1] for line in lines if len(s:=line.split())==3 and s[0]=='OpStore' and s[2]==dest]
            if len(stores_to)!=1 or defs[defs[stores_to[0]][1]][1]!='StorageBuffer':
                raise ValueError('unexpected composite store destination')
            seq=[]
            for j,a in enumerate(fields[1:]):
                if defs[a][0] not in ('OpTypeVector','OpTypeInt','OpTypeFloat'):raise ValueError('nested storage write')
                idx=declare(f'%idx{j}',f'OpConstant {uint} {j}')
                base=f'%w{dest[1:]}_{j}'
                seq.extend([f'{base}a = OpAccessChain {storage_pointer(a)} {stores_to[0]} {idx}',
                            f'{base}b = OpCompositeExtract {alias.get(a,a)} {v[2]} {j}'])
                if a in half:seq.append(f'{base}c = OpFConvert {a} {base}b')
                seq.append(f'OpStore {base}a {base}'+('c' if a in half else 'b'))
            split_stores[dest]=seq;omit.add(dest)
            continue
        if raw[0]!='OpLoad' or raw[1] not in protected:continue
        ptr=raw[2]
        if len(raw)!=3 or defs[defs[ptr][1]][1]!='StorageBuffer':raise ValueError('unsupported aggregate load')
        source=defs[raw[1]][1:];target=defs[v[1]][1:]
        if len(source)!=len(target) or v[1] in protected:raise ValueError('aggregate type')
        parts=[];seq=[]
        for j,(a,b) in enumerate(zip(source,target)):
            array=defs[a][0]=='OpTypeArray' and defs[a]==defs[b] and defs[defs[a][1]][0] in ('OpTypeInt','OpTypeFloat','OpTypeVector') and defs[a][1] not in half
            if not array and alias.get(a,a)!=alias.get(b,b):raise ValueError('member type')
            if not array and defs[a][0] not in ('OpTypeVector','OpTypeInt','OpTypeFloat'):raise ValueError('nested storage load')
            idx=declare(f'%idx{j}',f'OpConstant {uint} {j}')
            pt=storage_pointer(a)
            base=f'%m{dest[1:]}_{j}'
            seq.extend([f'{base}a = OpAccessChain {pt} {ptr} {idx}',f'{base}b = OpLoad {a} {base}a'])
            if array and a!=b:
                seq.append(f'{base}c = OpCopyLogical {b} {base}b')
                parts.append(base+'c')
            elif a in half:
                seq.append(f'{base}c = OpFConvert {alias[a]} {base}b')
                parts.append(base+'c')
            else:parts.append(base+'b')
        seq.append(f'{dest} = OpCompositeConstruct {v[1]} '+ ' '.join(parts))
        split[v[2]]=seq;omit.add(dest)
    # Raw storage-to-storage copies must retain the original half bits.
    # Keep all loads at the original load site, including for aliasing buffers.
    for dest,v in defs.items():
        if v[0]!='OpLoad' or len(v)!=3 or v[1] not in protected or dest in split:continue
        fields=defs[v[1]]
        if fields[0]!='OpTypeStruct':continue
        uses=[s for line in lines if dest in (s:=line.split())[1:]]
        if len(uses)!=1 or len(uses[0])!=3 or uses[0][0]!='OpStore' or uses[0][2]!=dest:continue
        dst=uses[0][1]
        if any(defs[defs[p][1]]!=['OpTypePointer','StorageBuffer',v[1]] for p in (v[2],dst)):continue
        loads=[];writes=[]
        for j,a in enumerate(fields[1:]):
            if defs[a][0] not in ('OpTypeVector','OpTypeInt','OpTypeFloat'):raise ValueError('nested raw copy')
            idx=declare(f'%idx{j}',f'OpConstant {uint} {j}')
            pt=storage_pointer(a)
            base=f'%direct{dest[1:]}_{j}'
            loads.extend([f'{base}a = OpAccessChain {pt} {v[2]} {idx}',f'{base}b = OpLoad {a} {base}a'])
            writes.extend([f'{base}c = OpAccessChain {pt} {dst} {idx}',f'OpStore {base}c {base}b'])
        split[dest]=loads;split_stores[dest]=writes
    # Declare FP32 types before the first promoted use, even if the original
    # module only declared its first full-width vector later.
    hoist=[i for i,v in defs.items() if v==['OpTypeFloat','32'] or v[:2]==['OpTypeVector',f]]
    hoist.extend(i for i,v in defs.items() if v[0]=='OpTypeMatrix' and v[1] in hoist)
    placed=False
    for line in lines:
        s=line.split()
        if not s or s==['OpCapability','Float16']:continue
        if s[0] in omit:continue
        if s[0]=='OpStore' and s[2] in split_stores:
            out.extend(split_stores[s[2]]);continue
        if s[0] in split:
            out.extend(split[s[0]]);continue
        if len(s)>2 and s[2].startswith('OpType') and not placed:
            out.extend(' '.join([i,'=',*defs[i]]) for i in hoist)
            placed=True
        if s[0] in hoist:continue
        if s[0] in protected or (s[0] in half and protected):
            out.append(line);continue
        if s[0] in alias:continue
        if len(s)>4 and s[2]=='OpLoad' and s[3] in half and defs[s[4]][1] in external:
            temp='%raw'+s[0][1:]
            out.extend([' '.join([temp,*s[1:]]),f'{s[0]} = OpFConvert {alias[s[3]]} {temp}'])
            continue
        if s[0]=='OpStore' and defs[s[1]][1] in external:
            ptr=defs[defs[s[1]][1]]
            if ptr[1] not in ('StorageBuffer','PhysicalStorageBuffer') or defs[s[2]][1]!=ptr[2]:
                raise ValueError('unexpected half store')
            stores+=1
            name=f'%halfstore{stores}'
            out.extend([f'{name} = OpFConvert {ptr[2]} {s[2]}',' '.join([s[0],s[1],name,*s[3:]])])
            continue
        if len(s)>4 and s[2]=='OpFConvert':
            src=defs[s[4]][1];dst=s[3]
            if src in half or dst in half:
                if alias.get(src,src)!=alias.get(dst,dst):raise ValueError('unexpected conversion')
                s[2]='OpCopyObject';copies+=1
        if len(s)>4 and s[2]=='OpBitcast' and (s[3] in half or defs[s[4]][1] in half):
            if not uint or not glsl:raise ValueError('missing half packing types or GLSL import')
            tmp='%pack'+s[0][1:];src=defs[s[4]][1]
            if s[3] in half and alias[s[3]]==vec2:
                out.extend([f'{tmp} = OpBitcast {uint} {s[4]}',f'{s[0]} = OpExtInst {vec2} {glsl} UnpackHalf2x16 {tmp}'])
            elif alias.get(src)==vec2 and vec2:
                out.extend([f'{tmp} = OpExtInst {uint} {glsl} PackHalf2x16 {s[4]}',f'{s[0]} = OpBitcast {s[3]} {tmp}'])
            elif src==h and defs[s[3]]==['OpTypeInt','16','0'] and vec2:
                out.extend([f'{tmp}v = OpCompositeConstruct {vec2} {s[4]} {s[4]}',f'{tmp} = OpExtInst {uint} {glsl} PackHalf2x16 {tmp}v',f'{s[0]} = OpUConvert {s[3]} {tmp}'])
            elif s[3]==h and defs[src]==['OpTypeInt','16','0'] and vec2:
                out.extend([f'{tmp} = OpUConvert {uint} {s[4]}',f'{tmp}v = OpExtInst {vec2} {glsl} UnpackHalf2x16 {tmp}',f'{s[0]} = OpCompositeExtract {f} {tmp}v 0'])
            else:raise ValueError('bitcast touches half')
            continue
        out.append(' '.join(alias.get(x,x) for x in s) if any(x in alias for x in s) or 'OpCopyObject' in s else line)
    if extra:
        first=next(i for i,l in enumerate(out) if ' = OpFunction ' in l)
        out[first:first]=extra.values()
    return '\n'.join(out)+'\n',copies,protected
def run(f):
    validate(f)
    lines=dis(f)
    asm,copies,protected=promote(lines)
    path=Path('build/promoted')/f.name
    path.parent.mkdir(exist_ok=True)
    path.with_suffix('.spvasm').write_text(asm)
    call('as','--target-env','spv1.6','--preserve-numeric-ids',path.with_suffix('.spvasm'),'-o',path)
    validate(path)
    after=dis(path)
    assert not any('OpCapability Float16' in l for l in after)
    assert interface(lines)==interface(after)
    src,dst=parse(lines),parse(after)
    assert all(src[i]==dst[i] for i in protected)
    return dict(file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),stage="RayGeneration",
                converted=copies,protected_blocks=len(protected),validation="PASS")
if __name__=='__main__':
    report=[]
    for f in sorted(Path('logs/samples').glob('*.spv')):
        try: row=run(f)
        except (ValueError,subprocess.CalledProcessError,AssertionError) as e:
            row=dict(file=f.name,validation='STOP',reason=(getattr(e,'stderr',None) or str(e) or 'interface check')[:200])
        report.append(row)
        print(row['file'],row['validation'],row.get('reason',row.get('converted')))
    Path('evidence/promotion.json').write_text(json.dumps(report,indent=2))
    if not report or any(row['validation']!='PASS' for row in report):raise SystemExit(1)
