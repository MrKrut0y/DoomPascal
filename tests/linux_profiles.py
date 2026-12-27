"""Run after linux/build.py for release and --fixture builds, with Mesa and SPIRV-Tools."""
from pathlib import Path
from unittest.mock import patch
import contextlib,os,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'linux'))
import doompascal as dp
import worker
release,fixture=[Path(p).resolve() for p in sys.argv[1:]]
base=dict(os.environ,VK_DRIVER_FILES='/usr/share/vulkan/icd.d/lvp_icd.json')
with tempfile.TemporaryDirectory() as temp:
    wd=Path(temp)
    subprocess.run(['spirv-as','--target-env','spv1.6',ROOT/'tests/query.comp.spvasm','-o',wd/'query.spv'],check=True)
    for mode,folder,family,pci,edits in (
        ('native_rt',release,None,'10005:0000',None),
        ('native_rt',release,'NAVI21','1002:73a0',2),
        ('baseline',release,'NAVI31','1002:744c',0),
        ('native_rt',release,'NAVI31','1002:744c',2),
        ('rt_off_native',release,'NAVI21','1002:73a0',2),
        ('rt_off_native',release,'NAVI31','1002:744c',2),
        ('rt_off',fixture,None,'10005:0000',2),
        ('pascal',fixture,None,'10005:0000',2)):
        env=dict(base,VK_ADD_LAYER_PATH=str(folder),VK_INSTANCE_LAYERS=dp.LAYER,DOOMPASCAL_PCI=pci,DOOMPASCAL_PROFILE=mode)
        if family:env.update(RADV_FORCE_FAMILY=family,VK_DRIVER_FILES='/usr/share/vulkan/icd.d/radeon_icd.json')
        with patch.dict(os.environ,XDG_CACHE_HOME=temp), (worker.session(mode) if mode in ('pascal','rt_off','rt_off_native') else contextlib.nullcontext()) as sock:
            if sock:env['DOOMPASCAL_WORKER']=sock[0]
            cp=subprocess.run([sys.executable,ROOT/'tests/linux_query.py'],cwd=wd,env=env,text=True,capture_output=True,timeout=40)
            print(family or 'llvmpipe',mode,cp.stderr[-360:],flush=True)
            assert cp.returncode==0 and cp.stdout.count('PASS native')==2,cp.stderr[-700:]
            if edits is None:assert 'device mode=0' in cp.stderr
            else:assert f'modified={edits} failed=0' in cp.stderr
    assert not list(wd.glob('doompascal/run-*'))
print('PASS real Vulkan layer and CPU fixture')
