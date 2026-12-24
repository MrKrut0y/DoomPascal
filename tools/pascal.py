"""Temporary installation and local conversion for the Steam 27066359 alpha."""
import concurrent.futures as futures
import ctypes, hashlib, json, os, re, shutil, subprocess, sys, time, winreg
from pathlib import Path
import promote, translate as tr

ROOT = Path(getattr(sys, '_MEIPASS', Path.cwd()))
HOME = Path(os.environ['LOCALAPPDATA']) / 'DoomPascalAlpha1'
SYSTEM = Path(os.environ['SystemRoot']) / 'System32'
CFG = 'launcherData/base/configs/launcher.cfg'
DLL = 'vulkan-1.dll'
REAL = 'vulkan-1_real.dll'
THANOS = '49ad63b2e069d7e2dacc656f1ecbd4992abbf8d2af9e70ecabb887a859fff911'
ORIGINAL = '24625ee1ee863af4e2d60a73d5f8b8123399dba72fa9a2245513d3afdd23dabf'
EXES = {'DOOMTheDarkAges.exe':'80ae52b96b0060122a8b4ea402490b838e5b791c5d5d2f161d970556e3d86d6f',
        'idTechLauncher.exe':'6c71b3d6d010d5a8035bda88e002105ab8c00eea20589f338b12511fccaf71cc'}
FLAGS = '-applaunch 3017860 +r_allowRayTracingOnOlderGPUs 1 +r_rayTraceOpaqueUseRayQueries 0 +r_irradianceVolume 0 +r_raytracedReflections 0'.split()
STATE = HOME/'session.json'

