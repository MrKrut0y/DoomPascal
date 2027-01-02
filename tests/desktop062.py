"""Offline desktop smoke test. Never launches a game, opens a URL or reads the real log folder."""
import ctypes,io,json,os,sys,tempfile,time,zipfile
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'tools'))
import tkinter as tk
import launcher as api,desktop,issue_report as report,pipeline_trace

def wait():
    start=time.monotonic()
    while win.busy or win.refreshing:
        root.update()
        assert time.monotonic()-start<35
        time.sleep(.02)
    root.update()

calls=[]
def simulate(act,notify,**kw):
    if act=='play':
        calls.append((kw['no_intro'],kw['off']))
        notify('vk_log',432,9800)
        notify('running',18,12,0)
    winpath.write_text('GPU 0 | Other | PCI 1002:15e7 | Vulkan 1.3.260 | driver 7 | integrated\nstatus=rt_off\n'
        'GPU 1 | AMD Radeon RX 5700 | PCI 1002:731f | Vulkan 1.3.260 | driver 8388887\n'
        'status=rt_off\nrx5000_fp16=1\nvram_mib=8192\nselected=GPU 1\nprofile=rt_off_native\n'
        'preflight=candidate\navx2=yes\ncpu_support=avx2\nloader_api=1.3.250\n'
        'user=PrivateName\nprobe_reason=C:\\Users\\PrivateName\n',encoding='utf8')
    if act=='diagnose':return 'candidate'
    stats.write_text(json.dumps(dict(version=api.pascal.gpucheck.VERSION,processed=386,profile=dict(present=140),
        direct_exit='0x00000000',errors=0,local='C:\\Users\\PrivateName',
        graphics_pipelines=dict(successful=1145,failed=0),vulkan_startup=dict(device_commands=counts,
        last_errors=[dict(api='vkCreateDevice',result=-7),dict(api='C:/PrivateName',result=-1)]))))
    return 'restored'

