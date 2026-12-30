from pathlib import Path
import json,os,sys,tempfile,struct
from unittest.mock import patch
sys.path.insert(0,'tools')
import freeze,freeze_system as fs,rtstats,launcher,installations,pascal

def test_history():
    h=freeze.History()
    for i,kind in enumerate(['foreground','minimized','background','unknown']):
        t=i*20000
        assert not h.update(t,100+i,kind,{},i)
        for j in range(1,10):
            assert h.update(t+j*1000,100+i,kind,{},i+1)==(j==8)
        assert h.open['present_errors']==1
        assert h.open['duration_ms']==9000
    h.update(71000,120,'foreground',{},4)
    assert all(x['resumed'] for x in h.episodes)
    assert [v['kind'] for v in h.episodes]==['foreground_pause','minimized_seen','focus_lost','unknown']
    for n in range(1,11000):
        h.update(71000+1000*n,120+n,'foreground',dict(ram_available=22000-n,game_private=n),4)
    assert h.low['ram_available']==11001 and h.high['game_private']==10999 and h.count==4
    print('PASS 3 hours simulated, four kinds of pause, resumed display and memory trend')

def test_live():
    mem=fs.memory(os.getpid())
    assert mem['game_ram']>0 and mem['ram_total']>=mem['ram_available']>0
    assert mem['commit_limit']>=mem['commit_used'] and mem['pagefile_total']>=mem['pagefile_used']
    print('Windows MiB',mem)
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)
        with rtstats.session(home) as stats:
            r=freeze.Recorder(stats,home)
            start=r.start
            struct.pack_into('<3Q',stats.view,0,1,40,0)
            rtstats.LOG_ID.pack_into(stats.view,rtstats.LOG_OFFSET,os.getpid(),123)
            offset=freeze.GPU_OFFSET
            freeze.GPU.pack_into(stats.view,offset,2,start,6144<<20,4987<<20,5390<<20,2)
            with patch.object(fs,'window_state',return_value='foreground'),patch.object(freeze,'tick',return_value=start):
                r.sample()
            with patch.object(fs,'window_state',return_value='minimized'),patch.object(freeze,'tick',return_value=start+8100):
                r.sample()
            live=json.loads(r.path.read_bytes())
            assert live['pauses'][0]['kind']=='minimized_seen'
            assert live['memory_min']['gpu_headroom']==403
            assert live['tail'][-1]['memory']['gpu_age_ms']==8100
            assert not live['finished']
            freeze.GPU.pack_into(stats.view,offset,3,start,6144<<20,0,0,2)
            assert not freeze.video_memory(stats.view,start)
            freeze.GPU.pack_into(stats.view,offset,4,start,6144<<20,0,0,2)
            assert 'gpu_used' not in freeze.video_memory(stats.view,start)
            struct.pack_into('<3Q',stats.view,0,1,43,0)
            with patch.object(freeze,'tick',return_value=start+9900):r.sample(final=True)
            final=json.loads(r.path.read_bytes())
            assert final['finished'] and final['pauses'][0]['resumed'] and final['successful_presents']==43
            assert tmp not in r.path.read_text() and 'title' not in r.path.read_text()
    print('PASS live file, missing and stale GPU values, final snapshot, 6 GiB fixture')

def test_menu():
    selection=(None,Path('X:/Example/DOOM'))
    for args,keys in [([],['3','1']),(['--game-dir','X:/Example/DOOM'],[]),(['--direct'],[]),(['--steam'],[]),(['--xbox'],[])]:
        with patch.object(sys,'argv',['freeze']+args),patch('builtins.input',side_effect=keys), \
             patch.object(sys.stdout,'isatty',return_value=False),patch.object(pascal,'locate',return_value=(None,None)), \
             patch.object(launcher,'choose_folder',return_value=selection),patch.object(installations,'selection',return_value=selection), \
             patch.object(pascal,'run',return_value='restored') as play:
            assert launcher.main()==0
            a=play.call_args.kwargs
            assert a['off'] and a['no_intro'] and a['confirm'] is launcher.confirm_build
            if len(args)==1:assert a['mode']==args[0][2:]
            else:assert a['selection']==selection
    with patch.object(sys,'argv',['freeze']),patch('builtins.input',return_value='2'), \
         patch.object(sys.stdout,'isatty',return_value=False),patch.object(pascal,'locate',return_value=selection), \
         patch.object(pascal,'run',return_value='restored') as play:
        assert launcher.main()==0 and not play.call_args.kwargs['off']
    print('PASS manual folder, direct, Steam, Xbox and confirmation')
test_history()
test_live()
test_menu()
