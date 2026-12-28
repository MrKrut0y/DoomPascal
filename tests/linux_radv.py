"""Run on Linux with the Mesa RADV ICD. Never start Steam or submit GPU work."""
from pathlib import Path
import os,sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import doompascal as dp
for family,pci in [('NAVI21','1002:73a0'),('NAVI31','1002:744c')]:
    env=dict(os.environ,RADV_FORCE_FAMILY=family,VK_DRIVER_FILES='/usr/share/vulkan/icd.d/radeon_icd.json')
    before=dp.probe(env,False)[0]
    assert before['features']['pipeline'] and before['features']['query']
    env.update(VK_ADD_LAYER_PATH=str(Path(sys.argv[1]).resolve()),DOOMPASCAL_PROFILE='rt_off_native',
               VK_INSTANCE_LAYERS=dp.LAYER,DOOMPASCAL_PCI=pci)
    assert dp.probe(env,True)[0]['compiled']
    print('PASS native RT pipeline replaced on',family)
for family,pci in [('POLARIS10','1002:67df'),('VEGA10','1002:687f'),('NAVI10','1002:731f')]:
    env=dict(os.environ,RADV_FORCE_FAMILY=family,VK_DRIVER_FILES='/usr/share/vulkan/icd.d/radeon_icd.json')
    before=dp.probe(env,False)[0]
    assert not before['features'].get('pipeline')
    # Verify the real layer converts an RT pipeline on Mesa null hardware.
    layer=Path(sys.argv[1]).resolve()
    off=dict(env,DOOMPASCAL_PCI=before['pci'],DOOMPASCAL_PROFILE='rt_off',
             VK_ADD_LAYER_PATH=str(layer),VK_INSTANCE_LAYERS=dp.LAYER)
    compiled=dp.probe(off,True)[0]
    assert compiled.get('compiled') and all(compiled['features'].get(k) for k in dp.REQUIRED)
    print('PASS RT Off replacement on',family,flush=True)
    options=dp.emulation(env,[before])
    after=dp.probe(options,True)[0]
    print(family,after['pci'],after['features'],after.get('compiled'),flush=True)
    assert after.get('compiled') and not dp.eligible(after)
    with patch.dict(os.environ,env):
        assert dp.run(['--','never-execute'])==2
    # Simulate the corresponding retail board, keep Steam argv and per-game settings.
    initial=dict(before,pci=pci,name='Radeon test')
    good=dict(after,pci=pci,name='Radeon test')
    assert dp.eligible(good) and dp.classify(initial)=='rt_off'
    with patch.dict(os.environ,{'SteamAppId':'3017860'},clear=True),patch('notice.start'),patch('worker.check',side_effect=RuntimeError('no tools')),patch.object(dp,'probe',side_effect=[[initial],[good]]),patch.object(dp.os,'execvpe') as launch:
        dp.run(['--no-intro','--','Steam path','a b','+r_irradianceVolume','1'])
        exe,args,settings=launch.call_args.args
        assert exe=='Steam path' and args[:4]==['Steam path','a b','+r_irradianceVolume','1']
        assert args.count('+r_irradianceVolume')==1 and args[-2:]==['+com_skipIntroVideo','1']
        assert settings['radv_emulate_rt']=='true' and 'radv_emulate_rt' not in os.environ
        assert ('radv_enable_float16_gfx8' in settings)==(family=='POLARIS10')
        assert dp.emulation({},[good])=={}
assert not dp.target(dict(good,pci='1002:744c'))
assert not dp.target(dict(good,radv=False))
print('PASS RADV, AMD device filtering, emulation scope, Steam arguments and skip intro')
