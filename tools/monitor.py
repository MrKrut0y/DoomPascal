"""Read only process lifetimes and exit codes for our two test executables."""
import ctypes as c, time,sys
from ctypes import wintypes as w
k=c.WinDLL('kernel32',use_last_error=True)
class Entry(c.Structure):
    _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',c.c_size_t),
        ('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('name',w.WCHAR*260)]
k.CreateToolhelp32Snapshot.restype=k.OpenProcess.restype=w.HANDLE
k.Process32FirstW.argtypes=k.Process32NextW.argtypes=[w.HANDLE,c.POINTER(Entry)]
k.CloseHandle.argtypes=[w.HANDLE]
k.GetExitCodeProcess.argtypes=[w.HANDLE,c.POINTER(w.DWORD)]
t=time.monotonic()
seen={}
limit=min(180,int(sys.argv[1])) if len(sys.argv)>1 else 10
while time.monotonic()-t<limit:
    snap=k.CreateToolhelp32Snapshot(2,0)
    e=Entry();e.size=c.sizeof(e)
    ok=k.Process32FirstW(snap,c.byref(e))
    while ok:
        if e.name.lower() in ['doomthedarkages.exe','idtechlauncher.exe'] and e.pid not in seen:
            h=k.OpenProcess(0x1000,False,e.pid)
            if h:
                print(round(time.monotonic()-t,3),e.name,e.pid,'parent',e.parent,flush=True)
                seen[e.pid]=h
        ok=k.Process32NextW(snap,c.byref(e))
    k.CloseHandle(snap)
    for pid,h in seen.items():
        if not h:continue
        code=w.DWORD()
        if k.GetExitCodeProcess(h,c.byref(code)) and code.value!=259:
            print(round(time.monotonic()-t,3),pid,'exit',hex(code.value),flush=True)
            k.CloseHandle(h)
            seen[pid]=None
    if len(seen)>=2 and not any(seen.values()):break
    time.sleep(.01 if len(seen)<2 else .15)
for h in seen.values():
    if h:k.CloseHandle(h)
