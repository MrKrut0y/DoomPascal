"""Build a small SPIR-V 1.3 compute kernel without a toolchain install.
Input binding 0: vec4(linearAlbedo.rgb, worldNormal.y) per pixel.
Output binding 1: vec4(hemispherical diffuse.rgb, 1).
Dispatch exactly width/8 x height/8 workgroups. Width is a uint push constant.
"""
from struct import pack,unpack
from pathlib import Path
words=[0x07230203,0x10300,0,0,0]
ids={}
def op(code,*operands):
    words.append(((len(operands)+1)<<16)|code)
    for x in operands:
        words.append(ids.setdefault(x,len(ids)+1) if isinstance(x,str) else x)
def f(v):return unpack('<I',pack('<f',v))[0]
op(17,1) # Shader
op(14,0,1) # Logical GLSL450
op(15,5,'main',0x6e69616d,0,'gid')
op(16,'main',17,8,8,1)
op(71,'gid',11,28) # GlobalInvocationId
op(71,'array',6,16) # ArrayStride
for ty in ['block','push']:
    op(71,ty,2)
    op(72,ty,0,35,0)
for i,var in enumerate(['src','dst']):
    op(71,var,34,0);op(71,var,33,i)
op(71,'src',24);op(71,'dst',25)
op(19,'void');op(33,'fn','void')
op(21,'uint',32,0);op(22,'float',32)
op(23,'u3','uint',3);op(23,'v4','float',4)
op(29,'array','v4');op(30,'block','array');op(30,'push','uint')
for p,storage,ty in [('p_inv',1,'u3'),('p_buf',12,'block'),('p_pix',12,'v4'),('p_push',9,'push'),('p_uint',9,'uint')]:
    op(32,p,storage,ty)
op(43,'uint','zero',0)
for name,value in [('scale',0.10),('base',0.20),('one',1.0)]:
    op(43,'float',name,f(value))
op(59,'p_inv','gid',1);op(59,'p_buf','src',12);op(59,'p_buf','dst',12);op(59,'p_push','pc',9)
op(54,'void','main',0,'fn');op(248,'entry')
op(61,'u3','xyz','gid')
op(81,'uint','x','xyz',0);op(81,'uint','y','xyz',1)
op(65,'p_uint','pw','pc','zero');op(61,'uint','width','pw')
op(132,'uint','row','width','y');op(128,'uint','idx','row','x')
op(65,'p_pix','read','src','zero','idx');op(61,'v4','pixel','read')
op(81,'float','ny','pixel',3)
op(133,'float','s','ny','scale');op(129,'float','factor','base','s')
op(142,'v4','lit','pixel','factor');op(82,'v4','result','one','lit',3)
op(65,'p_pix','write','dst','zero','idx');op(62,'write','result')
op(253);op(56)
words[3]=len(ids)+1
if __name__=='__main__':
    Path('build/ambient.spv').write_bytes(pack('<%dI'%len(words),*words))
