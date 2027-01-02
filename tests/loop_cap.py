"""The loop cap on hand-written CFG shapes: spirv-val, then a tiny CFG interpreter. Then slimming.
usage: python tests/loop_cap.py <folder with spirv-as, spirv-dis, spirv-val, spirv-opt>
"""
from pathlib import Path
from unittest.mock import Mock,patch
import hashlib,os,subprocess,sys,tempfile
root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root/'tools'))
import promote,loopcap,slim,translate
promote.tools=Path(sys.argv[1]).resolve()
promote.env='vulkan1.3'

HEAD='''OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint Fragment %main "main"
OpExecutionMode %main OriginUpperLeft
%void = OpTypeVoid
%fn = OpTypeFunction %void
%bool = OpTypeBool
%true = OpConstantTrue %bool
%false = OpConstantFalse %bool
%main = OpFunction %void None %fn
%entry = OpLabel
'''
TAIL='OpReturn\nOpFunctionEnd\n'
def loop(body,merge='%m',cont='%c'):
    return f'%h = OpLabel\nOpLoopMerge {merge} {cont} None\n'+body

# name: (body, label of the back-edge block)
SHAPES={
 'while_exit':('OpBranch %h\n'+loop('OpBranch %x\n')+'''%x = OpLabel
OpBranchConditional %true %b %m
%b = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
 'header_conditional':('OpBranch %h\n'+loop('OpBranchConditional %true %b %m\n')+'''%b = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
 'do_while':('OpBranch %h\n'+loop('OpBranch %c\n')+'''%c = OpLabel
OpBranchConditional %true %h %m
%m = OpLabel
''','%c'),
 'exit_on_true':('OpBranch %h\n'+loop('OpBranchConditional %false %m %b\n')+'''%b = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
 'two_entries':('''OpSelectionMerge %h None
OpBranchConditional %true %a %h
%a = OpLabel
OpBranch %h
'''+loop('OpBranchConditional %true %b %m\n')+'''%b = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
 'trampoline_break':('OpBranch %h\n'+loop('OpBranch %x\n')+'''%x = OpLabel
OpSelectionMerge %j None
OpBranchConditional %false %brk %j
%brk = OpLabel
OpBranch %m
%j = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
 'nested':('OpBranch %h\n'+loop('OpBranchConditional %true %b %m\n')+'''%b = OpLabel
OpBranch %h2
%h2 = OpLabel
OpLoopMerge %m2 %c2 None
OpBranchConditional %true %b2 %m2
%b2 = OpLabel
OpBranch %c2
%c2 = OpLabel
OpBranch %h2
%m2 = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''','%c'),
}
REFUSED={
 'break_only_sometimes':'OpBranch %h\n'+loop('OpBranch %x\n')+'''%x = OpLabel
OpSelectionMerge %j None
OpBranchConditional %true %y %j
%y = OpLabel
OpSelectionMerge %k None
OpBranchConditional %false %brk %k
%brk = OpLabel
OpBranch %m
%k = OpLabel
OpBranch %j
%j = OpLabel
OpBranch %c
%c = OpLabel
OpBranch %h
%m = OpLabel
''',
 'no_exit':'OpBranch %h\n'+loop('OpBranch %c\n')+'''%c = OpLabel
OpBranch %h
%m = OpLabel
''',
}
ONCE='OpBranch %h\n'+loop('OpBranch %m\n')+'''%c = OpLabel
OpBranch %h
%m = OpLabel
'''

def build(folder,name,body):
    text=folder/(name+'.spvasm');binary=folder/(name+'.spv')
    text.write_text(HEAD+body+TAIL)
    promote.call('as','--target-env','spv1.6',text,'-o',binary)
    promote.validate(binary)
    return binary,promote.dis(binary)

def run(lines,limit=10000):
    """Execute main. Returns how often each block ran."""
    values={};blocks=loopcap.functions(lines)[0];visits={}
    for l in lines:
        w=l.split()
        if len(w)>2 and w[2] in ('OpConstantTrue','OpConstantFalse'):values[w[0]]=w[2]=='OpConstantTrue'
        if len(w)>4 and w[2]=='OpConstant':values[w[0]]=int(w[4])
    label=next(iter(blocks))
    for _ in range(limit):
        visits[label]=visits.get(label,0)+1
        for _,w in blocks[label].body:
            op=loopcap.opcode(w)
            if op=='OpStore':values[w[1]]=values[w[2]]
            elif op=='OpLoad':values[w[0]]=values[w[4]]
            elif op=='OpIAdd':values[w[0]]=values[w[4]]+values[w[5]]
            elif op=='OpULessThan':values[w[0]]=values[w[4]]<values[w[5]]
            elif op=='OpUGreaterThanEqual':values[w[0]]=values[w[4]]>=values[w[5]]
            elif op=='OpLogicalAnd':values[w[0]]=values[w[4]] and values[w[5]]
            elif op=='OpLogicalOr':values[w[0]]=values[w[4]] or values[w[5]]
        w=blocks[label].terminator[1]
        if w[0]=='OpReturn':return visits
        label=w[1] if w[0]=='OpBranch' else w[2] if values[w[1]] else w[3]
    raise AssertionError('did not terminate')

def named(lines,binary):
    """raw id for each source label: blocks keep their order through assembly."""
    source=binary.with_suffix('.spvasm').read_text().split('\n')
    names=[l.split()[0] for l in source if l.endswith('= OpLabel')]
    return dict(zip(names,loopcap.functions(lines)[0]))

with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp);cap=5
    for name,(body,latch) in SHAPES.items():
        binary,lines=build(tmp,name,body)
        out,count=loopcap.apply(lines,cap)
        assert count==(2 if name=='nested' else 1),(name,count)
        assert promote.interface(lines)==promote.interface(out),name
        result=tmp/(name+'-capped.spv')
        result.with_suffix('.spvasm').write_text('\n'.join(out)+'\n')
        promote.call('as','--target-env','spv1.6','--preserve-numeric-ids',result.with_suffix('.spvasm'),'-o',result)
        promote.validate(result)
        after=promote.dis(result);visits=run(after);ids=named(after,binary)
        back=visits[ids[latch]]
        assert back==(cap+1 if name=='do_while' else cap),(name,back)
        if name=='nested':assert visits[ids['%c2']]==cap*cap,visits
        print(name,'capped',count,'back edges',back)
    for name,body in REFUSED.items():
        binary,lines=build(tmp,name,body)
        try:loopcap.apply(lines,cap)
        except loopcap.Refused as e:print(name,'refused:',e)
        else:raise AssertionError(name)
    binary,lines=build(tmp,'once',ONCE)
    assert loopcap.apply(lines,cap)==(lines,0)
    print('once: never branches back, unchanged')

    # Through the converter: only listed modules change.
    binary,_=build(tmp,'module-while',SHAPES['while_exit'][0])
    refused,_=build(tmp,'module-refused',REFUSED['no_exit'])
    os.chdir(tmp)
    (tmp/'queue').mkdir()
    translate.select('rt_off')
    for folder in (translate.cache,translate.target):folder.mkdir(parents=True)
    def convert(source,forget=True):
        if forget:translate.known.clear()
        raw=source.read_bytes();request=tmp/'queue/1-1-1.request';request.write_bytes(raw)
        row=translate.process(request)
        assert row['validation']=='PASS',row
        assert row['converted_sha256']==hashlib.sha256(request.with_suffix('.output').read_bytes()).hexdigest()
        return row
    plain=convert(binary)
    assert 'loops_capped' not in plain
    loopcap.SELECTED=frozenset(loopcap.log_id(f.read_bytes()) for f in (binary,refused))
    row=convert(binary)
    assert row['loops_capped']==1 and row['converted_sha256']!=plain['converted_sha256'],row
    row=convert(refused)
    assert row['loop_cap_refused'] and 'loops_capped' not in row,row
    assert convert(refused,forget=False)['cached']
    print('converter: listed, unlisted and refused modules PASS')

    # An unexpected failure is used once, never from the cache.
    call=promote.call
    for error in (subprocess.CalledProcessError(1,'spirv-as',stderr='broken'),subprocess.TimeoutExpired('spirv-as',30),PermissionError('locked')):
        def failing(tool,*args):
            if tool=='as' and str(args[-1]).endswith('.capped'):raise error
            return call(tool,*args)
        promote.call=failing
        row=convert(binary)
        promote.call=call
        assert row['loop_cap_failed'] and row['converted_sha256']==plain['converted_sha256'],row
        # The same check as pascal.prepare and preload.candidates.
        assert row['version']!=translate.version
        row=convert(binary,forget=False)
        assert row['loops_capped']==1 and not row.get('cached'),row
        assert convert(binary,forget=False)['cached']
    print('failed cap is retried PASS')

    slim.STALL={loopcap.log_id(binary.read_bytes())}
    assert convert(binary)['slimmed'] and convert(binary,forget=False)['cached']
    def failing(tool,*args):
        if tool=='opt':raise subprocess.CalledProcessError(1,'spirv-opt',stderr='broken')
        return call(tool,*args)
    promote.call=failing
    translate.known.clear()
    request=tmp/'queue/1-1-2.request';request.write_bytes(binary.read_bytes())
    row=translate.process(request)
    promote.call=call
    assert row['validation']=='STOP' and row['optional'] and request.with_suffix('.failed').exists()
    assert convert(binary,forget=False)['slimmed']
    print('slimming PASS')

    # The proxy keeps the original then, so the session must not end as a failed conversion.
    import pascal
    translate.queue=tmp/'session';translate.queue.mkdir()
    translate.logfile.parent.mkdir(exist_ok=True)
    def session(row):
        stats=Mock()
        stats.presents.return_value=1
        stats.graphics_log.return_value=(0,0)
        stats.lab.return_value=dict(game_proxy_seen=True,startup_watch={})
        stats.finish.return_value=dict(attached=1,present=1)
        with patch.object(translate,'process',return_value=row),patch.object(pascal,'save_lab') as save,\
             patch.object(pascal,'game_running',side_effect=[True,False]),patch.object(pascal.pipeline_trace,'report',return_value={}):
            def launch():translate.queue.joinpath('1-1-1.request').write_bytes(b'x')
            try:pascal.pump(launch,lambda *args:None,lambda:0,0,0,stats)
            finally:assert save.call_args.args[0]['errors']==int(not row.get('optional'))
    session(row)
    try:session(dict(row,optional=False))
    except RuntimeError as e:assert 'Shader conversion failed' in str(e)
    else:raise AssertionError('conversion error ignored')
    print('failed slimming keeps the session PASS')

    # A changed cap or slimming invalidates raster conversions only.
    source=tmp/'tools';source.mkdir()
    for name in ('amd_batch.py','loopcap.py','slim.py'):
        source.joinpath(name).write_bytes(translate.source.joinpath(name).read_bytes())
    translate.source=source
    def keys():
        result=[]
        for profile in ('rt_off','pascal'):translate.select(profile);result.append(translate.version)
        return result
    first=keys()
    for name in ('loopcap.py','slim.py'):
        with source.joinpath(name).open('ab') as f:f.write(b'#')
        second=keys()
        assert first[0]!=second[0] and first[1]==second[1],name
        first=second
    print('cache key PASS')
    os.chdir(root)
