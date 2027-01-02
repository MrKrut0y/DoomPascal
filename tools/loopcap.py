"""Bound the loops of selected shaders to CAP iterations (Polaris GPU-hang workaround).

This changes shader results for any loop that legitimately runs longer than CAP.

Works on `spirv-dis --raw-id --no-header` lines. No block or edge is added or
removed: only the condition of an existing conditional branch changes, so
dominance, OpPhi operands and the module interface stay as they were.

A loop is capped through a conditional branch that
  - runs on every iteration (its block dominates the back-edge block), and
  - leaves the loop on one side, directly to the merge block or through blocks
    that only branch onward to it.
A module with a loop that has no such branch is refused as a whole.
"""
import hashlib
import promote

CAP=512
# Proxy log ids ("SPV hash=" in the mod log) of the original, unconverted module.
SELECTED=frozenset({
    '4633a8cd', # Fragment shader that reliably reset an RX 580. Fixed by the cap.
    '933fcbcb', # The same shader as the game builds it while the AMD extensions are hidden (modes 1-3).
})

class Refused(ValueError):
    pass

def log_id(data):
    """Same value as the proxy: FNV-1a over the words after the 5-word header."""
    value=2166136261
    for i in range(20,len(data)-3,4):
        value=((value^int.from_bytes(data[i:i+4],'little'))*16777619)&0xffffffff
    return f'{value:08x}'

def opcode(words):
    return words[2] if len(words)>2 and words[1]=='=' else words[0]

class Block:
    def __init__(self,label,start):
        self.label=label;self.start=start;self.body=[] # (line index, words)
    @property
    def terminator(self):return self.body[-1]
    @property
    def merge(self):
        if len(self.body)>1 and self.body[-2][1][0] in ('OpLoopMerge','OpSelectionMerge'):
            return self.body[-2]
    def successors(self):
        w=self.terminator[1]
        if w[0]=='OpBranch':return [w[1]]
        if w[0]=='OpBranchConditional':return [w[2],w[3]]
        if w[0]=='OpSwitch':return [w[2],*w[4::2]]
        return []

def functions(lines):
    result=[];blocks=None;block=None
    for i,line in enumerate(lines):
        w=line.split()
        if not w:continue
        op=opcode(w)
        if op=='OpFunction':blocks={}
        elif op=='OpFunctionEnd':
            if blocks:result.append(blocks)
            blocks=block=None
        elif op=='OpLabel':
            block=blocks[w[0]]=Block(w[0],i)
        elif block is not None:block.body.append((i,w))
    return result

def dominators(blocks):
    """Immediate dominators of the reachable blocks, and their predecessors."""
    entry=next(iter(blocks))
    order=[];seen={entry};stack=[(entry,iter(blocks[entry].successors()))]
    while stack:
        label,rest=stack[-1]
        for n in rest:
            if n not in seen:
                seen.add(n);stack.append((n,iter(blocks[n].successors())));break
        else:
            order.append(label);stack.pop()
    order.reverse()
    number={label:i for i,label in enumerate(order)}
    preds={label:[] for label in blocks}
    for label,b in blocks.items():
        for n in set(b.successors()):preds[n].append(label)
    idom={entry:entry}
    changed=True
    while changed:
        changed=False
        for label in order[1:]:
            new=None
            for p in preds[label]:
                if p not in idom:continue
                if new is None:new=p;continue
                while p!=new:
                    while number[p]>number[new]:p=idom[p]
                    while number[new]>number[p]:new=idom[new]
            if idom.get(label)!=new:idom[label]=new;changed=True
    return idom,preds

def chain(idom,label):
    """label followed by its dominators, up to the entry block."""
    result=[label]
    while idom[result[-1]]!=result[-1]:result.append(idom[result[-1]])
    return result

def leads_out(blocks,target,merge,header):
    seen=set()
    while target!=merge:
        if target==header or target in seen:return False
        seen.add(target)
        b=blocks[target]
        if b.merge or b.terminator[1][0]!='OpBranch':return False
        target=b.terminator[1][1]
    return True

