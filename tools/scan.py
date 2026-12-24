"""Look for whole, plain SPIR-V headers in in-memory copies. No extraction or archive changes."""
from pathlib import Path
import re,struct,collections,json
game=Path(r"C:\Program Files (x86)\Steam\steamapps\common\DOOMTheDarkAges")
def scan(b):
    matches=collections.Counter()
    for m in re.finditer(rb'\x03\x02\x23\x07',b):
        i=m.start()
        matches['magic']+=1
        if i+28>len(b):continue
        version,gen,bound,schema,first=struct.unpack_from('<5I',b,i+4)
        if version not in range(0x10000,0x10700,256) or schema or not 0<bound<0x400000 or first!=0x20011:continue
        matches['headers']+=1
        j=i+20
        while j+8<=len(b) and b[j:j+4]==b'\x11\x00\x02\x00':
            matches['cap'+str(struct.unpack_from('<I',b,j+4)[0])]+=1
            j+=8
    return dict(matches)
if __name__=='__main__':
    result={}
    for f in [*Path('originals').glob('*.exe'),*sorted((game/'base').rglob('*.resources')),*Path('Thanos_wrapper-main').rglob('*.spv')]:
        b=f.read_bytes()
        result[f.name]={'size':len(b),**scan(b)}
        del b
    Path('evidence/resource-scan.json').write_text(json.dumps(result,indent=2))
    print(len(result),'files',sum(i['size'] for i in result.values()),'bytes')
    print([(k,v) for k,v in result.items() if 'headers' in v][:8])
