"""Exercise real Lab report producers, Tk widgets and mapped counters without starting DOOM."""
from pathlib import Path
import sys,os,time,tempfile,zipfile,ctypes,json,struct
from contextlib import ExitStack
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
stage=base
sys.path.insert(0,str(stage/'tools'))
import tkinter as tk
import launcher as app, desktop, lab_runtime as lab, rtstats, issue_report, report_files, build_catalog
p=app.pascal
app.RU='--en' not in sys.argv
ctypes.windll.user32.SetProcessDPIAware()
errors=[]
def wait():
    start=time.monotonic()
    while win.busy or win.refreshing:
        root.update()
        if errors:raise errors[0]
        assert time.monotonic()-start<20
        time.sleep(.025)
    root.update()
    if errors:raise errors[0]

calls=[]
def simulate(act,notify,**kw):
    probe.write_text('GPU 0 | NVIDIA GeForce GTX 1080 Ti | PCI 10de:1b06 | Vulkan 1.4.312 | driver 42 (582.78)\nstatus=candidate\nselected=GPU 0\nprofile=pascal\npreflight=candidate\navx2=yes\nuser=PrivateName\n')
    if act=='diagnose':return 'candidate'
    calls.append((kw['no_intro'],kw['off'],kw.get('lab_mode'),None))
    notify('waiting')
    kwargs=dict(mode=kw['lab_mode']) if 'lab_mode' in kw else {}
    with rtstats.session(channel,**kwargs) as s:
        rtstats.LOG_ID.pack_into(s.view,rtstats.LOG_OFFSET,123,456)
        struct.pack_into('<Q',s.view,8,90)
        if lab.FREEZE:
            import freeze
            r=freeze.Recorder(s,home)
            r.sample(True)
        elif lab.CPU:s.save_cpu(channel)
        else:
            p.REPORT_PATH=None
            if lab.RX:p.tr.keep_fp16=True
            p.save_lab(dict(phase='waiting',version=p.gpucheck.VERSION,path=r'C:\Users\PrivateName'),s)
        notify('running',1,1,0)
    return 'restored'

with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
    home=Path(tmp)
    ev=home/'evidence';ev.mkdir()
    probe=ev/p.gpucheck.REPORT
    channel=home/'build'/'channel-v3';channel.mkdir(parents=True)
    (ev/'last-session-off.json').write_text('{"processed":9999}')
    (ev/'cpu-lab-9.json').write_text('{"name":"PrivateName"}')
    p.HOME=home;p.ROOT=stage/'build/payload';p.STATE=home/'session.json'
    log=home/'test.log'
    log.write_text('present result=0\nprivate=PrivateName\n')
    def stub(*args,**kw):return stack.enter_context(patch.object(*args,**kw))
    stub(p,'run',side_effect=simulate)
    stub(p,'locate',return_value=(None,home))
    stub(report_files,'log_path',return_value=log)
    stub(desktop.messagebox,'showinfo',return_value='ok')
    stub(desktop.messagebox,'showerror',side_effect=AssertionError)
    reveal=stub(report_files,'reveal')
    browser=stub(os,'startfile')
    fetch=stub(build_catalog,'fetch',return_value=build_catalog.group([lab.TAG,'v0.6.2']))
    root=tk.Tk()
    root.report_callback_exception=lambda t,v,tb:errors.append(v)
    root.withdraw()
    win=desktop.Window(root,app);wait()
    if lab.POLARIS:assert win.mode.get()==3
    assert fetch.call_count==1 and win.gpu['pci']=='10de:1b06'
    win.update_btn.invoke();wait()
    assert win.page==win.versions and win.selected==lab.SERIES and win.watch.get()
    assert not win.catalog.pending()
    nexttag=lab.SERIES+'-'+str(lab.NUMBER+1)
    fetch.return_value=build_catalog.group([lab.TAG,nexttag,'v0.6.2'])
    win.check_now.invoke();wait()
    assert win.catalog.pending()==[lab.SERIES] and win.tag==nexttag
    win.open_build.invoke()
    browser.assert_called_once_with('https://github.com/MrKrut0y/DoomPascal/releases/tag/'+nexttag)
    assert win.catalog.pending()==[lab.SERIES]
    win.options['main'].invoke();win.open_build.invoke()
    browser.assert_called_with('https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.2')
    win.auto_btn.invoke();assert not win.catalog.automatic()
    fetch.side_effect=TimeoutError
    win.check_now.invoke();wait()
    assert win.tag=='v0.6.2' and win.check_now.cget('state')=='normal'
    win.back()
    browser.reset_mock()
    if lab.CPU:
        win.test_button.invoke();wait()
        assert win.cpu_check=='10/10 PASS'
    for b in win.radios:
        if b.winfo_class()!='Radiobutton':continue
        b.invoke();win.play.invoke();wait()
        win.report_btn.invoke();wait()
        win.save_btn.invoke();wait()
        path=reveal.call_args.args[0]
        assert path.is_file() and not browser.called
        with zipfile.ZipFile(path) as z:
            assert len(z.namelist())==6,z.namelist()
            assert 'present result=0' in z.read('doom-vk.log').decode()
            assert lab.TITLE in z.read('system.txt').decode()
            assert b'PrivateName' not in b''.join(z.read(f) for f in z.namelist())
            obj=json.loads(z.read(lab.REPORT))
            if lab.CPU:assert obj['present_calls']==90 and obj['phase']=='finished'
            elif lab.FREEZE:assert obj['present']==90 and obj['finished']
            else:assert obj['experiment']['mode']==win.mode.get()
        win.back()
    assert '_lab' in issue_report.previous(home,p.gpucheck.VERSION)
    assert '_lab' not in issue_report.Run(home,p.gpucheck.VERSION,probe.name,'Direct',True,False).collect('in progress')
    win.show_report();win.prepare_btn.invoke();wait()
    browser.assert_called_once_with(issue_report.NEW)
    expected=([(False,False,None,None),(True,False,None,None),(True,True,None,None)] if lab.CPU else
              [(True,True,None,None),(True,False,None,None)] if lab.FREEZE else

              [(i!=2,True,i,None) for i in range(1,5)])
    assert calls==expected,(calls,expected)
    win.close()
    print('PASS',lab.TAG,app.RU,'launch modes',len(calls),'UI, version check, browser-only, offline, ZIP, real Lab writer, filtered Vulkan and previous report')