def find_loops(blocks):
    """Yield (header, entries, exit label, leaves-on-true) for every repeating loop."""
    idom,preds=dominators(blocks)
    for header,b in blocks.items():
        if not b.merge or b.merge[1][0]!='OpLoopMerge' or header not in idom:continue
        merge=b.merge[1][1]
        latches=[p for p in preds[header] if p in idom and header in chain(idom,p)]
        if not latches:continue # never branches back: cannot repeat
        common=chain(idom,latches[0])
        for latch in latches[1:]:
            other=set(chain(idom,latch))
            common=[x for x in common if x in other]
        # Blocks that run on every iteration, header first.
        every=common[common.index(header)::-1]
        found={}
        for label in every:
            w=blocks[label].terminator[1]
            if w[0]!='OpBranchConditional' or w[2]==w[3]:continue
            for on_true,target in ((True,w[2]),(False,w[3])):
                if target==merge:found.setdefault('direct',(label,on_true))
                elif leads_out(blocks,target,merge,header):found.setdefault('indirect',(label,on_true))
        if not found:
            raise Refused(f'loop {header}: no conditional exit that runs on every iteration')
        entries=[p for p in preds[header] if p not in latches]
        yield (header,entries,*(found.get('direct') or found['indirect']))

def apply(lines,cap=CAP):
    """Return (lines, number of loops capped). Raises Refused, leaving input untouched."""
    defs={w[0]:w[2:] for l in lines if len(w:=l.split())>2 and w[1]=='='}
    types=[]
    def declare(name,*want):
        found=next((k for k,v in defs.items() if v==list(want)),None)
        if found:return found
        types.append(f'{name} = {" ".join(want)}')
        return name
    loops=[(blocks,loop) for blocks in functions(lines) for loop in find_loops(blocks)]
    if not loops:return list(lines),0
    uint=declare('%loopcap_uint','OpTypeInt','32','0')
    boolean=declare('%loopcap_bool','OpTypeBool')
    pointer=declare('%loopcap_ptr','OpTypePointer','Function',uint)
    types+=[f'%loopcap_zero = OpConstant {uint} 0',
            f'%loopcap_one = OpConstant {uint} 1',
            f'%loopcap_max = OpConstant {uint} {cap}']
    after={};before={};replace={}
    for n,(blocks,(header,entries,exit_label,on_true)) in enumerate(loops):
        name=f'%loopcap{n}';var=name+'_count'
        first=next(iter(blocks.values()))
        after.setdefault(first.start,[]).append(f'{var} = OpVariable {pointer} Function')
        # Restart the count on every way into the loop.
        for label in entries:
            b=blocks[label]
            at=(b.merge or b.terminator)[0]
            before.setdefault(at,[]).append(f'OpStore {var} %loopcap_zero')
        b=blocks[exit_label]
        at,w=b.terminator
        compare,join=('OpUGreaterThanEqual','OpLogicalOr') if on_true else ('OpULessThan','OpLogicalAnd')
        # Nothing may separate a merge instruction from its branch.
        before.setdefault((b.merge or b.terminator)[0],[]).extend([
            f'{name}_old = OpLoad {uint} {var}',
            f'{name}_new = OpIAdd {uint} {name}_old %loopcap_one',
            f'OpStore {var} {name}_new',
            f'{name}_test = {compare} {boolean} {name}_old %loopcap_max',
            f'{name}_cond = {join} {boolean} {w[1]} {name}_test'])
        replace[at]=' '.join([w[0],name+'_cond',*w[2:]])
    start=next(i for i,l in enumerate(lines) if ' = OpFunction ' in l)
    out=[]
    for i,line in enumerate(lines):
        if i==start:out.extend(types)
        out.extend(before.get(i,()))
        out.append(replace.get(i,line))
        out.extend(after.get(i,()))
    return out,len(loops)

def cap(raw,converted,row):
    """Cap a finished conversion in place if its source is listed. Otherwise the
    normal conversion stays. A refusal is final, any other failure is retried."""
    if log_id(raw) not in SELECTED:return
    binary=converted.with_suffix('.capped')
    try:
        # amd_batch.analyze leaves the text it assembled next to the module.
        before=converted.with_suffix('.spvasm').read_text().splitlines()
        lines,count=apply(before)
        if not count:return
        text=converted.with_suffix('.capped.spvasm')
        text.write_text('\n'.join(lines)+'\n')
        promote.call('as','--target-env','spv1.6','--preserve-numeric-ids',text,'-o',binary)
        promote.validate(binary)
        if promote.interface(promote.dis(converted))!=promote.interface(promote.dis(binary)):raise ValueError('interface changed')
        data=binary.read_bytes()
        binary.replace(converted)
        row.update(loops_capped=count,converted_sha256=hashlib.sha256(data).hexdigest())
    except Refused as e:
        row['loop_cap_refused']=str(e)[:240]
        print('Loop cap refused, shader left as it is: '+row['loop_cap_refused'],flush=True)
    except Exception as e:
        row['retry']=True # see translate.convert
        row['loop_cap_failed']=(getattr(e,'stderr',None) or str(e) or type(e).__name__)[:240]
        print('Loop cap failed, shader not capped this time: '+row['loop_cap_failed'],flush=True)
