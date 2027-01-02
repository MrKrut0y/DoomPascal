"""Read only numeric counters for the system and this session's game process."""
import ctypes as c
from ctypes import wintypes as w

k=c.WinDLL('kernel32')
ps=c.WinDLL('psapi')
u=c.WinDLL('user32')
S=c.c_size_t
D=w.DWORD
H=w.HANDLE
MB=1048576

class Performance(c.Structure):
    _fields_=[('cb',D)]+[(n,S) for n in ('commit','limit','peak','physical','available',
        'cache','kernel','paged','nonpaged','page')]+[(n,D) for n in ('handles','processes','threads')]

class PageFile(c.Structure):
    _fields_=[('cb',D),('reserved',D),('size',S),('used',S),('peak',S)]

class ProcessMemory(c.Structure):
    _fields_=[('cb',D),('faults',D)]+[(n,S) for n in ('peak_rss','rss','peak_paged','paged',
                       'peak_nonpaged','nonpaged','commit','peak_commit','private')]

PAGE_CB=c.WINFUNCTYPE(w.BOOL,c.c_void_p,c.POINTER(PageFile),c.c_void_p)
WIN_CB=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
ps.GetPerformanceInfo.argtypes=[c.POINTER(Performance),D]
ps.EnumPageFilesW.argtypes=[PAGE_CB,c.c_void_p]
ps.GetProcessMemoryInfo.argtypes=[H,c.POINTER(ProcessMemory),D]
k.OpenProcess.argtypes=[D,w.BOOL,D]
k.OpenProcess.restype=H
k.CloseHandle.argtypes=[H]
u.GetForegroundWindow.restype=w.HWND
u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(D)]
u.IsIconic.argtypes=[w.HWND]
u.IsWindowVisible.argtypes=[w.HWND]
u.GetWindow.argtypes=[w.HWND,c.c_uint]
u.GetWindow.restype=w.HWND
u.EnumWindows.argtypes=[WIN_CB,w.LPARAM]

def memory(pid):
    out={}
    info=Performance()
    if ps.GetPerformanceInfo(c.byref(info),c.sizeof(info)) and info.page:
        def mb(n):return n*info.page//MB
        out.update(ram_total=mb(info.physical),ram_available=mb(info.available),
                   commit_used=mb(info.commit),commit_limit=mb(info.limit))
        pages=[0,0]
        @PAGE_CB
        def count(_,ptr,name):
            pages[0]+=ptr.contents.size
            pages[1]+=ptr.contents.used
            return True
        if ps.EnumPageFilesW(count,None):
            out.update(pagefile_total=mb(pages[0]),pagefile_used=mb(pages[1]))
    if pid:
        h=k.OpenProcess(0x1000,False,pid)
        if h:
            try:
                m=ProcessMemory()
                if ps.GetProcessMemoryInfo(h,c.byref(m),c.sizeof(m)):
                    out.update(game_ram=m.rss//MB,game_private=m.private//MB)
            finally:k.CloseHandle(h)
    return out

def window_state(pid):
    if not pid:return 'unknown'
    def ours(handle):
        p=D()
        return handle and u.GetWindowThreadProcessId(handle,c.byref(p)) and p.value==pid
    fg=u.GetForegroundWindow()
    if ours(fg) and u.IsWindowVisible(fg) and not u.IsIconic(fg):return 'foreground'
    windows=[]
    @WIN_CB
    def visit(handle,_):
        if u.IsWindowVisible(handle) and ours(handle) and not u.GetWindow(handle,4):
            windows.append(bool(u.IsIconic(handle)))
        return True
    if not u.EnumWindows(visit,0) or not windows:return 'unknown'
    return 'minimized' if all(windows) else 'background'
