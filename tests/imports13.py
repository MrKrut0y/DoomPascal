from pathlib import Path
import sys,pefile
sys.path.insert(0,"tools")
import pascal
known=set(Path('tools/vk13.txt').read_text().splitlines())
for n in pascal.EXES:
    pe=pefile.PE(str(pascal.locate()[1]/n),fast_load=True)
    pe.parse_data_directories(directories=[1,13])
    imports=[i.name.decode() if i.name else 'ordinal' for typ in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT') for d in getattr(pe,typ,[]) if b'vulkan' in d.dll.lower() for i in d.imports]
    print(n,len(imports),set(imports)-known)
    assert imports and set(imports)<=known
