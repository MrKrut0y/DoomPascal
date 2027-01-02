"""Build the opt-in frame generation guard against the game's original loader."""
from pathlib import Path
import subprocess as sp
import pefile
import fg4, freeze
def build(b,core):
    values=dict(FG_BASE=freeze.FG_OFFSET//8+1,FG_FIELDS=len(fg4.FIELDS),FG_MAGIC=fg4.MAGIC,
                FG_CREATES=freeze.START//8+freeze.SLOTS+8*freeze.NAMES.index('vkCreateSwapchainKHR'))
    (b/'fg_layout.inc').write_text(''.join(f'constexpr unsigned {k}={v};\n' for k,v in values.items()))
    original=Path(fg4.ORIGINAL).stem
    (b/'fg_import.def').write_text('LIBRARY '+fg4.ORIGINAL+'\nEXPORTS\nffxConfigure\n')
    names=['ffxConfigure','ffxCreateContext','ffxDestroyContext','ffxDispatch','ffxQuery']
    (b/'fg_exports.def').write_text('EXPORTS\nffxConfigure=configure4 @1\n'+
        ''.join(f'{name}={original}.{name} @{i}\n' for i,name in enumerate(names[1:],2)))
    sp.run(['dlltool','-d',b/'fg_import.def','-l',b/'fg_original.a'],check=True)
    lib=core/'fg4.dll'
    sp.run(['g++','-std=c++17','-static','-O2','-s','-shared','-Wl,--no-insert-timestamp',
            'src/fg_proxy.cpp',b/'fg_exports.def',b/'fg_original.a','-luser32','-o',lib],check=True)
    pe=pefile.PE(str(lib))
    symbols={s.name.decode():s for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert sorted(symbols)==sorted(names)
    for i,name in enumerate(names,1):
        assert symbols[name].ordinal==i
        assert symbols[name].forwarder==(None if i==1 else (original+'.'+name).encode())
    assert fg4.ORIGINAL in [d.dll.decode() for d in pe.DIRECTORY_ENTRY_IMPORT]
    pe.close()
