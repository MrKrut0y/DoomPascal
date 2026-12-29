"""Windows only. Exercise real routing, file rollback and broker failures without starting a game."""
from contextlib import ExitStack, redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import installations as loc
import xbox_game as x
import pascal as p
import launcher

def reject(call,reason):
    try:call()
    except (RuntimeError,OSError) as err:
        assert reason in str(err),str(err)
    else:raise AssertionError(reason)

def test(tmp,split=False):
    game=tmp/'D/XboxGames/DOOM- The Dark Ages/Content'
    (game/'base').mkdir(parents=True)
    for item in ('common.resources','core.resources'):(game/'base'/item).touch()
    exe=game/loc.EXE
    exe.write_bytes(b'protected')
    config=game/'MicrosoftGame.config'
    config.write_text('<Game><ExecutableList><Executable Name="DOOMTheDarkAges.exe" Id="Game"/></ExecutableList></Game>')
    cfg=game/p.CFG
    cfg.parent.mkdir(parents=True)
    cfg.write_bytes(b'leave alone')
    full='BethesdaSoftworks.ProjectTitan_1.2.3.4_x64__3275kfvn8vcwc'
    app=x.FAMILY+'!Game'
    pkg=x.Package(full,app,game)
    home=tmp/'home'
    p.ROOT=p.SYSTEM=tmp/'assets'
    p.ROOT.mkdir()
    p.HOME,p.STATE=home,home/'session.json'
    (p.SYSTEM/p.DLL).write_bytes(b'loader')
    for name in p.LIBS.values():
        lib=p.ROOT/(name+'.dll')
        lib.write_bytes(name.encode())
        lib.with_suffix('.sha256').write_text(p.digest(lib))
    loader=p.digest(p.SYSTEM/p.DLL)
    old_open=Path.open
    def deny_read(path,*args,**kwargs):
        if path==exe:raise PermissionError(13,'Protected Xbox EXE',str(exe))
        return old_open(path,*args,**kwargs)
    def clean():
        assert not p.STATE.exists() and not (game/p.DLL).exists() and not (game/p.REAL).exists()
        assert cfg.read_bytes()==b'leave alone'
    with ExitStack() as s:
        def mock(obj,key,**kw):return s.enter_context(patch.object(obj,key,**kw))
        mock(Path,'open',new=deny_read)
        reject(lambda:loc.validate_direct(game),x.DENIED)
        packages=mock(x,'_packages',return_value=[full])
        paths=mock(x,'_paths',return_value=[game])
        apps=mock(x,'_apps',return_value=[app])
        steam=mock(loc,'steam_games',return_value=[])
        mock(loc,'candidates',return_value=[game.parent])
        assert loc.find()==loc.find('xbox')==loc.selection(game.parent)==loc.selection(game)==(pkg,game)
        reject(lambda:loc.find('direct'),'Xbox installation detected')
        steam.return_value=[(tmp/'steam.exe',tmp/'steam')]
        assert loc.find()==steam.return_value[0] and loc.find('xbox')==(pkg,game)
        with patch.object(loc,'browse',return_value=game.parent),patch('builtins.input',side_effect=['4','3']):
            args=SimpleNamespace()
            assert launcher.menu(args)==(pkg,game) and args.rt_off and args.no_intro
        apps.return_value=[app,x.FAMILY+'!Tools']
        assert loc.find('xbox')==(pkg,game)
        apps.return_value=[x.FAMILY+'!Other',x.FAMILY+'!Tools']
        reject(lambda:loc.find('xbox'),x.AMBIGUOUS)
        apps.return_value=[app]
        paths.return_value=[tmp/'elsewhere']
        reject(lambda:loc.selection(game),x.CONTENT_MISSING)
        paths.return_value=[game.parent]
        packages.return_value=['Wrong_1.2.3.4_x64__3275kfvn8vcwc']
        reject(lambda:loc.find('xbox'),x.MISSING)
        if split:
            full='BethesdaSoftworks.ProjectTitan_1.13.71.0_x64_WW_3275kfvn8vcwc'
            pkg=x.Package(full,app,game)
            paths.return_value=[tmp/'C/Program Files/WindowsApps'/full]
            mock(loc,'fixed_roots',return_value=[tmp/'C',tmp/'D'])
            mock(x,'_family',return_value=x.FAMILY)
            config.write_text('<Game><Identity Name="BethesdaSoftworks.ProjectTitan" Publisher="CN=Test" Version="1.13.71.0"/>'
                              '<ExecutableList><Executable Name="DOOMTheDarkAges.exe" Id="Game"/></ExecutableList></Game>')
        packages.return_value=[full]
        mock(p,'busy',return_value=False)
        probe=mock(p.gpucheck,'check',return_value=(loader,'pascal',True))
        mock(p,'prepare')
        popen=mock(p.subprocess,'Popen',side_effect=AssertionError('Must use Windows activation'))
        manager=mock(x,'_manager')
        call=manager.return_value.__enter__.return_value=(object(),lambda *a:0)
        with patch.object(sys,'argv',['dp','--xbox','--check']):
            assert launcher.main()==0
        assert not manager.called
        clean()
        def worker(launch,*a,**kw):
            assert p.STATE.exists() and (game/p.REAL).read_bytes()==b'loader'
            assert (game/p.DLL).read_bytes()==p.LIBS[probe.return_value[1]].encode()
            assert cfg.read_bytes()==b'leave alone'
            assert launch() is None
            return 1
        mock(p,'serve',side_effect=worker)
        mock(p,'native_session',side_effect=worker)
        def play():return p.run('play',selection=(pkg,game),no_intro=True)
        for profile in p.LIBS:
            probe.return_value=(loader,profile,True)
            def activate(obj,id,args,flags,pid):
                assert id==app and not flags
                assert args==' '.join(p.launch_flags(True,profile=='native_rt')[2:])
                return 0
            manager.return_value.__enter__.return_value=(call[0],activate)
            assert play()=='restored'
            clean()
        manager.return_value.__enter__.return_value=(call[0],lambda *a:-2147024891)
        reject(play,'0x80070005')
        clean()
        original=p.atomic
        def deny_write(path,data):
            if path==game/p.DLL:raise PermissionError(13,'No writes')
            original(path,data)
        with patch.object(p,'atomic',side_effect=deny_write):
            reject(play,x.BLOCKED)
        clean()
        with patch.object(p,'native_session',side_effect=lambda *a:None):
            packages.return_value=[full.replace('1.13.71.0' if split else '1.2.3.4','2.0.0.0')]
            reject(play,x.CHANGED)
        clean()
        packages.return_value=[full]
        (game/p.DLL).write_bytes(b'unrelated proxy')
        reject(play,'Unknown local Vulkan proxy')
        assert (game/p.DLL).read_bytes()==b'unrelated proxy' and not p.STATE.exists()
        assert not popen.called

if __name__=='__main__':
    before=Path.cwd()
    with tempfile.TemporaryDirectory() as d,redirect_stdout(io.StringIO()):
        for split in (False,True):
            try:test(Path(d).resolve()/str(split),split)
            finally:os.chdir(before)
    print('PASS Xbox (classic + WW split): protected EXE, discovery, Steam priority, manual selection, 4 profiles, activation, registration and rollback')
