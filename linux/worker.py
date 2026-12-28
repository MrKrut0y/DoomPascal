"""Local Pascal translator. Serve a private Unix socket only for one game session."""
import contextlib,hashlib,os,shutil,socketserver,struct,subprocess,sys,tempfile,threading
from pathlib import Path

HERE=Path(__file__).resolve().parent
TOOLS=HERE/'translator' if (HERE/'translator').is_dir() else HERE.parent/'tools'
LIMIT=4194304
WORD=struct.Struct('<I')

def tools():
    found={}
    for name in ('as','dis','val'):
        path=shutil.which('spirv-'+name)
        if not path:raise RuntimeError('Pascal and RT Off require spirv-tools (spirv-as, spirv-dis, spirv-val) in PATH.')
        found[name]=str(Path(path).resolve())
    return found

def ordered_queries(lines):
    # A private RayQuery pointer becomes a float pointer. A valid source can
    # declare float later. Move only the dependency-free OpTypeFloat if needed.
    from batch import parse
    defs=parse(lines)
    types={i for i,v in defs.items() if v[0]=='OpTypeRayQueryKHR'}
    if types:
        ptr=next((j for j,l in enumerate(lines) if 'OpTypePointer' in l and l.split()[-1] in types),None)
        fp=next((j for j,l in enumerate(lines) if l.split()[2:]==['OpTypeFloat','32']),None)
        if ptr is not None and fp is not None and ptr<fp:
            lines=list(lines)
            lines.insert(ptr,lines.pop(fp))
    return original_queries(lines)

original_queries=None

def setup(mode='pascal'):
    global original_queries
    bins=tools()
    sys.path.insert(0,str(TOOLS))
    import promote,batch
    if original_queries is None:original_queries=batch.no_hits
    batch.no_hits=ordered_queries
    def call(name,*args):
        return subprocess.run([bins[name],*args],capture_output=True,check=True,text=True,timeout=15).stdout
    promote.call=batch.call=call
    promote.env='vulkan1.3'
    signature=hashlib.sha256(Path(__file__).read_bytes())
    for name in ('promote.py','batch.py'):
        signature.update((TOOLS/name).read_bytes())
    for name in bins:
        signature.update(call(name,'--version').encode())
    if mode in ('rt_off','rt_off_native'):
        import amd_batch
        amd_batch.no_hits=ordered_queries
        amd_batch.call=call
        signature.update((TOOLS/'amd_batch.py').read_bytes())
        return amd_batch, mode+'-'+signature.hexdigest()[:24]
    return batch,signature.hexdigest()[:24]

def cache_home():
    return Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache').resolve()/'doompascal'

def check(mode='pascal'):
    _,key=setup(mode)
    print(mode,'translator:',key,flush=True)

class Server(socketserver.ThreadingUnixStreamServer):
    request_queue_size=64
    daemon_threads=False
    block_on_close=True
    def __init__(self,path,batch,store):
        self.batch=batch
        self.store=store
        self.locks=[threading.Lock() for _ in range(64)]
        self.slots=threading.Semaphore(5)
        super().__init__(path,Handler)
    def process(self,data):
        digest=hashlib.sha256(data).hexdigest()
        with self.locks[int(digest[:2],16)%64], self.slots:
            cached=self.store/digest
            if cached.is_file() and cached.stat().st_size<=LIMIT+32:
                blob=cached.read_bytes()
                if len(blob)>=52 and hashlib.sha256(blob[32:]).digest()==blob[:32]:
                    return blob[32:]
            src=Path('module-'+digest+'.spv')
            src.write_bytes(data)
            if self.store.name.startswith('rt_off_native-'):
                row=self.batch.analyze(src,keep_fp16=True)
            else:
                row=self.batch.analyze(src)
            if row['validation']!='PASS':
                raise ValueError('SPIR-V validation failed: '+row.get('reason','')[:120])
            result=(Path('build/amd2' if self.batch.__name__=='amd_batch' else 'build/batch')/src.name).read_bytes()
            if len(result)>LIMIT or hashlib.sha256(result).hexdigest()!=row['converted_sha256']:
                raise ValueError('invalid translator output')
            with tempfile.NamedTemporaryFile(dir=self.store,delete=False) as temp:
                temp.write(hashlib.sha256(result).digest()+result)
            os.replace(temp.name,cached)
            return result

class Handler(socketserver.StreamRequestHandler):
    timeout=50
    def handle(self):
        try:
            size,=WORD.unpack(self.rfile.read(4))
            if not 20<=size<=LIMIT or size%4:raise ValueError('bad size')
            data=self.rfile.read(size)
            if len(data)!=size or data[:4]!=b'\x03\x02#\x07':raise ValueError('bad SPIR-V')
            result=self.server.process(data)
        except Exception as exc:
            print('DoomPascal worker:',str(exc)[:180],file=sys.stderr,flush=True)
            result=b''
        try:self.wfile.write(WORD.pack(len(result))+result)
        except OSError:pass

@contextlib.contextmanager
def session(mode='pascal'):
    batch,key=setup(mode)
    base=cache_home()
    store=base/key
    store.mkdir(mode=0o700,parents=True,exist_ok=True)
    cwd=Path.cwd()
    with tempfile.TemporaryDirectory(prefix='run-',dir=base) as temp:
        path=str(Path(temp)/'s')
        if len(os.fsencode(path))>=108:raise RuntimeError('XDG_CACHE_HOME is too long for a Unix socket')
        os.chdir(temp)
        try:
            Path('build/amd2' if mode in ('rt_off','rt_off_native') else 'build/batch').mkdir(parents=True)
            with Server(path,batch,store) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:yield path,cwd
                finally:
                    server.shutdown()
                    thread.join()
        finally:os.chdir(cwd)

def launch(cmd,env,game_dir=None):
    with session(env['DOOMPASCAL_PROFILE']) as (path,cwd):
        return subprocess.run(cmd,cwd=game_dir or cwd,env=dict(env,DOOMPASCAL_WORKER=path)).returncode
