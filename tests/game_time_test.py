import sys,struct,os,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'tools')
import game_time as gt, rtstats

def check_marks():
    c=gt.Comparison(10)
    c.mark(1)
    c.mark(13.5)
    assert c.results[-1]['relative_speed']==0.8
    c.mark(19)
    c.poll(20,False)
    assert c.pending is None and c.cancelled==1
    with patch.object(gt.user,'RegisterHotKey',return_value=0):
        c.poll(21,True)
        assert not c.active and c.status=='hotkey_unavailable'
    # Windows hotkey message times may wrap after 49.7 days.
    c=gt.Comparison(10)
    with patch.object(gt.user,'RegisterHotKey',return_value=1),patch.object(gt.user,'UnregisterHotKey') as unreg:
        c.poll(0,True)
        def peek(m,*args):
            if not stamps:return 0
            m._obj.time=stamps.pop(0)
            m._obj.wParam=gt.ID
            return 1
        with patch.object(gt.user,'PeekMessageW',side_effect=peek),patch.object(gt.kernel,'GetTickCount',return_value=100):
            stamps=[(100-500)&0xffffffff]
            c.poll(2,True)
            stamps=[100]
            c.poll(14,True)
        c.poll(16,False)
        assert c.results[-1]['wall_seconds']==12.5 and unreg.call_count==1

def check_session():
    with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
        queue=Path(tmp)/'build/channel-v3'
        queue.mkdir(parents=True)
        with patch.object(rtstats,'game_activity',return_value=((15,60),True)),rtstats.session(queue) as s:
            words=[0]*302
            words[0]=3
            struct.pack_into('<Q',s.view,8,1)
            offset=rtstats.LOG_OFFSET+rtstats.LOG_ID.size
            rtstats.CPU.pack_into(s.view,offset,*words)
            s.track_window(2)
            words[20:24]=[320000,0,5000,s.frequency//100]
            words[287:297]=[4000,2,2,1,1,0,s.frequency*3//4,222,10,3]
            rtstats.CPU.pack_into(s.view,offset,*words)
            s.track_window(3)
            row=s.intervals[-1]
            assert row['extended_fma_links']==222 and row['chains_over_16']==10
            assert row['sampled_handler_us']==2 and row['estimated_handler_cores']==0.64
            assert row['present_gaps_ms']['ge250']==1 and row['long_interval_seconds']==0.75
            assert row['presents_per_second']==0 and row['sampled_chain_replays']==4000
            s.track_window(4)
            assert s.intervals[-1]['estimated_handler_cores'] is None
            assert s.active_stall_seconds==1
            with patch.object(rtstats,'game_activity',return_value=((15,60),False)):
                for t in range(5,135):s.track_window(t)
            assert len(s.intervals)==120 and not any(w['foreground'] for w in s.intervals)
            assert len(s.groups.foreground)==2
        report=json.loads((queue.parent.parent/'evidence/cpu-064.json').read_text())
        assert report['game_time']['intervals']==[] and report['game_time']['status']=='disabled'
        assert report['pacing']['no_present_with_emulation_seconds']==1
        assert report['pacing']['foreground_seconds']==2
        assert report['memory_by_foreground_load']['all']['seconds']==2
        assert len(report['foreground_windows'])==2

check_marks()
check_session()
print('PASS reference, timer rollover, focus loss, shortcut unavailable, handler estimates and foreground stalls')
