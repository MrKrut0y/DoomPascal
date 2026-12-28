"""Windows installation selection, consent and rollback. Never launch a real game."""
import contextlib
import ctypes as c
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import installations as loc
import launcher
import pascal as p


def game_at(path):
    (path/'base').mkdir(parents=True)
    for name in ('common.resources','core.resources'):
        (path/'base'/name).touch()
    shutil.copyfile(sys.executable,path/loc.EXE)
    return path.resolve()


def rejects(fn,message):
    try:
        fn()
    except RuntimeError as exc:
        assert message in str(exc), exc
    else:
        raise AssertionError(message)


def test(tmp):
    home=tmp/'home'
    p.HOME,p.STATE=home,home/'session.json'
    p.SYSTEM=p.ROOT=tmp/'assets'
    p.ROOT.mkdir()
    (p.SYSTEM/p.DLL).write_bytes(b'fake loader')
    loader=p.digest(p.SYSTEM/p.DLL)
    (p.ROOT/'amd.dll').write_bytes(b'fake proxy')
    (p.ROOT/'amd.sha256').write_text(p.digest(p.ROOT/'amd.dll'))
    steam=tmp/'Steam'
    lib=tmp/'Library'
    (steam/'steamapps').mkdir(parents=True)
    client=steam/'steam.exe'
    client.touch()
    original=game_at(lib/'steamapps/common/DOOM')
    (lib/'steamapps/appmanifest_3017860.acf').write_text('"installdir" "DOOM"')
    vdf=steam/'steamapps/libraryfolders.vdf'
    vdf.write_text('"path" '+json.dumps(str(lib),ensure_ascii=False),encoding='utf8')
    game=game_at(tmp/'Игры с пробелами/DOOM')
    with patch.object(loc,'steam_roots',return_value=[steam]), \
         patch.object(loc,'registered',return_value=[]), \
         patch.object(loc,'fixed_roots',return_value=[tmp]), \
         patch.object(loc,'candidates', wraps=loc.candidates):
        assert p.locate()==(client,original)
        rejects(lambda:loc.find('direct'),'Steam installation detected')
        assert loc.selection(tmp/'unrelated')==(None,None)
        assert loc.selection(game)==(None,game)
        for path in (original,original.parent,original.parent/'..'/'common'/'DOOM'):
            with patch('builtins.input',side_effect=['4','2']),patch.object(loc,'browse',return_value=path):
                args=SimpleNamespace()
                assert launcher.menu(args)==p.locate()==(client,original)
                assert args.no_intro and not args.rt_off
            with patch.object(sys,'argv',['dp','--check','--game-dir',str(path)]),patch.object(p,'run',return_value='compatible') as check:
                assert launcher.main()==0
                assert check.call_args.kwargs['selection']==(client,original)
        with patch.object(loc,'steam_games',return_value=[(client,original),(client,game)]):
            assert loc.selection(game)==(client,game)
        home.mkdir()
        old=home/'game-folder.json'
        old.write_text(json.dumps({'folder':str(game)}))
        args=SimpleNamespace()
        with patch('builtins.input',side_effect=['4','2']),patch.object(loc,'browse',return_value=None):
            assert launcher.menu(args)==(client,original) and args.no_intro and not args.rt_off
        with patch('builtins.input',side_effect=['4','3']),patch.object(loc,'browse',return_value=game):
            assert launcher.menu(args)==(None,game) and args.rt_off
        with patch('builtins.input',return_value='1'):
            assert launcher.menu(args)==(client,original) and not args.no_intro and not args.rt_off
        assert old.read_text()==json.dumps({'folder':str(game)})
        old.unlink()
        vdf.write_text('broken')
        assert p.locate()==(None,None)
        with patch.object(loc,'browse',return_value=game) as dialog,patch('builtins.input',return_value='1'):
            assert launcher.menu(args)==(None,game)
            dialog.assert_called_once()
        assert not old.exists() and p.locate()==(None,None)
        xbox=game_at(tmp/'XboxGames/DOOM The Dark Ages/Content')
        assert p.locate()==loc.find('direct')==(None,xbox) and loc.folder(xbox.parent)==xbox
        with patch.object(loc,'registered',return_value=[game]):
            assert p.locate()==(None,game)
    # Simulate a selection using a real Shell PIDL, without opening a desktop dialog.
    shell=c.windll.shell32
    with patch.object(shell,'SHBrowseForFolderW',return_value=None) as pick:
        assert loc.browse('Cancel') is None
        shell.ILCreateFromPathW.restype=c.c_void_p
        shell.ILCreateFromPathW.argtypes=[c.c_wchar_p]
        pick.return_value=shell.ILCreateFromPathW(str(game))
        assert pick.return_value and loc.browse('Select')==game
    cfg=game/p.CFG
    cfg.parent.mkdir(parents=True)
    cfg.write_bytes(b'unrelated config')
    exe=game/loc.EXE
    fp=p.digest(exe)
    def session(launch,*args,**kwargs):
        assert p.STATE.exists() and (game/p.DLL).read_bytes()==b'fake proxy'
        assert cfg.read_bytes()==b'unrelated config'
        launch()
        raise RuntimeError('Simulated failure')
    with patch.object(p,'processes',return_value=set()), \
         patch.object(p.gpucheck,'check',return_value=(loader,'rt_off',True)), \
         patch.object(p,'prepare'),patch.object(p,'serve',side_effect=session), \
         patch.object(p.subprocess,'Popen') as popen, \
         patch.object(loc,'steam_games',return_value=[]) as lookup:
        with patch.object(sys,'argv',['dp','--check','--game-dir',str(game)]):
            assert launcher.main()==0
        lookup.assert_called_once()
        lookup.side_effect=AssertionError('Unexpected Steam lookup')
        assert not p.STATE.exists() and not (game/p.DLL).exists()
        def play(allow):
            return p.run('play',selection=(None,game),no_intro=True,confirm=lambda g,h:allow and (g,h)==(game,fp))
        rejects(lambda:play(False),'cancelled')
        assert not p.STATE.exists() and not popen.called
        rejects(lambda:play(True),'Simulated failure')
        popen.assert_called_once_with([exe,*p.launch_flags(True)[2:]],cwd=game)
        assert not p.STATE.exists() and not (game/p.DLL).exists() and not (game/p.REAL).exists()
        p.install(game,loader,'rt_off',True,direct_hash=fp)
        assert p.run('restore')=='restored'
        assert not (game/p.DLL).exists() and not (original/p.DLL).exists()
        assert cfg.read_bytes()==b'unrelated config'
        (game/p.DLL).write_bytes(b'unknown proxy')
        rejects(lambda:play(True),'Unknown local Vulkan proxy')
        (game/p.DLL).unlink()
        with exe.open('ab') as f:
            f.write(b'change')
        rejects(lambda:p.install(game,loader,'rt_off',True,direct_hash=fp),'changed during setup')
        exe.write_bytes(b'not a PE')
        rejects(lambda:loc.validate_direct(game),'64-bit')
        assert not old.exists()
        assert not p.STATE.exists() and popen.call_count==1


if __name__=='__main__':
    before=Path.cwd()
    with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()):
        try:
            os.chdir(d)
            test(Path(d).resolve())
        finally:
            os.chdir(before)
    print('PASS Steam picker 4->2 and --game-dir, common, standalone discovery, fresh lookup on each start, consent, direct flags, integrity and recovery')
