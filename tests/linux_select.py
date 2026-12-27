"""Check Linux Steam argument routing without a hardware GPU or Steam."""
from pathlib import Path
import os,sys,contextlib,io
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import doompascal as dp
import worker

def gpu(pci,query,fp16):
    caps=dict.fromkeys(dp.REQUIRED,True)
    caps.update(query=query,fp16=fp16)
    return dict(pci=pci,api="1.3.0",features=caps,name='fixture',discrete=True,compiled=True,radv=pci.startswith('1002:'))
gtx=gpu('10de:1b06',False,False)
rtx=gpu('10de:2d04',True,True)
rx=gpu('1002:73a0',True,True)
assert dp.classify(gtx)=='pascal'
old=dict(gtx,features=dict(gtx['features'],pipeline=False,**{'as':False}))
assert dp.classify(old)=='rt_off'
assert dp.classify(dict(old,api='1.2.300')) is None
assert dp.classify(dict(old,features=dict(old['features'],address=False))) is None
assert dp.classify(dict(old,features=dict(old['features'],swapchain=False))) is None
assert dp.classify(dict(old,radv=True,pci='1002:67df'))=='rt_off'
assert dp.classify(dict(gtx,discrete=False)) is None
assert dp.classify(gpu('8086:0001',True,True)) is None
assert dp.classify(gpu('1002:67df',False,False))=='linux_radv'
assert dp.classify(rx)==dp.classify(rtx)=='native_rt'
dp.ROOT=Path(sys.argv[1]).resolve()
for cards,flags,expect in (([old],[],'rt_off'),([old,gtx],[],'pascal'),([gtx],[],'pascal'),([gtx,rtx],[],'native_rt'),([rx],['--rt-baseline'],'baseline')):
    with patch.dict(os.environ,{'SteamAppId':'3017860','VK_INSTANCE_LAYERS':'third','VK_LAYER_PATH':'/original'},clear=True),patch.object(dp,'probe',side_effect=[cards,[dict(gtx,features=rtx['features'])] if expect=='rt_off' else cards]),patch.object(dp.os,'execvpe') as run,patch.object(worker,'check'),patch.object(worker,'launch') as launch,contextlib.redirect_stdout(io.StringIO()):
        dp.run(flags+['--no-intro','--','/a b/proton','app.exe'])
        if expect in ('pascal','rt_off'):
            cmd,env=launch.call_args.args
            assert '+r_allowRayTracingOnOlderGPUs' in cmd and not run.called
        else:
            _,cmd,env=run.call_args.args
            assert '+r_allowRayTracingOnOlderGPUs' not in cmd and not launch.called
        assert cmd[-2:]==['+com_skipIntroVideo','1'] and cmd[0]=='/a b/proton'
        assert env['DOOMPASCAL_PROFILE']==expect and env['VK_INSTANCE_LAYERS']==dp.LAYER+':third'
        assert env['VK_LAYER_PATH'].endswith(':/original') and not os.environ.get('DOOMPASCAL_PROFILE')
print('PASS Pascal, RTX, Radeon, multi-GPU priority, baseline, user layers and argument boundaries')
