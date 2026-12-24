"""Rebuild and revalidate all unique runtime modules with the current translator."""
from translate import version,cache,target
from batch import analyze
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
files=sorted(cache.glob('module-*.spv'))
assert files
target.mkdir(exist_ok=True,parents=True)
with ThreadPoolExecutor(5) as pool:
    rows=[dict(r,version=version) for r in pool.map(analyze,files)]
Path('evidence/runtime-rechecked.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
print('rechecked',len(files),'valid',sum(r['validation']=='PASS' for r in rows))
for r in rows:
    if 'reason' in r:print(r['sha256'][:12],r['reason'][:100])
if any('reason' in r for r in rows):raise SystemExit(1)
