"""Check Linux Steam argument routing without a hardware GPU or Steam."""
from pathlib import Path
import os,sys,contextlib,io
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import doompascal as dp
import worker
import notice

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
assert dp.classify(gpu('1234:0001',True,True)) is None
arc=gpu('8086:56a0',True,True)
iris=dict(old,pci='8086:9a49',discrete=False,integrated=True)
uhd=dict(iris,pci='8086:3e92')
xe=dict(arc,discrete=False,integrated=True)
assert dp.classify(arc)==dp.classify(xe)=='native_rt'
assert dp.classify(iris)==dp.classify(uhd)=='rt_off'
assert dp.classify(dict(arc,features=gtx['features'])) is None
assert dp.classify(dict(iris,integrated=False)) is None
assert dp.status(dict(iris,api='1.2.0'))=='need_vulkan_1_3'
assert dp.status(dict(iris,features=dict(iris['features'],address=False)))=='need_buffer_device_address'
assert dp.status(dict(arc,features=dict(arc['features'],fp16=False)))=='need_native_fp16'
assert dp.classify(gpu('1002:67df',False,False))=='linux_radv'
assert dp.classify(rx)==dp.classify(rtx)=='native_rt'
apu=dict(rx,pci='1002:15bf',discrete=False,integrated=True)
vega=dict(old,pci='1002:15e7',discrete=False,integrated=True,radv=True)
assert dp.classify(apu)=='native_rt' and dp.classify(vega)=='rt_off'
assert dp.classify(dict(apu,integrated=False)) is None
assert dp.classify(dict(apu,pci='10de:1234')) is None
assert dp.classify(dict(apu,api='1.1.0')) is None
assert dp.classify(dict(vega,api='1.2.0')) is None
assert dp.classify(dict(vega,name='AMD null hardware')) is None
from unittest.mock import mock_open
for raw,expected in [('flags : avx avx2','yes'),('flags : avx','no'),('','unknown'),
                     ('flags : avx2\nflags : avx','no')]:
    with patch.object(Path,'open',mock_open(read_data=raw)):
        assert dp.avx2()==expected
with patch.object(dp.subprocess,'run',side_effect=dp.subprocess.TimeoutExpired('probe',45,stderr=b'probe_stage=vkCreateInstance')):
    try:dp.probe({},False)
    except RuntimeError as error:assert 'vkCreateInstance' in str(error)
    else:raise AssertionError('Expected Vulkan timeout')
dp.ROOT=Path(sys.argv[1]).resolve()
for cards,flags,expect in (
        ([iris],[],'rt_off'),([iris,gtx],[],'pascal'),([iris,arc],[],'native_rt'),
        ([arc],['--rt-off'],'rt_off_native'),([xe],[],'native_rt'),([xe,gtx],[],'pascal'),
        ([apu],[],'native_rt'),([apu],['--rt-off'],'rt_off_native'),
        ([apu,gtx],[],'pascal'),([vega],[],'rt_off'),([rtx],['--rt-off'],'rt_off_native'),([rx],['--rt-off'],'rt_off_native'),([old],[],'rt_off'),([gtx],['--rt-off'],'rt_off'),([old],['--rt-off'],'rt_off'),([old,gtx],[],'pascal'),([gtx],[],'pascal'),([gtx,rtx],[],'native_rt'),([rx],['--rt-baseline'],'baseline')):
    with patch.dict(os.environ,{'SteamAppId':'3017860','VK_INSTANCE_LAYERS':'third','VK_LAYER_PATH':'/original'},clear=True),patch.object(dp,'probe',side_effect=[cards,[dict(cards[0],features=rtx['features'])] if expect=='rt_off' else cards]),patch.object(notice,'start') as check_updates,patch.object(dp.os,'execvpe') as run,patch.object(worker,'check'),patch.object(worker,'launch') as launch,contextlib.redirect_stdout(io.StringIO()):
        with patch.object(dp,'avx2',return_value='no'):
            dp.run(flags+['--no-intro','--','/a b/proton','app.exe'])
        check_updates.assert_called_once_with(dp.VERSION)
        if expect in ('pascal','rt_off','rt_off_native'):
            cmd,env=launch.call_args.args
            assert '+r_allowRayTracingOnOlderGPUs' in cmd and not run.called
        else:
            _,cmd,env=run.call_args.args
            assert '+r_allowRayTracingOnOlderGPUs' not in cmd and not launch.called
        assert cmd[-2:]==['+com_skipIntroVideo','1'] and cmd[0]=='/a b/proton'
        assert env['DOOMPASCAL_PROFILE']==expect and env['VK_INSTANCE_LAYERS']==dp.LAYER+':third'
        assert env['VK_LAYER_PATH'].endswith(':/original') and not os.environ.get('DOOMPASCAL_PROFILE')
for gpu,flags in [(rtx,['--rt-off','--rt-baseline']), (dict(gtx,api='1.2.300'),['--rt-off']), (dict(rx,api='1.2.300'),['--rt-off'])]:
    with patch.dict(os.environ,{'SteamAppId':'3017860'},clear=True),patch.object(dp,'probe',return_value=[gpu]),contextlib.redirect_stdout(io.StringIO()):
        try:dp.run(flags+['--diagnose'])
        except RuntimeError as e:assert 'RT Off' in str(e) or 'Choose either' in str(e)
        else:raise AssertionError('Invalid RT Off request accepted')
print('PASS Intel, Pascal, RTX, Radeon, multi-GPU priority, baseline, user layers and argument boundaries')
