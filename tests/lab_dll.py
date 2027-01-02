"""Smoke-test all four CPU Lab profiles on the AVX2 laptop without a game."""
from pathlib import Path
import os, sys, subprocess, shutil, tempfile, json
sys.path.insert(0,'tools')
import rtstats
with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    root=Path(tmp)
    env=dict(os.environ,LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    queue=root/'DoomPascalAlpha1/build/channel-v3'
    queue.mkdir(parents=True)
    game=root/'DOOMTheDarkAges.exe'
    other=root/'idTechLauncher.exe'
    subprocess.run(['g++','-std=c++17','-static','tests/lab_dll.cpp','-o',game],check=True)
    shutil.copyfile(game,other)
    shutil.copyfile(Path(env['WINDIR'])/'System32/vulkan-1.dll',root/'vulkan-1_real.dll')
    for profile in ['proxy','native','off-native','amd']:
        dll=Path('build/portable/vulkan-1.dll') if profile=='proxy' else Path('build')/(profile+'.dll')
        shutil.copyfile(dll,root/'lab.dll')
        for target,expected in [(other,'not_attached'),(game,'native_avx2')]:
            with rtstats.options("rt_off","auto",True,True,True), rtstats.session(queue,native=profile=='native') as stats:
                subprocess.run([target,'+r_allowRayTracingOnOlderGPUs','1'],env=env,cwd=tmp,check=True,timeout=20)
                stats.progress(queue,0)
                live=json.loads((queue.parent.parent/'evidence/cpu-064.json').read_text())
                assert live['phase']=='running'
                data=stats.cpu()
                assert data['mode']==expected and not data['emulated_vpcmpeqd'],data
            last=json.loads((queue.parent.parent/'evidence/cpu-064.json').read_text())
            assert all(last[k]==v for k,v in dict(data,phase='finished',present_calls=0).items())
            assert len(last['recent_samples'])==2 and last['session_seconds']>=0
            assert last['min_available_ram_mb'] is not None and last['handler_samples']==0
        print('PASS',profile,'native AVX2 and launcher isolation')
