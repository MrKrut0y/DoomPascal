"""Local Vulkan integration only. No game, game installation or account required."""
import subprocess,sys,os,shutil,tempfile,json,hashlib
from pathlib import Path
from unittest.mock import patch
root=Path.cwd()
sys.path[:0]=[str(root/'tools'),str(root/'tests')]
with tempfile.TemporaryDirectory(dir=root/'build') as tmp:
    base=Path(tmp)
    os.environ.update(LOCALAPPDATA=tmp,TMP=tmp,TEMP=tmp)
    import pascal as p, gpucheck
    p.ROOT=base/'payload'
    shutil.copytree(root/'build/payload',p.ROOT)
    lib=p.ROOT/'off-native.dll'
    shutil.copyfile(root/'build/test-only.dll',lib)
    lib.with_suffix('.sha256').write_text(p.digest(lib))
    # The local probe additionally accepts the laptop's 15e7. Never ship this DLL.
    game=base/'Lab Fixture'
    (game/'base').mkdir(parents=True)
    for name in ['common.resources','core.resources']:
        (game/'base'/name).write_bytes(b'fixture')
    # Exercise actual FP16 math and the normal FP32 converter on both stages.
    src=(root/'tests/graphics_trace.py').read_text().split('def test(folder):')[0]
    src=src.replace('OpCapability Shader','OpCapability Shader\nOpCapability Float16')
    src=src.replace('%one = OpConstant %f 1','%h = OpTypeFloat 16\n%x = OpConstant %h 0.5')
    src=src.replace('%color = OpConstantComposite %vec %one %one %one %one','')
    src=src.replace('%entry = OpLabel','%entry = OpLabel\n%sum = OpFAdd %h %x %x\n%one = OpFConvert %f %sum\n%color = OpCompositeConstruct %vec %one %one %one %one')
    exec(src)
    shaders(base)
    import amd_batch,promote
    promote.tools=p.ROOT/'spvtools'
    promote.env='vulkan1.3'
    (base/'verify').mkdir()
    for name in ['vert','frag']:
        row=amd_batch.analyze(base/(name+'.spv'),target=base/'verify')
        print(row,flush=True)
        assert row['validation']=='PASS'
    code=(root/'tests/graphics_probe.cpp').read_text().replace('L"amd.dll"','L"vulkan-1.dll"')
    code=code.replace('VkDevice d{};', '''VkPhysicalDeviceVulkan12Features v12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    v12.shaderFloat16=VK_TRUE; dc.pNext=&v12;
    VkDevice d{};''').replace('puts("PASS:', 'Sleep(2100); puts("PASS:')
    f=base/'probe.cpp'
    f.write_text(code)
    subprocess.run(['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include',f,'-o',game/p.installations.EXE],check=True)
    def files():return {q.relative_to(game):p.digest(q) for q in game.rglob('*') if q.is_file()}
    initial=files()
    opts=dict(selection=(None,game),no_intro=True,off=True)
    try:
        try:p.run('check',**opts)
        except RuntimeError as e:assert 'RX 5000' in str(e)
        else:raise AssertionError('Expected the actual laptop to be ineligible')
        assert initial==files()
        # Exercise the exact same launcher, shader queue, DAL and reporting code with the private probe only.
        def check(root,home,off,lab):
            verified,profile,nvidia=gpucheck.check_real(root,home,off=True,lab=False)
            assert profile=='rt_off' and not nvidia
            return verified,'rt_off_native',False
        gpucheck.check_real=gpucheck.check
        with patch.object(gpucheck,'check',check):
            assert p.run('check',**opts)=='unverified'
            try:p.run('play',confirm=lambda *_:False,**opts)
            except RuntimeError as exc:assert 'cancelled' in str(exc)
            else:raise AssertionError('missing cancellation')
            assert initial==files() and not p.STATE.exists()
            for mode in (1,2,3,4):
                assert p.run('play',confirm=lambda *_:True,lab_mode=mode,**opts)=='restored'
                assert initial==files() and not p.STATE.exists()
                report=json.loads(p.REPORT_PATH.read_bytes())
                print('REPORT',report['experiment'],report['processed'],report['direct_exit'],flush=True)
                x=report['experiment']
                g=report['graphics_pipelines']
                assert report['direct_exit']=='0x00000000' and report['profile']['attached']==1
                assert x['device_id']=='15e7' and x['game_proxy_seen'] and all(x['flags'].values())
                assert x['mode']==mode and x['fp16_modules']==2
                assert g['successful']==8 and not g['incomplete_count'] and g['startup_serial']==(mode>=3)
                assert report['processed']==(2 if mode%2 else 0) and not report['errors']
                if mode==3:assert report['memory_hits']==2
                assert all(stage['converted']==bool(mode%2) for entry in g['recent'] for item in entry['items'] for stage in item['stages'])
                print('PASS MODE',mode,x['precision'],'serial',x['serial'],'converted',report['processed'],'cache',report['memory_hits'],'restored',flush=True)
            assert len(list((p.HOME/'evidence').glob('RX5000-*.json')))==4
    finally:os.chdir(root)
