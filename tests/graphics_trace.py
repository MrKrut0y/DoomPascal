"""After a portable build, run from an isolated Windows checkout with compatible Radeon or Intel graphics."""
import json, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
root=Path.cwd()
sys.path.insert(0,str(root/'tools'))
import pipeline_trace, rtstats

# Two minimal, independently validated stages. Neither reads memory.
def shaders(folder):
    base="""OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint {stage} %main "main" %output
{mode}OpDecorate %output {decoration}
%void = OpTypeVoid
%fn = OpTypeFunction %void
%f = OpTypeFloat 32
%vec = OpTypeVector %f 4
%pointer = OpTypePointer Output %vec
%output = OpVariable %pointer Output
%one = OpConstant %f 1
%color = OpConstantComposite %vec %one %one %one %one
%main = OpFunction %void None %fn
%entry = OpLabel
OpStore %output %color
OpReturn
OpFunctionEnd
"""
    with (folder/'shaders.inc').open('w') as header:
        for name,stage,mode,decoration in [('vert','Vertex','','BuiltIn Position'),
            ('frag','Fragment','OpExecutionMode %main OriginUpperLeft\n','Location 0')]:
            asm=folder/(name+'.spvasm')
            binary=folder/(name+'.spv')
            asm.write_text(base.format(stage=stage,mode=mode,decoration=decoration))
            spv=root/'build/payload/spvtools'
            subprocess.run([spv/'spirv-as.exe','--target-env','vulkan1.3',asm,'-o',binary],check=True)
            subprocess.run([spv/'spirv-val.exe','--target-env','vulkan1.3',binary],check=True)
            words=[str(n) for n, in struct.iter_unpack('<I',binary.read_bytes())]
            header.write('constexpr uint32_t '+name+'[]={'+','.join(words)+'};\n')


