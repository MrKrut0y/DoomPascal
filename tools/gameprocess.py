"""Check game lifetime using the Windows process snapshot API without spawning tasklist."""
import ctypes as c
from ctypes import wintypes as w

class Process(c.Structure):
    _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',c.c_size_t),
              ('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),
              ('priority',w.LONG),('flags',w.DWORD),('name',w.WCHAR*260)]

k=c.WinDLL('kernel32',use_last_error=True)
k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD]
k.CreateToolhelp32Snapshot.restype=w.HANDLE
k.Process32FirstW.argtypes=k.Process32NextW.argtypes=[w.HANDLE,c.POINTER(Process)]
k.CloseHandle.argtypes=[w.HANDLE]

def processes():
    h=k.CreateToolhelp32Snapshot(2,0)
    if h==w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        entry=Process()
        entry.size=c.sizeof(entry)
        if not k.Process32FirstW(h,c.byref(entry)):
            raise c.WinError(c.get_last_error())
        result=set()
        while True:
            result.add(entry.name.lower())
            if not k.Process32NextW(h,c.byref(entry)):
                err=c.get_last_error()
                if err!=18: # ERROR_NO_MORE_FILES
                    raise c.WinError(err)
                return result
    finally:
        k.CloseHandle(h)
