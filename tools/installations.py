"""Bounded discovery of local DOOM installations. No game files are written here."""
import ctypes as c
import json
import os
from pathlib import Path
import re
import struct
import sys
import winreg
import xbox_game as xbox

EXE = 'DOOMTheDarkAges.exe'
TITLE = 'doomthedarkages'


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def valid_file(path):
    return path.is_file() and not path.is_symlink()


def folder(path):
    """Also accept the parent of an Xbox-style Content directory."""
    for root in (path, path/'Content'):
        try:
            if valid_file(root/EXE):
                return root.resolve(strict=True)
        except (OSError, ValueError, RuntimeError):
            pass
    return None


def resources(game):
    return all(valid_file(game/'base'/f) for f in ('common.resources','core.resources'))


def validate_direct(game):
    try:
        _validate_direct(game)
    except PermissionError as exc:
        raise RuntimeError(xbox.DENIED) from exc


def _validate_direct(game):
    exe=game/EXE
    if not valid_file(exe) or not resources(game):
        raise RuntimeError('Select the DOOM folder containing DOOMTheDarkAges.exe and base.')
    # Reject DLLs, wrong architectures and truncated PE headers before setup.
    with exe.open('rb') as f:
        head=f.read(64)
        if len(head)==64 and head[:2]==b'MZ':
            f.seek(struct.unpack_from('<I',head,60)[0])
            header=f.read(26)
            if len(header)==26 and header[:6]==b'PE\0\0\x64\x86' and header[24:]==b'\x0b\x02':
                flags=struct.unpack_from('<H',header,22)[0]
                if flags & 2 and not flags & 0x2000:
                    return
    raise RuntimeError('Expected a 64-bit Windows game executable.')