def test(folder):
    os.environ.update(LOCALAPPDATA=str(folder),TMP=str(folder),TEMP=str(folder))
    queue=folder/'DoomPascalAlpha1/build/channel-v3'
    queue.mkdir(parents=True)
    exe=folder/'DOOMTheDarkAges.exe'
    shutil.copyfile('build/amd.dll',folder/'amd.dll')
    shutil.copyfile(Path(os.environ['WINDIR'])/'System32/vulkan-1.dll',folder/'vulkan-1_real.dll')
    shaders(folder)
    flags=['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include','-I',folder]
    subprocess.run([*flags,'tests/graphics_probe.cpp','-o',exe],check=True)
    with rtstats.options("rt_off","auto",True,True,True), rtstats.session(queue) as stats:
        subprocess.run([exe,'+r_allowRayTracingOnOlderGPUs','1'],cwd=folder,timeout=45,check=True)
        pid,tick=stats.graphics_log()
        startup={}
        report=pipeline_trace.report(pid,tick,startup)
        assert not startup['incomplete_count'] and not startup['last_errors']
        assert not startup['malformed_lines'] and not startup['first_present']
        assert startup['calls']['vkCreateInstance']==startup['calls']['vkCreateDevice']==1
        assert startup['calls']['vkCreateShaderModule']==2
        assert startup['calls']['vkCreateGraphicsPipelines']==8
        print(json.dumps(report)[:680])
        assert report['started']==report['successful']==report['returned']==8
        assert not report['incomplete_count'] and not report['malformed_lines']
        assert all(len(c['items'])==c['batch']==2 for c in report['recent'])
        for call in report['recent']:
            assert [x['raster']['cull'] for x in call['items']]==[0,2]
            for item in call['items']:
                assert [s['stage'] for s in item['stages']]==['vertex','fragment']
                assert all(s['source']==s['final'] and not s['converted'] for s in item['stages'])
        log=(folder/f'doom-vk-{pid}-{tick}.log').read_text().splitlines()
        assert len({l.split('tid=')[1].split()[0] for l in log if l.startswith('gfx begin ')})==2
        assert pipeline_trace.report(0,0)['status']=='no_graphics_log'
        assert pipeline_trace.report(pid,tick+1)['status']=='log_unavailable'
        print('PASS: batch, thread, stage, raster state and session isolation')

    # Exercise the launcher's report after a short-lived process. It never
    # observes a running game and must still retain the early-exit warning.
    import pascal
    pascal.HOME=queue.parent.parent
    assert (pascal.HOME/'evidence/cpu-063.json').is_file()
    pascal.tr.queue=queue
    pascal.tr.select('rt_off')
    pascal.busy=lambda:False
    subprocess.run([*flags,'tests/graphics_interrupted.cpp','build/libreal.a','-o',exe],check=True)
    def launch(*args):
        child=subprocess.Popen([exe,*args],cwd=folder)
        result=child.wait(timeout=15)
        assert result==0,hex(result & 0xffffffff)
        return child
    with rtstats.options("rt_off","auto",True,True,True), rtstats.session(queue) as stats:
        try:
            pascal.pump(launch,lambda *args:None,lambda:0,0,0,stats)
        except RuntimeError as exc:
            assert 'Direct launch ended early' in str(exc)
        else:
            raise AssertionError('Missing early exit warning')
    raw=(pascal.HOME/'evidence/last-session-063-off.json').read_text()
    data=json.loads(raw)['graphics_pipelines']
    assert data['started']==5 and data['returned']==3
    assert data['rejected']==data['failed']==data['other_results']==data['successful']==1
    assert [x['result'] for x in data['last_nonzero']]==[-8,-2,1000297000]
    assert data['incomplete_count']==1 and data['malformed_lines']==0
    unfinished,=data['incomplete']
    assert unfinished['id']==4 and unfinished['phase']=='driver'
    assert unfinished['items'][0]['subpass']==2
    assert unfinished['items'][0]['stages'][0]['final']==report['recent'][0]['items'][0]['stages'][0]['final']
    assert data['recent'][-1]['id']==5 and data['recent'][-1]['thread']!=unfinished['thread']
    assert str(folder) not in raw and '"module"' not in raw and '"device"' not in raw
    print('PASS: simulated interruption, pending ID 4, last completed ID 5, distinct results and JSON')

    combined='--cpu-rx' in sys.argv
    defines=['-DCPU_RX_INTEGRATION_TEST'] if combined else []
    subprocess.run([*flags,*defines,'tests/startup_interrupted.cpp','build/libreal.a','-o',exe],check=True)
    pascal.tr.select('rt_off_native')
    for pci in ('731e','731f','7340'):
        with rtstats.options("rt_off","auto",True,True,True), rtstats.session(queue) as stats:
            try:
                pascal.pump(lambda:launch(pci),lambda *args:None,lambda:0,0,0,stats)
            except RuntimeError as exc:
                assert 'Direct launch ended early' in str(exc)
            else:
                raise AssertionError('Missing startup exit warning')
        raw=(pascal.HOME/'evidence/last-session-063-off.json').read_text()
        result=json.loads(raw)
        assert result['graphics_pipelines']['started']==0
        trace=result['vulkan_startup']
        assert trace['device_commands']['rx5000_format91']
        cpu=json.loads((pascal.HOME/'evidence/cpu-063.json').read_text())
        assert cpu['phase']=='finished' and cpu['mode'] in ('native_avx2','avx_fallback'),cpu['mode']
        if combined:
            assert cpu['emulated_vpcmpeqd']==1 and cpu['emulated_fma3']==3
            assert cpu['exception_calls']==2 and cpu['avoided_fma_exceptions']==2
            assert not cpu['unsupported'] and not cpu['missing_context_or_operand']
            print('PASS CPU markers and RX format 91 in the same session',pci)
        assert not trace['first_present'] and not trace['truncated']
        assert trace['incomplete_count']==1 and trace['incomplete'][0]['api']=='vkGetSwapchainImagesKHR'
        assert trace['recent'][-1]['api']=='vkCreateSwapchainKHR' and trace['recent'][-1]['result']==0
        assert str(folder) not in raw and 'device=' not in raw
        print(f'PASS: mock RX 5000 ({pci}), requested FP16 retained, pre-shader interruption recorded')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=root/'build') as directory:
        test(Path(directory))
