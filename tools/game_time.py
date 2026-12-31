"""Optional comparison against an event of known duration, using Windows message times."""
import ctypes
from ctypes import wintypes

user=ctypes.WinDLL('user32')
kernel=ctypes.WinDLL('kernel32')
kernel.GetTickCount.restype=wintypes.DWORD
WM_HOTKEY=0x0312
ID=0x4450

def timing_delta(old,new,seconds,hz):
    calls=new[20]-old[20]
    samples=new[22]-old[22]
    ticks=new[23]-old[23]
    mean=ticks*1e6/(samples*hz) if hz and samples>0 and ticks>=0 else None
    gaps=[new[i]-old[i] for i in range(288,293)]
    return dict(exceptions_per_second=round(calls/seconds,1),
                sampled_handler_us=round(mean,3) if mean is not None else None,
                estimated_handler_cores=round(mean*calls/(seconds*1e6),3) if mean is not None else None,
                sampled_chain_replays=new[287]-old[287],
                present_gaps_ms=dict(zip(('ge50','ge100','ge250','ge500','ge1000'),gaps)),
                long_interval_seconds=round((new[293]-old[293])/hz,4) if hz else None)

class Comparison:
    def __init__(self,reference):
        self.reference=reference
        self.pending=None
        self.results=[]
        self.status='disabled' if reference is None else 'waiting'
        self.active=False
        self.cancelled=0

    def mark(self,when):
        if self.pending is None:
            self.pending=when
            print('DoomPascal CPU | Ctrl+F10 | start',flush=True)
            return
        wall=when-self.pending
        if wall<0.25:return
        self.results.append(dict(start_seconds=round(self.pending,3),end_seconds=round(when,3),
                                 wall_seconds=round(wall,3),reference_seconds=self.reference,
                                 relative_speed=round(self.reference/wall,4)))
        del self.results[:-12]
        self.pending=None
        print(f'DoomPascal CPU | {wall:.3f} s | {self.reference/wall:.3f}x',flush=True)

    def poll(self,elapsed,foreground):
        if self.reference is None:return
        if foreground is not True:
            if self.pending is not None:self.cancelled+=1
            self.pending=None
            self.close()
            if self.status!='hotkey_unavailable':self.status='waiting'
            return
        if not self.active:
            if self.status=='hotkey_unavailable':return
            # One opt-in shortcut, no keyboard hook. Release when focus is lost.
            self.active=bool(user.RegisterHotKey(None,ID,0x4002,0x79))
            self.status='ready' if self.active else 'hotkey_unavailable'
            print('DoomPascal CPU | Ctrl+F10 |',self.status,flush=True)
            return
        msg=wintypes.MSG()
        while user.PeekMessageW(ctypes.byref(msg),None,WM_HOTKEY,WM_HOTKEY,1):
            if msg.wParam!=ID:continue
            age=((kernel.GetTickCount()-msg.time)&0xffffffff)/1000
            if age<=3 and age<=elapsed:self.mark(elapsed-age)

    def close(self):
        if self.active:
            user.UnregisterHotKey(None,ID)
            self.active=False

    def report(self):
        return dict(source='manual_reference' if self.reference is not None else None,
                    status=self.status,reference_seconds=self.reference,
                    incomplete=self.pending is not None,cancelled=self.cancelled,intervals=self.results)