def steam_roots():
    for hive,key,value in (
        (winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam','SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\WOW6432Node\Valve\Steam','InstallPath')):
        try:
            with winreg.OpenKey(hive,key) as k:
                path=Path(winreg.QueryValueEx(k,value)[0])
            if path.is_absolute():
                yield path
        except (OSError,TypeError,ValueError):
            continue
    for key in ('ProgramFiles(x86)','ProgramFiles'):
        if os.getenv(key):
            yield Path(os.environ[key])/'Steam'


def steam_games():
    for root in dict.fromkeys(steam_roots()):
        try:
            if not valid_file(root/'steam.exe'):
                continue
            data=(root/'steamapps/libraryfolders.vdf').read_text(encoding='utf-8-sig',errors='replace')
        except OSError:
            data=''
        libs=[root]+[Path(v.replace('\\\\','\\')) for v in re.findall(r'"path"\s+"([^"]+)"',data,re.I)]
        for lib in dict.fromkeys(libs):
            if not lib.is_absolute():
                continue
            try:
                manifest=(lib/'steamapps/appmanifest_3017860.acf').read_text(encoding='utf-8-sig')
                match=re.search(r'"installdir"\s+"([^"]+)"',manifest,re.I)
                if not match or Path(match[1]).name!=match[1] or match[1] in ('.','..'):
                    continue
                game=folder(lib/'steamapps/common'/match[1])
                if game and valid_file(root/'steam.exe'):
                    yield (root/'steam.exe').resolve(),game
            except (OSError,ValueError):
                continue


def matches(title):
    return TITLE in re.sub('[^a-z0-9]','',title.lower())


def registered():
    uninstall=r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        for flag in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive,uninstall,0,winreg.KEY_READ|flag) as keys:
                    for i in range(winreg.QueryInfoKey(keys)[0]):
                        try:
                            with winreg.OpenKey(keys,winreg.EnumKey(keys,i)) as k:
                                if matches(str(winreg.QueryValueEx(k,'DisplayName')[0])):
                                    yield Path(str(winreg.QueryValueEx(k,'InstallLocation')[0]).strip('"'))
                        except OSError:
                            continue
            except OSError:
                continue
    if os.getenv('ProgramData'):
        manifests=Path(os.environ['ProgramData'])/'Epic/EpicGamesLauncher/Data/Manifests'
        for f in manifests.glob('*.item'):
            item=read_json(f)
            if matches(str(item.get('DisplayName',''))):
                yield Path(str(item.get('InstallLocation','')))


def fixed_roots():
    mask=c.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if mask & (1<<i):
            drive=Path(chr(65+i)+':\\')
            if c.windll.kernel32.GetDriveTypeW(str(drive))==3:
                yield drive


def candidates():
    yield Path(sys.executable).parent
    yield Path.cwd()
    yield from registered()
    # One level only. No full-drive scan or dependency on a running client.
    for drive in fixed_roots():
        for name in ('','Games','XboxGames','GOG Games','Epic Games','Program Files',
                     'Program Files (x86)','Program Files/Epic Games','SteamLibrary/steamapps/common'):
            try:
                for child in (drive/name).iterdir():
                    if matches(child.name):
                        yield child
            except OSError:
                continue


def selection(path):
    """Bind the selected directory to a registered client, if any."""
    game=folder(path)
    for steam,installed in steam_games():
        if game is not None:
            try:
                match=game==installed or game.samefile(installed)
            except OSError:
                match=False
        else:
            # Accept the library's common folder, never an unrelated parent.
            match=(path.name.lower()=='common' and path.parent.name.lower()=='steamapps'
                   and path.resolve()==installed.parent)
        if match:
            return steam,installed
    return nonsteam(game)


def nonsteam(game,mode='auto'):
    if game is None:return None,None
    config=game/'MicrosoftGame.config'
    pkg=xbox.identify(game,required=config.exists() or config.is_symlink())
    if pkg and mode=='direct':
        raise RuntimeError('Xbox installation detected. Use --xbox.')
    return pkg,game


def find(mode='auto'):
    if mode=='xbox':
        pkg=xbox.identify(required=True)
        return pkg,pkg.root
    for steam,game in steam_games():
        if mode=='direct':
            raise RuntimeError('Steam installation detected. Use --steam or select another folder with --game-dir.')
        return steam,game
    if mode!='steam':
        if mode=='auto':
            pkg=xbox.identify()
            if pkg:return pkg,pkg.root
        for candidate in candidates():
            if candidate.is_absolute():
                game=folder(candidate)
                if game and resources(game):
                    return nonsteam(game,mode)
    return None,None


def browse(title):
    """Windows folder picker with an editable path. Cancel returns None."""
    from ctypes import wintypes as w
    class BrowseInfo(c.Structure):
        _fields_=[('owner',w.HWND),('root',c.c_void_p),('display',w.LPWSTR),('title',w.LPCWSTR),
                  ('flags',w.UINT),('callback',c.c_void_p),('param',w.LPARAM),('image',c.c_int)]
    shell,ole=c.windll.shell32,c.windll.ole32
    shell.SHBrowseForFolderW.argtypes=[c.POINTER(BrowseInfo)]
    shell.SHBrowseForFolderW.restype=c.c_void_p
    shell.SHGetPathFromIDListW.argtypes=[c.c_void_p,w.LPWSTR]
    ole.CoTaskMemFree.argtypes=[c.c_void_p]
    c.windll.kernel32.GetConsoleWindow.restype=w.HWND
    display,path=c.create_unicode_buffer(260),c.create_unicode_buffer(260)
    initialized=ole.OleInitialize(None)>=0
    try:
        flags=0x01|0x10|(0x40 if initialized else 0)
        info=BrowseInfo(c.windll.kernel32.GetConsoleWindow(),None,c.cast(display,w.LPWSTR),title,flags)
        item=shell.SHBrowseForFolderW(c.byref(info))
        if not item:
            return None
        try:
            return Path(path.value) if shell.SHGetPathFromIDListW(item,path) else None
        finally:
            ole.CoTaskMemFree(item)
    finally:
        if initialized:
            ole.OleUninitialize()
