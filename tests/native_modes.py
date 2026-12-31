"""Integration checks without a real game or a driver."""
from pathlib import Path
import os,sys,tempfile,json
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import pascal as p
orig=Path.cwd()
with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
    home=Path(tmp)
    queue=home/'build/channel-v3'
    def mock(obj,name,**kw):
        return stack.enter_context(patch.object(obj,name,**kw))
    mock(p,'HOME',new=home)
    mock(p,'STATE',new=home/'session.json')
    mock(p.tr,'queue',new=queue)
    mock(p,'locate',return_value=(home/'steam.exe',home))
    mock(p,'processes',return_value={'steam.exe'})
    mock(p,'inspect')
    mock(p,'restore')
    busy=mock(p,'busy')
    mock(p.time,'sleep')
    install=mock(p,'install')
    proc=mock(p.subprocess,'Popen')
    prep=mock(p,'prepare')
    check=mock(p.gpucheck,'check',return_value=('trusted','native_rt',True))
    try:
        for baseline in (True,False):
            busy.side_effect=[False,False,True,False]
            assert p.run('play',no_intro=True,baseline=baseline)=='restored'
            install.assert_called_with(home,'trusted','native_rt',True,fg_guard=False)
            proc.assert_called_with([home/'steam.exe','-applaunch','3017860','+com_skipIntroVideo','1'],cwd=home)
            assert not prep.called and not list(queue.iterdir())
            log='rt-baseline' if baseline else 'rt-performance'
            report=json.loads((home/'evidence'/('063-'+log+'.json')).read_text())
            assert report['mode']==log and report['profile']['modified']==0
        check.return_value=('trusted','pascal',True)
        busy.side_effect=[False]
        try:p.run('play',baseline=True)
        except RuntimeError as exc:assert 'baseline' in str(exc)
        else:raise AssertionError('Baseline on Pascal')
        assert install.call_count==2
    finally:
        os.chdir(orig)
print('PASS native launch flags, no Pascal cache, reports, GTX guard')
