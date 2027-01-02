from pathlib import Path
import shutil
import sys,subprocess,os,json,time,tempfile
sys.path.insert(0,'tools')
import freeze,rtstats
with tempfile.TemporaryDirectory() as folder:
    home=Path(folder)/'DoomPascalAlpha1'
    q=home/'build/channel-v3'
    q.mkdir(parents=True)
    (home/'evidence').mkdir()
    with rtstats.options('rt_off','auto',True,True,True),rtstats.session(q) as stats:
        probe=Path(folder)/'DOOMTheDarkAges.exe'
        shutil.copyfile('build/freeze_probe.exe',probe)
        proc=subprocess.Popen([probe],env={**os.environ,'LOCALAPPDATA':folder})
        try:
            time.sleep(12)
            assert proc.poll() is None
            path=next((home/'evidence').glob('freeze-064.json'))
            data=json.loads(path.read_text())
            assert data['attached']==1 and data['present']==20000
            assert data['totals']['vkGetFenceStatus'][2]==8000
            assert data['totals']['vkWaitForFences'][3]==8000
            assert data['totals']['vkQueueSubmit2KHR'][5]==-4
            loss=data['device_lost']
            assert loss['first_api']=='vkQueueSubmit2KHR' and loss['thread']>0
            assert loss['query_lost']==24 and loss['query_backoffs']==20
            assert data['totals']['vkGetQueryPoolResults'][0:5:2]==[26,1,24]
            assert len(loss['recent'])==64 and all(r[1]=='vkQueuePresentKHR' for r in loss['recent'])
            assert data['loss_window'] and data['windows_gpu_events'] is not None
            assert data['tail'][-1]['active'][0][0]=='vkAcquireNextImageKHR'
            assert data['slot_overflow']==data['monitor_errors']==0
            assert not data['finished']
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait()
    final=json.loads(path.read_text())
    assert final['game_exit']==f'0x{proc.returncode & 0xffffffff:08X}'
    assert final['finished'] and final['stalls'] and final['tail'][-1]['active'][0][1]>8000
    samples=final['pauses'][0]['activity']
    print('Recorded wait samples',samples[:2])
    assert any(s.get('threads',0)>=2 and 'cpu_ms' in s and 'read_bytes' in s for s in samples)
    assert any('waits' in s for s in samples)
    assert any(s.get('present_thread') for s in final['tail'])
    assert folder not in path.read_text()
    print('PASS: 20k presents, 8 workers, 8k polls, 8k timeouts, alias, device lost, live snapshot, stalled call survived process kill')