with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
    p=api.pascal
    home=Path(tmp)
    evidence=home/'evidence'
    evidence.mkdir()
    stats=evidence/'last-session-064-off.json'
    stats.write_text('{"version":"0.6.4-beta","processed":9999}')
    winpath=evidence/p.gpucheck.REPORT
    trace=pipeline_trace.Startup()
    list(trace.read(['rx5000 fmt91 adjusted=1 game=1\n','present result=-1000001004\n','swapchain size=1 result=0 w=1\n']))
    counts=trace.finish()['device_commands']
    assert counts['out_of_date']==counts['recreated']==1 and counts['rx5000_format91']
    test=report.Run(home,'0.6.4-beta',winpath.name,'Steam',True,False)
    simulate('diagnose',None)
    assert 'processed' not in test.collect('test')
    stub=lambda *args,**kw:stack.enter_context(patch.object(*args,**kw))
    stub(p,'HOME',home)
    stub(p,'ROOT',base/'build/payload')
    api.RU='--ru' in sys.argv
    stub(p,'locate',return_value=(Path('steam.exe'),Path(r'C:\Steam\steamapps\common\DOOMTheDarkAges')))
    stub(p,'run',side_effect=simulate)
    fetch=stub(desktop.builds,'fetch',return_value=desktop.builds.group(['v0.6.1','cpu-lab-10','v0.6.4-beta']))
    browser=stub(os,'startfile')
    reveal=stub(desktop.report_files,'reveal')
    vk=home/'doom-vk-432-9800.log'
    vk.write_text('startup begin id=1 tid=8 api=vkCreateDevice\nC:\\Users\\PrivateName\nstartup end id=1 result=-7\n')
    stub(pipeline_trace,'log_path',return_value=vk)
    stub(desktop.messagebox,'showerror',side_effect=AssertionError)
    stub(desktop.messagebox,'showinfo',return_value='ok')
    ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk();root.withdraw()
    win=desktop.Window(root,api)
    wait()
    assert root.title()=='DoomPascal 0.6.4 Beta'
    assert win.gpu['pci']=='1002:731f' and win.gpu['vram_mib']=='8192'
    assert not win.extended.get() and not win.guard.get() and not win.cpu_auto.get() and not win.polaris.get()
    assert all(b['state']=='disabled' for b in win.controls[:2])
    initial=win.gpu
    for cpu,cpu_expected in [('avx_only',True),('avx2',False),('no_avx',False),('unknown',False)]:
        for selected,preflight,polaris_expected in [(0,'candidate',True),(1,'candidate',False),(0,'blocked',False)]:
            lines=[]
            p.gpucheck.probe_output((
                f'cpu_support={cpu}\n'
                'GPU 0 | AMD Radeon RX 580 Series | PCI 1002:67df | Vulkan 1.3.260 | driver 7\n'
                'status=rt_off\npolaris_off=1\n'
                'GPU 1 | AMD Radeon (TM) Graphics | PCI 1002:15e7 | Vulkan 1.3.260 | driver 7 | integrated\n'
                'status=rt_off\n').encode(),lines)
            win.gpu=report.parse_gpu('\n'.join(lines+[f'selected=GPU {selected}','profile=rt_off','preflight='+preflight]))
            win.apply_hardware()
            for b,var,expected in zip(win.controls,(win.cpu_auto,win.polaris),(cpu_expected,polaris_expected)):
                assert var.get()==expected and (b['state']=='normal')==expected
                b.invoke()
                assert not var.get()
            win.radios[2].invoke()
            assert not win.cpu_auto.get() and not win.polaris.get()
    win.gpu=initial
    win.apply_hardware()
    win.radios[0].invoke()
    print('PASS CPU and selected GPU defaults, blocked devices, manual changes')
    win.test_button.invoke();wait()
    assert all(b['state']=='disabled' for b in win.controls[:2])
    assert win.cpu_check=='13/13 PASS',win.cpu_check
    win.radios[2].invoke();win.controls[3].invoke()
    assert win.extended.get() and win.guard.get() and win.controls[2].cget('state')=='disabled'
    win.radios[0].invoke();assert not win.guard.get()
    win.controls[2].invoke();assert not win.extended.get()
    print('PASS CPU test, guard dependency, defaults')
    win.update_btn.invoke();root.update()
    assert win.page==win.versions and win.tag=='v0.6.4-beta' and not win.catalog.pending()
    assert win.watch.get() and win.auto.get()
    win.options['main'].invoke();assert win.tag=='v0.6.1' and win.watch.get()
    win.follow_btn.invoke();assert not win.watch.get()
    win.follow_btn.invoke();assert win.watch.get()
    win.enter(None);assert not calls
    win.back()
    fetch.return_value=desktop.builds.group(['v0.6.1','v0.6.5-beta','v0.6.4-beta','freeze-lab-4'])
    win.refresh();wait()
    assert win.catalog.pending()==['beta'] and '(1)' in win.update_btn.cget('text')
    win.update_btn.invoke()
    assert win.selected=='beta' and win.tag=='v0.6.5-beta'
    win.dropdown.invoke(1);win.open_build.invoke()
    browser.assert_called_once_with('https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.4-beta')
    assert win.catalog.pending()==['beta']
    win.dropdown.invoke(0);win.open_build.invoke()
    browser.assert_called_with('https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.5-beta')
    assert win.catalog.pending()==['beta']
    browser.reset_mock()
    win.auto_btn.invoke();assert not win.catalog.automatic()
    fetch.side_effect=TimeoutError
    win.check_now.invoke();wait()
    assert win.tag=='v0.6.5-beta' and not win.auto.get()
    assert not win.refreshing and win.check_now.cget('state')=='normal'
    win.back()
    print('PASS version menu, follow, notification count, selection, older release, offline and manual refresh')
    for b in win.radios:
        b.invoke();win.play.invoke();wait()
    assert calls==[(False,False),(True,False),(True,True)]
    win.report_btn.invoke();root.update()
    assert win.save_btn.cget('text')==api.text('Save report','Сохранить отчёт')
    assert win.prepare_btn.cget('text')==api.text('Prepare report and open GitHub','Подготовить отчёт и открыть GitHub')
    assert not hasattr(win,'attach') and win.data['processed']==386 and win.data['present']==140
    assert win.details.get('1.0','end-1c')==win.visible
    assert 'PrivateName' not in win.visible and 'vkCreateDevice' in win.visible
    browser.assert_not_called()
    with patch.object(win.root,'clipboard_append',side_effect=AssertionError):
        win.prepare_btn.invoke()
        browser.assert_called_once_with('https://github.com/MrKrut0y/DoomPascal/issues/new')
        reveal.assert_called_once()
        filename=reveal.call_args.args[0]
        assert filename.name=='DoomPascal-report.zip' and filename.is_relative_to(home/'reports')
        with zipfile.ZipFile(filename) as archive:
            assert set(archive.namelist())=={'system.txt','gpu-check.txt','last-session.json','launcher.log','doom-vk.log'}
            assert archive.read('system.txt').decode().strip()==win.visible
            assert 'pci=1002:731f' in archive.read('gpu-check.txt').decode()
            assert 'vkCreateDevice' in archive.read('doom-vk.log').decode()
            assert 'stage=running' in archive.read('launcher.log').decode()
            assert json.loads(archive.read('last-session.json'))['graphics_pipelines']['successful']==1145
            for name in archive.namelist():
                assert 'PrivateName' not in archive.read(name).decode()
                assert str(home) not in archive.read(name).decode()
        browser.reset_mock()
        win.save_btn.invoke();browser.assert_not_called()
        assert reveal.call_count==2 and reveal.call_args.args[0]!=filename and filename.exists()
    assert win.page==win.diagnostic
    win.back();win.show_report()
    assert report.previous(home,p.gpucheck.VERSION)['processed']==386
    assert report.previous(home,'0.5.0') is None
    win.back()
    stub(desktop.filedialog,'askdirectory',return_value=str(home))
    stub(api.installations,'selection',return_value=(None,home))
    stub(api.installations,'validate_direct')
    win.pick.invoke()
    assert win.method=='Direct' and win.selection==(None,home)
    win.close()
    print('PASS desktop modes, latest session, multi-GPU, blank GitHub URL, five filtered files and local save')
