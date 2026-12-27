from pathlib import Path
import os,json,sys,collections,hashlib,concurrent.futures
sys.path.insert(0,'tools')
import translate as tr
tr.select('rt_off')
h=Path(os.environ['LOCALAPPDATA'])/'DoomPascalAlpha1'
rows={r['sha256']:r for r in map(json.loads,(h/'evidence/local.jsonl').read_text().splitlines()) if r.get('validation')=='PASS'}
Path('build/amd2').mkdir(parents=True,exist_ok=True)
def run(k):
    f=h/'logs/runtime'/('module-'+k+'.spv')
    assert hashlib.sha256(f.read_bytes()).hexdigest()==k
    stage=rows[k]['stage']
    if stage not in ('Vertex','Fragment','GLCompute'):return stage+' omitted'
    r=tr.analyze(f)
    if r['validation']!='PASS':return 'STOP '+r['reason'].splitlines()[0][:115]
    return stage+' validated'
with concurrent.futures.ThreadPoolExecutor(5) as pool:
    stats=collections.Counter(pool.map(run,rows))
print(stats)
assert stats and not any(k.startswith('STOP') for k in stats)
