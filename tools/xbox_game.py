"""Windows Store / Xbox PC. Only activate the current user's registered DOOM package."""
import ctypes as c
from contextlib import contextmanager
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree
from typing import NamedTuple
from uuid import UUID

FAMILY='BethesdaSoftworks.ProjectTitan_3275kfvn8vcwc'
EVENT=r'Local\DoomPascal-Xbox-ProjectTitan'
MISSING='No matching Xbox / Microsoft Store registration. Sign in and verify DOOM in the Xbox app.'
CHANGED='Xbox package changed during setup. Restart DoomPascal.'
AMBIGUOUS='Cannot identify a single DOOM app in the Xbox package.'
DENIED='Cannot read the game EXE. For Xbox / Microsoft Store, check the registered installation with --xbox --check.'
BLOCKED='Windows denied access to the Xbox game folder or its Vulkan files. No permissions were changed.'
ID_ERROR='Windows could not read the registered DOOM package.'
U=c.c_uint32
P=c.c_void_p
W=c.c_wchar_p
k=c.WinDLL('kernel32',use_last_error=True)
MORE=122  # ERROR_INSUFFICIENT_BUFFER

class Package(NamedTuple):
    full_name:str
    app_id:str
    root:Path

def _packages(family):
    n,size=U(),U()
    get=k.GetPackagesByPackageFamily
    rc=get(family,c.byref(n),None,c.byref(size),None)
    if not rc and not n.value:
        return []
    if rc!=MORE or not 0<n.value<=128 or not 0<size.value<=65536:
        raise OSError(rc,ID_ERROR)
    names=(W*n.value)()
    buf=c.create_unicode_buffer(size.value)
    rc=get(family,c.byref(n),names,c.byref(size),buf)
    if rc:raise c.WinError(rc)
    return names[:n.value]

def _apps(full):
    ref=P()
    rc=k.OpenPackageInfoByFullName(full,0,c.byref(ref))
    if rc:raise c.WinError(rc)
    try:
        size,n=U(),U()
        get=k.GetPackageApplicationIds
        rc=get(ref,c.byref(size),None,c.byref(n))
        if not rc and not n.value:return []
        if rc!=MORE or not 0<size.value<=1048576:raise OSError(rc,ID_ERROR)
        buf=c.create_string_buffer(size.value)
        rc=get(ref,c.byref(size),buf,c.byref(n))
        if rc:raise c.WinError(rc)
        # Windows returns a pointer array followed by the UTF-16 strings.
        if n.value*c.sizeof(P)>size.value:raise OSError(ID_ERROR)
        return (W*n.value).from_buffer(buf)[:]
    finally:
        k.ClosePackageInfo(ref)

def _paths(full):
    buf=c.create_unicode_buffer(32768)
    length=U(len(buf))
    if not k.GetPackagePathByFullName(full,c.byref(length),buf):
        yield Path(buf.value)
    try:
        get=c.WinDLL('api-ms-win-appmodel-runtime-l1-1-3').GetPackagePathByFullName2
    except (OSError,AttributeError):
        return
    for kind in (2,5):  # Effective and EffectiveExternal
        length=U(len(buf))
        if not get(full,kind,c.byref(length),buf) and buf.value:
            yield Path(buf.value)

def _app_id(apps,root):
    candidates=[a for a in apps if a and a.startswith(FAMILY+'!') and
                re.fullmatch(r'[A-Za-z0-9.-]{1,64}',a.split('!',1)[1])]
    if len(candidates)==1:return candidates[0]
    # Multiple registered entries can include tools. Only use the game's ID
    # when its config names it unambiguously and Windows registered that ID.
    if len(candidates)>1:
        path=root/'MicrosoftGame.config'
        if path.is_symlink():return ''
        try:
            with path.open('rb') as stream:
                raw=stream.read(262145)
            if len(raw)>262144 or b'<!DOCTYPE' in raw.replace(b'\0',b''):return ''
            doc=ElementTree.fromstring(raw)
        except (OSError,ValueError,LookupError,ElementTree.ParseError):
            return ''
        ids={FAMILY+'!'+node.get('Id','') for node in doc.findall('.//{*}ExecutableList/{*}Executable')
             if node.get('Name','').lower()=='doomthedarkages.exe'}
        if len(ids)==1 and ids.issubset(candidates):return ids.pop()
    return ''

def packages():
    for full in _packages(FAMILY):
        if not re.fullmatch(r'BethesdaSoftworks\.ProjectTitan_[0-9.]+_(?:x64|neutral)__3275kfvn8vcwc',full,re.I):
            continue
        apps=_apps(full)
        for root in dict.fromkeys(_paths(full)):
            if root.is_absolute():
                yield full,apps,root

def _same(a,b):
    try:
        return a.samefile(b)
    except OSError:
        return False

def identify(game=None,required=False):
    import installations
    matches=set()
    try:
        for full,apps,location in packages():
            for path in (location,location/'Content'):
                if game is not None and not _same(path,game):continue
                if not installations.valid_file(path/installations.EXE):continue
                root=path.resolve(strict=True)
                if not installations.resources(root):continue
                matches.add(Package(full,_app_id(apps,root),root))
    except (OSError,AttributeError) as err:
        if required:raise RuntimeError(ID_ERROR) from err
        return None
    if not matches:
        if required:raise RuntimeError(MISSING)
        return None
    if len(matches)!=1:raise RuntimeError(AMBIGUOUS)
    pkg=matches.pop()
    if not pkg.app_id:raise RuntimeError(AMBIGUOUS)
    return pkg

def verify(pkg,game):
    if pkg.root!=game or identify(game,required=True)!=pkg:
        raise RuntimeError(CHANGED)

@contextmanager
def session():
    # Only the DOOM package can use this opt-in when Gaming Services drops flags.
    k.CreateEventW.restype=P
    k.CloseHandle.argtypes=[P]
    c.set_last_error(0)
    event=k.CreateEventW(None,True,True,EVENT)
    if not event:raise c.WinError(c.get_last_error())
    try:
        if c.get_last_error()==183:raise RuntimeError('Another launcher is running.')
        yield
    finally:
        k.CloseHandle(event)

@contextmanager
def _manager():
    ole=c.OleDLL('ole32')
    clsid=UUID('45BA127D-10A8-46EA-8AB7-56EA9078943C').bytes_le
    iid=UUID('2e941141-7f97-4756-ba1d-9decde894a3d').bytes_le
    obj=P()
    ole.CoUninitialize.restype=None
    ole.CoInitializeEx(None,2)
    try:
        ole.CoCreateInstance(clsid,None,4,iid,c.byref(obj))  # CLSCTX_LOCAL_SERVER
        vtable=c.cast(obj,c.POINTER(c.POINTER(P))).contents
        release=c.WINFUNCTYPE(U,P)(vtable[2])
        try:
            invoke=c.WINFUNCTYPE(c.c_long,P,W,W,U,c.POINTER(U))(vtable[3])
            yield obj,invoke
        finally:
            release(obj)
    finally:
        ole.CoUninitialize()

def activate(pkg,flags):
    # Do not track the broker's PID. The launcher watches the actual DOOM process.
    verify(pkg,pkg.root)
    with _manager() as (obj,invoke):
        pid=U()
        hr=invoke(obj,pkg.app_id,subprocess.list2cmdline(flags),0,c.byref(pid))
        if hr<0:raise OSError(f'Xbox / Microsoft Store activation failed (0x{hr & 0xffffffff:08X}).')
