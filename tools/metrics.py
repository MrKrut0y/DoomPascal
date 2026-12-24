"""Summarize live tests without handles, filesystem locations or game material."""
from pathlib import Path
from collections import Counter
import json, re
rows=[]
for path in sorted(Path('logs').glob('doom-vk-*.log'),key=lambda f:f.stat().st_mtime):
    text=path.read_text()
    if 'replace #' not in text and 'runtime replacement' not in text:continue
    lines=text.splitlines()
    def count(prefix):
        return sum(t.startswith(prefix) for t in lines)
    def results(prefix):
        return dict(Counter(t.split('result=')[-1].split()[0] for t in lines if t.startswith(prefix)))
    rows.append(dict(pid=int(path.stem.split('-')[2]),tick=int(path.stem.split('-')[3]),cache=count('replace #'),
        swapchains=[dict((k,int(v)) for k,v in re.findall(r'(\w+)=(-?\d+)',t))
                    for t in lines if t.startswith('swapchain width=')],
        runtime=count('runtime replacement'),shader=results('shader result='),
        graphics=results('graphics n='),compute=results('compute n='),rt=results('RT n='),
        deferred=results('deferred result='),present=results('present index='),
        rejected=count('capture STOP'),controlled_end=count('COLLECT end')>0))
Path('evidence/pipeline-metrics.json').write_text(json.dumps(rows,indent=2)+'\n',newline='\n')
for r in rows:print(r)
