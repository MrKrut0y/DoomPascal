"""Local SPIR-V file queue. Takes raw modules and returns only checked conversions.
Run in the project directory before launching the experimental 'live' configuration.
"""
import argparse, concurrent.futures, json, re, time, hashlib, threading
from pathlib import Path
import batch, amd_batch, promote, loopcap, slim
from batch import analyze

queue=Path('build/channel')
cache=Path('logs/runtime')
target=Path('build/batch')
pattern=re.compile(r'^(\d+)-(\d+)-(\d+)\.request$')
locks=[threading.Lock() for _ in range(256)]
known={}
import sys
source=Path(sys._MEIPASS)/'tools' if hasattr(sys,'_MEIPASS') else Path(__file__).resolve().parent
version=hashlib.sha256((source/'promote.py').read_bytes()+(source/'batch.py').read_bytes()).hexdigest()
pascal_version=version
raster=False
keep_fp16=False
logfile=Path('evidence/local.jsonl')

def select(profile):
    # The launcher holds the session mutex. Choose before starting worker threads.
    global raster,keep_fp16,version,analyze,target,logfile
    if profile not in ('pascal','rt_off','rt_off_native'):raise ValueError(profile)
    known.clear()
    keep_fp16=profile=='rt_off_native'
    raster=keep_fp16 or profile=='rt_off'
    promote.env='vulkan1.3' if raster else 'vulkan1.4'
    analyze=amd_batch.analyze if raster else batch.analyze
    target=Path('build/polaris-lab3-fp32' if raster else 'build/batch')
    logfile=Path('evidence/polaris-lab3-fp32.jsonl' if raster else 'evidence/local.jsonl')
    # A changed loop cap or slimming must not reuse older conversions.
    version=hashlib.sha256(pascal_version.encode()+b''.join((source/name).read_bytes() for name in ('amd_batch.py','loopcap.py','slim.py'))).hexdigest() if raster else pascal_version

    if keep_fp16:
        target=Path('build/polaris-lab3-fp16')
        logfile=Path('evidence/polaris-lab3-fp16.jsonl')
        version+='-native'

def publish(path,data):
    partial=path.with_suffix('.part')
    partial.write_bytes(data)
    partial.replace(path)
def process(path):
    if not 20<=path.stat().st_size<=4194304:raise ValueError('request length')
    raw=path.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    with locks[int(sha[:2],16)]:
        return convert(path,raw,sha)
def convert(path,raw,sha):
    src=cache/f'module-{sha}.spv'
    # Name by SHA-256, independent of the short trace ID.
    if not src.exists():src.write_bytes(raw)
    if src.read_bytes()!=raw:raise ValueError('source mismatch')
    previous=known.get(sha)
    converted=target/src.name
    if previous and converted.exists() and previous.get('version')==version:
        data=converted.read_bytes()
        if hashlib.sha256(data).hexdigest()==previous['converted_sha256']:
            publish(path.with_suffix('.output'),data)
            return dict(previous,cached=True)
    if raster and slim.selected(raw):row=slim.analyze(src,target)
    else:
        row=analyze(src,keep_fp16=keep_fp16,target=target) if raster else analyze(src)
        if raster and row['validation']=='PASS':loopcap.cap(raw,target/src.name,row)
    # Usable now, but no later lookup accepts this version, so the cap is tried again.
    row['version']='retry' if row.get('retry') else version
    if row['validation']!='PASS':
        publish(path.with_suffix('.failed'),b'unsupported')
    else:
        converted=(target/src.name).read_bytes()
        if hashlib.sha256(converted).hexdigest()!=row['converted_sha256']:raise ValueError('output mismatch')
        known[sha]=row
        publish(path.with_suffix('.output'),converted)
    return row
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=180)
    parser.add_argument('--limit',type=int,default=400)
    parser.add_argument('--warm',action='store_true')
    args=parser.parse_args()
    for p in [queue,cache,target]:p.mkdir(exist_ok=True,parents=True)
    for log in sorted(Path('evidence').glob('runtime-*.jsonl')):
        for line in log.read_text().splitlines():
            r=json.loads(line)
            if r['validation']=='PASS' and r.get('version')==version:known[r['sha256']]=r
    if args.warm:
        from promote import validate
        # Recheck existing local artifacts before using an older trace as cache.
        prev={}
        for log in sorted(Path('evidence').glob('runtime-*.jsonl')):
            for line in log.read_text().splitlines():
                r=json.loads(line)
                if r['validation']=='PASS' and not r.get('version'):prev[r['sha256']]=r
        for sha,r in prev.items():
            f=target/f'module-{sha}.spv'
            if f.exists() and hashlib.sha256(f.read_bytes()).hexdigest()==r['converted_sha256']:
                validate(f);known[sha]=dict(r,version=version)
    start=time.monotonic()
    seen=set(queue.glob('*.request'))
    finished=0
    last=start
    report=Path('evidence')/f'runtime-{int(time.time())}.jsonl'
    print('ready',report,flush=True)
    pending={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        while time.monotonic()-start<args.seconds or pending:
            if time.monotonic()-start<args.seconds and (not finished or pending or time.monotonic()-last<35):
                for path in sorted(queue.glob('*.request')):
                    if len(pending)+finished>=args.limit:break
                    if path in seen or not pattern.fullmatch(path.name):continue
                    seen.add(path);pending[pool.submit(process,path)]=path
            for future in list(pending):
                if not future.done():continue
                path=pending.pop(future)
                try:row=future.result()
                except Exception as error:
                    publish(path.with_suffix('.failed'),b'conversion failed')
                    row={'validation':'STOP','reason':type(error).__name__}
                finished+=1;last=time.monotonic()
                with report.open('a') as log:log.write(json.dumps(row)+'\n')
                if finished%20==0 or row['validation']!='PASS':
                    print(finished,row['validation'],row.get('reason','')[:120],flush=True)
            if finished>=args.limit or (finished and not pending and time.monotonic()-last>35):break
            time.sleep(.025)
    print('converted requests',finished)
if __name__=='__main__':main()
