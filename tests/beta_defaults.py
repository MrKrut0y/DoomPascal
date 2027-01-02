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
    for enabled in (False,True):
        for profile in ['proxy','native','off-native','amd']:
            dll=Path('build/payload')/(profile+'.dll')
            shutil.copyfile(dll,root/'lab.dll')
            with rtstats.options(profile,'auto',False,enabled,True),rtstats.session(queue,native=profile=='native') as stats:
                subprocess.run([game,'+r_allowRayTracingOnOlderGPUs','1'],env=env,cwd=tmp,check=True,timeout=20)
                stats.progress(queue,0)
                assert stats.reads.thread is None
                assert not any(stats.view[rtstats.FREEZE_OFFSET:])
            ev=queue.parent.parent/'evidence'
            assert not (ev/'freeze-064.json').exists()
            last=json.loads((ev/'cpu-064.json').read_text())
            assert last['mode']==('native_avx2' if enabled else 'disabled')
            print('PASS diagnostic off',profile,enabled)
