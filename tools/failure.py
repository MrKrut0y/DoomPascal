"""Local triage of the game's minidump. Only print exception and game graphics-related evidence."""
from pathlib import Path
from struct import unpack_from
import tempfile,sys
p=Path(sys.argv[1]) if len(sys.argv)>1 else max(Path(tempfile.gettempdir()).glob('TitanSteam*.dmp'),key=lambda f:f.stat().st_mtime)
b=p.read_bytes()
assert b[:4]==b'MDMP'
def u(i):return unpack_from('<I',b,i)[0]
def q(i):return unpack_from('<Q',b,i)[0]
d={u(i):u(i+8) for i in range(u(12),u(12)+12*u(8),12)}
ex=d[6]
print(p.name,'exception',hex(u(ex+8)), 'execute-null', q(ex+24)==0 and q(ex+40)==8)
modules=[]
for i in range(d[4]+4,d[4]+4+108*u(d[4]),108):
    r=u(i+20)
    name=Path(b[r+4:r+4+u(r)].decode('utf-16-le')).name
    modules.append((q(i),q(i)+u(i+8),name))
    if q(i)<=q(ex+24)<q(i)+u(i+8):print('fault',name,hex(q(ex+24)-q(i)))
# BugSplat can report the dump writer's thread ID. Use the x64 exception context's
# stack location instead. These are candidates only, not an unwound stack.
rsp=q(u(ex+164)+152)
for i in range(d[5]+4,d[5]+4+16*u(d[5]),16):
    if not q(i)<=rsp<q(i)+u(i+8):continue
    stack=u(i+12)+rsp-q(i)
    for off in range(stack,min(stack+512,u(i+12)+u(i+8))-7,8):
        for a,z,name in modules:
            if a<=q(off)<z:print("stack candidate",hex(off-stack),name,hex(q(off)-a))
for text in ['shaderFloat16 is required','Could not find support for update after bind','Could not find support for runtime descriptor array','raytracing_incompatible_gpu']:
    if any(text.encode(enc) in b for enc in ('ascii','utf-16-le')):print('diagnostic string present:',text)
