"""Test the actual menu, profile and loader selection with simulated GPU records."""
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
import io,os,subprocess,sys,tempfile
sys.path.insert(0,str(Path('tools').resolve()))
import launcher,gpucheck as g,pascal as p

with tempfile.TemporaryDirectory() as folder,redirect_stdout(io.StringIO()):
    root=Path(folder)
    def trial(vendor,mode,status='rt_performance',off=False,supported=True,blocked=False):
        line='GPU 0 | test | PCI '+vendor+':1234 | test\nstatus='+status+'\n'
        if supported:line+='rt_off_available=1\n'
        proc=subprocess.CompletedProcess([],0,stdout=line.encode())
        with patch.object(g,'system_dir',return_value=root),patch.object(g,'verify',return_value='loader'),patch.object(g.subprocess,'run',return_value=proc),patch.object(g,'exports_ok',return_value=True) as checked:
            try:result=g.check(root,root,off=off)
            except RuntimeError:
                assert blocked
                return
            assert not blocked
            assert result==('loader',mode,vendor=='10de')
            assert checked.call_args.args[-1]==mode
            assert 'profile='+mode+'\n' in (root/'evidence'/g.REPORT).read_text()
    for vendor in ['10de','1002','8086']:
        trial(vendor,'native_rt')
        trial(vendor,'rt_off_native',off=True)
        trial(vendor,'native_rt',supported=False)
        trial(vendor,None,off=True,supported=False,blocked=True)
        for off in (False,True):
            trial(vendor,'rt_off',status='rt_off',off=off,supported=False)
    igpu=b'GPU 0 | Radeon 780M | PCI 1002:15bf | integrated\nstatus=rt_performance\nrt_off_available=1\n'
    vega=b'GPU 0 | Radeon | PCI 1002:15e7 | integrated\nstatus=rt_off\n'
    gtx=b'GPU 1 | GTX | PCI 10de:1b06\nstatus=candidate\nrt_off_available=1\n'
    rejected=b'GPU 1 | other | PCI 1234:0000\nstatus=unsupported_vendor\n'
    iris=b'GPU 0 | Iris Xe | PCI 8086:9a49 | integrated\nstatus=rt_off\n'
    arc=b'GPU 1 | Arc | PCI 8086:56a0 | discrete\nstatus=rt_performance\nrt_off_available=1\n'
    navi=b'GPU 0 | Radeon RX 5700 XT | PCI 1002:731f | Vulkan 1.4.315 | driver 8388961\nstatus=rt_off\n'
    fp16=navi+b'rx5000_fp16=1\n'
    for details,off,expected,nvidia in [
            (iris,False,'rt_off',False),(iris+gtx,False,'pascal',True),
            (iris+arc,False,'native_rt',False),(iris+arc,True,'rt_off_native',False),
            (arc.replace(b'discrete',b'integrated')+gtx,False,'pascal',True),
            *((record.replace(b'731f',pci).replace(b'5700 XT',model),off,expected,False)
              for pci,model in [(b'7340',b'5300M'),(b'7340',b'5500 XT'),(b'731f',b'5600M'),
                                (b'731f',b'5700 XT'),(b'731e',b'5700B')]
              for record,expected in [(navi,'rt_off'),(fp16,'rt_off_native')]
              for off in [False,True]),
            (fp16+gtx,True,'rt_off',True),(vega+fp16,False,'rt_off_native',False),
            (fp16.replace(b'1002:',b'10de:'),False,'rt_off',True),
            (fp16.replace(b'731f',b'67df'),False,'rt_off',False),
            (igpu,False,'native_rt',False),(igpu,True,'rt_off_native',False),
            (vega,False,'rt_off',False),(igpu+gtx,False,'pascal',True),
            (gtx+igpu,True,'rt_off',True),(vega+rejected,False,'rt_off',False)]:
        result=subprocess.CompletedProcess([],0,stdout=details)
        with patch.object(g,'verify',return_value='loader'),patch.object(g.subprocess,'run',return_value=result),patch.object(g,'exports_ok',return_value=True):
            assert g.check(root,root,off=off)==('loader',expected,nvidia)
    trial('10de','pascal',status='candidate')
    trial('10de','rt_off',status='candidate',off=True)
    trial('10de',None,status='candidate',off=True,supported=False,blocked=True)
    with patch.object(p,'run',return_value='restored') as run,patch('time.sleep'):
        with patch.object(sys,'argv',['DoomPascal.exe','--rt-off','--no-intro']):
            assert launcher.main()==0
            assert run.call_args.kwargs['off'] and run.call_args.kwargs['no_intro']
        with patch.object(sys,'argv',['DoomPascal.exe','--rt-off','--rt-baseline']),redirect_stdout(io.StringIO()),patch.object(sys,'stderr',io.StringIO()):
            try:launcher.main()
            except SystemExit as ex:assert ex.code==2
            else:raise AssertionError('Conflicting flags accepted')
    p.tr.select('rt_off_native')
    assert p.tr.keep_fp16 and p.tr.raster and p.tr.target==Path('build/off-native')
    v=p.tr.version
    p.tr.select('rt_off')
    assert not p.tr.keep_fp16 and p.tr.raster and p.tr.version!=v
    p.tr.select('pascal')
    assert not p.tr.keep_fp16 and not p.tr.raster
print('PASS Intel/RTX/Radeon/Pascal selection, CLI options, Vulkan 1.2 guard and FP16 cache isolation')
