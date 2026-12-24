"""Convert local Vulkan traces into shareable counts. Omit handles and paths."""
from pathlib import Path
from collections import Counter
import re,json,sys
def summarize(file):
    lines=file.read_text().splitlines()
    matches=[m.groupdict() for l in lines if (m:=re.fullmatch(
        r'SPV hash=(?P<hash>\w+) bytes=(?P<bytes>\d+) stage=(?P<stage>\d+) RayQuery=(?P<rq>\d+) RT=(?P<rt>\d+) Float16=(?P<fp>\d+) Mesh=(?P<mesh>\d+)',l))]
    stages={}
    for m in matches:
        stats=stages.setdefault(m['stage'],Counter())
        stats['total']+=1
        for k in ['rq','fp','rt','mesh']:stats[k]+=int(m[k])>0
        stats['rq+fp']+=int(m['rq'])>0 and int(m['fp'])>0
    return {'pid':int(file.name.split('-')[2]),
            'requested':[l.split()[1] for l in lines if l.startswith('enable ')],
            'device':[l for l in lines if l.startswith(('vkCreateDevice result','driver exclude','driver shader','GDPA vkGetAccelerationStructureBuildSizesKHR','STOP '))],
            'samples':len(matches),'distinct_hashes':len({m['hash'] for m in matches}),
            'stages':stages,
            'rejected':lines.count('capture STOP shader'),
            'null_stages':sum(bool(re.match('stage=.*module=0+$',l)) for l in lines),
            'results':Counter(l for l in lines if l.startswith(('RT n=','graphics n=','compute n=')))}
if __name__=='__main__':
    result=[]
    for pid in sys.argv[1:] or ['4828','21856','10296','9104','14104']:
        file,=Path('logs').glob(f'doom-vk-{int(pid)}-*.log')
        result.append(summarize(file))
    Path('evidence/launches.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result[-1],indent=2))
