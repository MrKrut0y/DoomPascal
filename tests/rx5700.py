"""Run in a Windows build tree with the MinGW import library and Vulkan headers."""
from pathlib import Path
import json,os,shutil,subprocess,sys,tempfile,time
sys.path.insert(0,str(Path('tools').resolve()))
import pascal,pipeline_trace,rtstats

def test(folder):
    os.environ.update(LOCALAPPDATA=str(folder),TEMP=str(folder),TMP=str(folder))
    pascal.HOME=folder/'DoomPascalAlpha1'
    pascal.tr.select('rt_off_native')
    queue=pascal.HOME/'build/channel-v3'
    queue.mkdir(parents=True)
    (pascal.HOME/'evidence').mkdir()
    report=pascal.HOME/'evidence/last-session-off.json'
    exe=folder/'DOOMTheDarkAges.exe'
    shutil.copyfile(Path(os.environ['WINDIR'])/'System32/vulkan-1.dll',folder/'vulkan-1_real.dll')
    subprocess.run(['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include',
                    'tests/rx5700_startup.cpp','build/libreal.a','-o',exe],check=True)
    with rtstats.session(queue) as stats:
        child=subprocess.Popen([exe],cwd=folder)
        try:
            for _ in range(200):
                assert child.poll() is None
                if pascal.off_snapshot(stats,30,18,2,0,0,0,0):
                    data=json.loads(pascal.REPORT_PATH.read_bytes())
                    if 'incomplete' not in data['graphics_pipelines']:
                        time.sleep(.05);continue
                    phases=[call['phase'] for call in data['graphics_pipelines']['incomplete']]
                    if phases.count('waiting')==15 and phases.count('driver')==1:break
                time.sleep(.05)
            else:raise AssertionError('no 16-thread snapshot')
            assert len(data['graphics_pipelines']['in_driver'])==1 and len(data['graphics_pipelines']['waiting'])==15
            assert len(data['vulkan_startup']['incomplete'])==16
            print('PASS: 16 pending calls, 1 in driver + 15 waiting',flush=True)
            assert data['phase']=='startup' and data['preloaded']==18
            assert data['graphics_pipelines']['startup_serial']
            assert data['vulkan_startup']['truncated']
            ring=data['first_frame']
            assert ring['counts']['vkCreateImage']==1 and ring['counts']['vkCreateGraphicsPipelines']==16
            assert len(ring['open_calls'])==16 and not ring['lost_thread_calls']
            assert len({row['thread'] for row in ring['open_calls']})==16
            assert data['vulkan_startup']['calls']['vkCreateGraphicsPipelines']==16
            assert data['vulkan_startup']['incomplete_count']==16
            (folder/'resume').touch()
            assert child.wait(12)==0
            trace={}
            graphics=pipeline_trace.report(*stats.graphics_log(),trace)
            assert graphics['parallel_resumed'] and graphics['failed']==2 and graphics['successful']==30
            assert not graphics['malformed_lines'] and not trace['malformed_lines']
            assert trace['incomplete_count']==0 and graphics['incomplete_count']==0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    trace=pipeline_trace.Startup()
    list(trace.read(['conversion begin tid=4 source=7a403996\n',
                     'conversion begin tid=6 source=98cd0d1d\n',
                     'conversion driver tid=6 source=98cd0d1d\n']))
    summary=trace.finish()['shader_conversions']
    assert [r['phase'] for r in summary['pending']]==['translation','driver']
    list(trace.read(['conversion end tid=6 source=98cd0d1d result=0\n',
                     'conversion failed tid=4 source=7a403996\n']))
    assert trace.finish()['shader_conversions']==dict(created=1,failed=1,pending_count=0,pending=[])
    print('PASS live startup snapshot, reserved log entries and shader conversion diagnostics')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:test(Path(tmp))
