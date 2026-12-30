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
    with rtstats.session(q) as stats,freeze.watch(stats,home):
        probe=Path(folder)/'DOOMTheDarkAges.exe'
        shutil.copyfile('build/freeze_probe.exe',probe)
        proc=subprocess.Popen([probe],env={**os.environ,'LOCALAPPDATA':folder})
        try:
            time.sleep(12)
            assert proc.poll() is None
            path=next((home/'evidence').glob('Freeze*.txt'))
            data=json.loads(path.read_text())
            assert data['attached']==1 and data['present']==20000
            assert data['totals']['vkGetFenceStatus'][2]==8000
            assert data['totals']['vkWaitForFences'][3]==8000
            assert data['totals']['vkQueueSubmit2KHR'][5]==-4
            assert data['tail'][-1]['active'][0][0]=='vkAcquireNextImageKHR'
            assert data['slot_overflow']==data['monitor_errors']==0
            assert not data['finished']
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait()
    final=json.loads(path.read_text())
    assert final['finished'] and final['stalls'] and final['tail'][-1]['active'][0][1]>8000
    samples=final['pauses'][0]['activity']
    print('Recorded wait samples',samples[:2])
    assert any(s.get('threads',0)>=2 and 'cpu_ms' in s and 'read_bytes' in s for s in samples)
    assert any('waits' in s for s in samples)
    assert any(s.get('present_thread') for s in final['tail'])
    assert folder not in path.read_text()
    print('PASS: 20k presents, 8 workers, 8k polls, 8k timeouts, alias, device lost, live snapshot, stalled call survived process kill')