def demand(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def digest(path):
    if not path.exists():
        return None
    with path.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()

def atomic(path, data):
    tmp = path.with_name(path.name+'.pascal-tmp')
    with tmp.open('xb') as f:
        f.write(data)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def locate():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam') as key:
        steam = Path(winreg.QueryValueEx(key,'SteamPath')[0])
    libraries = (steam/'steamapps/libraryfolders.vdf').read_text(encoding='utf-8-sig')
    for lib in [steam]+[Path(s.replace('\\\\','\\')) for s in re.findall(r'"path"\s+"([^"]+)"',libraries)]:
        acf = lib/'steamapps/appmanifest_3017860.acf'
        if not acf.exists():
            continue
        data = acf.read_text(encoding='utf-8-sig')
        name = re.search(r'"installdir"\s+"([^"]+)"', data, re.I)[1]
        demand(Path(name).name==name and name not in ('.','..'), 'Invalid Steam path')
        return steam/'steam.exe', lib/'steamapps/common'/name
    raise RuntimeError('Steam installation of DOOM The Dark Ages not found.')

def processes():
    listing = subprocess.check_output([SYSTEM/'tasklist.exe','/fo','csv','/nh'],timeout=15)
    demand(b'","' in listing, 'Cannot read Windows process list.')
    return {line.split(b'"')[1].lower() for line in listing.splitlines() if line.startswith(b'"')}

def busy():
    return bool(processes() & {n.lower().encode() for n in EXES})

def inspect(game):
    for name, expected in {**EXES,CFG:ORIGINAL}.items():
        demand(digest(game/name)==expected, 'Unsupported file or Steam update: '+name)
    loader = digest(SYSTEM/DLL)
    demand(loader and loader == (ROOT/'loader.sha256').read_text().strip(), 'Unverified Vulkan loader version.')
    demand(digest(game/REAL) in (None,loader), 'Unknown local Vulkan loader.')
    demand(digest(game/DLL) in (None,THANOS), 'Unknown local Vulkan proxy. No changes made.')
    demand(digest(ROOT/'proxy.dll')==(ROOT/'proxy.sha256').read_text().strip(),'Package mismatch')
    for name in [CFG,DLL,REAL]:
        p=game/name
        demand(not p.is_symlink() and p.resolve().is_relative_to(game.resolve()),'Unexpected link')

def install(game):
    inspect(game)
    orig=(game/CFG).read_bytes()
    new=orig.replace(b'rgl_minNvidiaDriverVersion 59636', b'rgl_minNvidiaDriverVersion 58278')
    demand(orig!=new, 'Unexpected driver configuration')
    new+=b'\r\nrgl_showHAGSStartupWarning 0\r\n'
    files={REAL:(SYSTEM/DLL).read_bytes(), CFG:new, DLL:(ROOT/'proxy.dll').read_bytes()}
    plans={}
    for name,data in files.items():
        target=game/name
        before=digest(target)
        if before:
            atomic(HOME/target.name,target.read_bytes())
            demand(digest(HOME/target.name)==before,'Backup failed')
        plans[name]=[before,hashlib.sha256(data).hexdigest()]
    atomic(STATE,json.dumps([str(game),plans]).encode())
    for name,data in files.items():
        before,after=plans[name]
        demand(digest(game/name)==before,'File changed during setup')
        if before!=after:
            atomic(game/name,data)
        demand(digest(game/name)==after,'Install failed')

def restore(game):
    if not STATE.exists():
        return
    saved,plans=json.loads(STATE.read_text())
    demand(Path(saved)==game and set(plans)=={DLL,REAL,CFG},'Backup belongs to a different installation')
    demand(not busy(),'Close the game first and run Restore.cmd')
    for name in [DLL,CFG,REAL]:
        target=game/name
        before,after=plans[name]
        now=digest(target)
        if now==before:
            continue
        demand(now==after,'External changes detected, preserving '+name)
        if before:
            backup=HOME/target.name
            demand(digest(backup)==before,'Backup mismatch: '+name)
            atomic(target,backup.read_bytes())
        else:
            target.unlink()
        demand(digest(target)==before,'Restore failed: '+name)
    STATE.unlink()
    print('Original files restored and verified.')

def prepare():
    for d in [tr.queue,tr.cache,tr.target,Path('evidence')]:
        d.mkdir(parents=True,exist_ok=True)
    promote.tools=ROOT/'spvtools'
    for line in Path('evidence/local.jsonl').read_text().splitlines() if Path('evidence/local.jsonl').exists() else ():
        try:
            row=json.loads(line)
            if row.get('validation')=='PASS' and row.get('version')==tr.version:
                tr.known[row['sha256']]=row
        except (ValueError,KeyError):
            continue

def serve(launch):
    prepare()
    seen=set(tr.queue.glob('*.request'))
    pending={}
    active=False
    last=0
    start=time.monotonic()
    total=0
    print('Ready. Leave this window open until the game closes.',flush=True)
    launch()
    with futures.ThreadPoolExecutor(5) as pool:
        while True:
            for path in tr.queue.glob('*.request'):
                if path not in seen and tr.pattern.fullmatch(path.name):
                    seen.add(path)
                    pending[pool.submit(tr.process,path)]=path
            for job in list(pending):
                if not job.done():
                    continue
                path=pending.pop(job)
                try:
                    row=job.result()
                except Exception as ex:
                    tr.publish(path.with_suffix('.failed'),b'failed')
                    row={'validation':'STOP','reason':type(ex).__name__}
                with Path('evidence/local.jsonl').open('a') as log:
                    log.write(json.dumps(row)+'\n')
                total+=1
                if total%25==0 or row.get('validation')!='PASS':
                    print('Shaders:',total,row.get('validation'),row.get('reason',''),flush=True)
            now=time.monotonic()
            if now-last>2:
                last=now
                if busy():
                    active=True
                elif active and not pending:
                    return
                elif now-start>180 and not active:
                    raise RuntimeError('Steam did not start the game within 3 minutes.')
            time.sleep(.025)

def main():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.restype=ctypes.c_void_p
    lock=k.CreateMutexW(None,False,'Local\\DoomPascalAlpha1')
    demand(lock and ctypes.get_last_error()!=183,'Another launcher is running.')
    HOME.mkdir(parents=True,exist_ok=True)
    os.chdir(HOME)
    steam,game=locate()
    demand(not busy(),'Close DOOM and the game launcher first.')
    restore(game)
    if '--restore' in sys.argv:
        return
    inspect(game)
    print('Compatible Steam files:',game,flush=True)
    if '--check' in sys.argv:
        return
    demand(b'steam.exe' in processes(),'Start Steam first.')
    print('Experimental build. Flicker and crashes possible. Use a spare save slot.')
    try:
        install(game)
        serve(lambda:subprocess.Popen([steam,*FLAGS],cwd=steam.parent))
    finally:
        restore(game)

if __name__=='__main__':
    try:
        main()
    except (Exception,KeyboardInterrupt) as e:
        print('STOP:',e,'\nAfter closing the game, use Restore.cmd if necessary.')
        sys.exit(1)
