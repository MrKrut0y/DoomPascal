import sys, json, struct
from pathlib import Path
from datetime import datetime
sys.path.insert(0,'tools')
import freeze_loss as fl, rtstats

def event_xml(fields):
    return ('<Event><System><Provider Name="Windows Error Reporting"/><EventID>1001</EventID>'
            '<TimeCreated SystemTime="2026-12-31T15:39:01.7730000Z"/></System><EventData>'
            + fields + '</EventData></Event>')

start=datetime.fromisoformat('2026-12-31T19:27:37+04:00').timestamp()
named='<Data Name="EventName">LiveKernelEvent</Data><Data Name="P1">141</Data><Data Name="P5">2c9c</Data>'
classic=''.join('<Data>'+s+'</Data>' for s in ['private','','LiveKernelEvent','','','141','','','','2c9c'])
for fields in named,classic:
    event=fl.event(event_xml(fields),start,11420)
    assert event==dict(ms=684773,id=1001,provider='WER',live_kernel='141',parameter4_matches_pid=True)
    assert fl.event(event_xml(fields),start+900,11420) is None
    assert fl.event(event_xml(fields.replace('141','999')),start,11420) is None
    assert not fl.event(event_xml(fields),start,1)['parameter4_matches_pid']
assert not fl.classify({'vkQueuePresentKHR':[1,1,0,0,1,-1000001004,0,0]})
view=bytearray(rtstats.LOSS_OFFSET+rtstats.LOSS_BYTES)
assert fl.snapshot(view,0) is None
struct.pack_into('<8q',view,rtstats.LOSS_OFFSET,-1,1,3,33,1,0,0,0)
assert fl.snapshot(view,0) is None
print('PASS named and classic events, timing, filtering, incomplete snapshot, out of date')
if len(sys.argv)>1:
    raw=json.loads(Path(sys.argv[1]).read_text('utf8'))
    loss=fl.classify(raw['totals'])
    assert set(loss['observed_on'])=={'vkWaitForFences','vkGetQueryPoolResults','vkQueueSubmit','vkWaitSemaphores'}
    assert raw['present_errors']==0 and 'first_api' not in loss
    print('PASS historical Freeze Lab 2 report with zero present errors',loss)
