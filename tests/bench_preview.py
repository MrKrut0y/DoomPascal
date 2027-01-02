"""Compare static CPU preview and Lab 10, alternating the order of each pair."""
from pathlib import Path
from statistics import median
import json
import subprocess

root=Path(__file__).resolve().parents[1]
results={k:dict(registers=[],adjacent=[],maximum=[]) for k in ('old','new')}
for label,headers in [('old','../cpu-lab10/src'),('new','src')]:
    for kind,src in [('reg','fma231_perf'),('mixed','block_perf')]:
        cmd=['g++','-std=c++17','-O2','-static','-mno-avx','-I'+headers]
        if label=='new':cmd.append('-DPREVIEW')
        subprocess.run(cmd+[f'tests/{src}.cpp','-o',f'build/{label}-{kind}.exe'],cwd=root,check=True)

def lines(label,kind,*args):
    return subprocess.check_output([root/f'build/{label}-{kind}.exe',*args],text=True).splitlines()

print('50,000 chains vs hardware',lines('new','mixed'),flush=True)
for i in range(12):
    for label in (('new','old') if i%2 else ('old','new')):
        reg=lines(label,'reg')
        seq=lines(label,'mixed','normal')
        if i<2:continue
        out=results[label]
        out['registers'].append(4*median(map(float,reg)))
        for j,k in enumerate(('adjacent','maximum')):
            variant,calls,us=seq[j].split()
            assert int(variant)==j and int(calls)==(40000 if j and label=='old' else 20000)
            out[k].append(float(us))
for key in results['new']:
    old,new=(median(results[label][key]) for label in ('old','new'))
    print(key,'us/chain',round(old,4),round(new,4),'time saved %',round((1-new/old)*100,1))
(root/'build/preview-us.json').write_text(json.dumps(results,indent=2))
