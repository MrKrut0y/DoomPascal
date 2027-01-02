"""Temporary installation and local conversion for Steam, Xbox and direct launches."""
from contextlib import nullcontext
import xbox_game as xbox
import concurrent.futures as futures
import ctypes, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
import promote, translate as tr, preload, rtstats
from gameprocess import processes
import gpucheck, launcher_config, installations
import pipeline_trace, fg4

ROOT = Path(getattr(sys, '_MEIPASS', Path.cwd()))
HOME = Path(os.environ['LOCALAPPDATA']) / 'DoomPascalAlpha1'
SYSTEM = gpucheck.system_dir()
CFG = 'launcherData/base/configs/launcher.cfg'
DLL = 'vulkan-1.dll'
REAL = 'vulkan-1_real.dll'
THANOS = '49ad63b2e069d7e2dacc656f1ecbd4992abbf8d2af9e70ecabb887a859fff911'
ORIGINAL = '24625ee1ee863af4e2d60a73d5f8b8123399dba72fa9a2245513d3afdd23dabf'
EXES = {'DOOMTheDarkAges.exe':'80ae52b96b0060122a8b4ea402490b838e5b791c5d5d2f161d970556e3d86d6f',
        'idTechLauncher.exe':'6c71b3d6d010d5a8035bda88e002105ab8c00eea20589f338b12511fccaf71cc'}
FLAGS = '-applaunch 3017860 +r_allowRayTracingOnOlderGPUs 1 +r_rayTraceOpaqueUseRayQueries 0 +r_irradianceVolume 0 +r_raytracedReflections 0'.split()
STATE = HOME/'session.json'
tr.queue=Path('build/channel-v3')

def demand(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def digest(path):
    if not path.exists():
        return None
    with path.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()

def atomic(path, data, *, expected=None):
    tmp = path.with_name(path.name+'.pascal-tmp')
    with tmp.open('xb') as f:
        f.write(data)
    try:
        if expected is not None:
            demand(digest(path)==expected,'File changed during recovery: '+path.name)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def locate():
    return installations.find()

def busy():
    return bool(processes() & {n.lower() for n in EXES})

LIBS={'native_rt':'native','pascal':'proxy','rt_off':'amd','rt_off_native':'off-native'}

def inspect(game,verified=None,profile='pascal',nvidia=False,*,direct_hash=None,package=None,nvidia_version=None):
    if package is not None:
        demand(direct_hash is None,'Conflicting launch methods.')
        xbox.verify(package,game)
    elif direct_hash is None:
        for name, expected in EXES.items():
            demand(digest(game/name)==expected, 'Unsupported file or Steam update: '+name)
    else:
        installations.validate_direct(game)
        demand(digest(game/installations.EXE)==direct_hash,'Game executable changed during setup.')

    loader = digest(SYSTEM/DLL)
    trusted=verified or (ROOT/'loader.sha256').read_text().strip()
    demand(loader and loader==trusted, 'Unverified Vulkan loader version.')
    demand(digest(game/REAL) in (None,loader), 'Unknown local Vulkan loader.')
    demand(digest(game/DLL) in (None,THANOS), 'Unknown local Vulkan proxy. No changes made.')
    lib=LIBS[profile]
    demand(digest(ROOT/(lib+'.dll'))==(ROOT/(lib+'.sha256')).read_text().strip(),'Package mismatch')
    patch = package is None and direct_hash is None and (profile=='pascal' or (profile=='rt_off' and nvidia))
    targets = (DLL,REAL,CFG) if patch else (DLL,REAL)
    for name in targets:
        p=game/name
        demand(not p.is_symlink() and p.resolve().is_relative_to(game.resolve()),'Unexpected link')
    if patch:
        return launcher_config.read(game/CFG,patch=True,nvidia_version=nvidia_version)
    return None

def guard_files(game):
    for name in (fg4.LOADER,fg4.ORIGINAL,fg4.PROVIDER):
        path=game/name
        demand(not path.is_symlink() and path.resolve().is_relative_to(game.resolve()),'Unexpected FidelityFX link')
    demand(not (game/fg4.ORIGINAL).exists(),'Existing FSR backup. Disable the FSR guard.')
    demand(digest(game/fg4.LOADER)==fg4.KNOWN_LOADER and digest(game/fg4.PROVIDER)==fg4.KNOWN_PROVIDER,
           'Unverified FidelityFX version. Disable the FSR guard.')
    data=(ROOT/'fg4.dll').read_bytes()
    demand(hashlib.sha256(data).hexdigest()==(ROOT/'fg4.sha256').read_text().strip(),'FSR guard package mismatch.')
    original=(game/fg4.LOADER).read_bytes()
    demand(hashlib.sha256(original).hexdigest()==fg4.KNOWN_LOADER,'FidelityFX loader changed.')
    return {fg4.ORIGINAL:original,fg4.LOADER:data}

def install(game,verified=None,profile='pascal',nvidia=False,*,direct_hash=None,package=None,nvidia_version=None,fg_guard=False):
    config=inspect(game,verified,profile,nvidia,direct_hash=direct_hash,package=package,nvidia_version=nvidia_version)
    files={REAL:(SYSTEM/DLL).read_bytes()}
    if config is not None:
        orig,new=config
        files[CFG]=new
    files[DLL]=(ROOT/(LIBS[profile]+'.dll')).read_bytes()
    demand(hashlib.sha256(files[REAL]).hexdigest()==(verified or (ROOT/'loader.sha256').read_text().strip()),'Vulkan loader changed.')
    if fg_guard:files.update(guard_files(game))
    plans={}
    for name,data in files.items():
        target=game/name
        before=digest(target)
        if name==fg4.ORIGINAL:demand(before is None,'Existing FSR backup. Disable the FSR guard.')
        if name==fg4.LOADER:demand(before==fg4.KNOWN_LOADER,'FidelityFX loader changed.')
        if name==CFG:
            demand(before==hashlib.sha256(orig).hexdigest(),'File changed during setup: '+name)
        if before:
            atomic(HOME/target.name,orig if name==CFG else target.read_bytes())
            demand(digest(HOME/target.name)==before,'Backup failed')
        plans[name]=[before,hashlib.sha256(data).hexdigest()]
    if CFG in plans and plans[CFG][0]!=plans[CFG][1]:
        # Keep session.json compatible with older builds. The extra snapshot
        # lets us identify even a custom driver cap after a same-key edit.
        atomic(HOME/'launcher.cfg.applied',files[CFG])
    atomic(STATE,json.dumps([str(game),plans]).encode())
    for name,data in files.items():
        before,after=plans[name]
        demand(digest(game/name)==before,'File changed during setup')
        if before!=after:
            atomic(game/name,data)
        demand(digest(game/name)==after,'Install failed')

def restore_config(target,before,after,now):
    if now==before:
        return
    backup=HOME/'launcher.cfg'
    demand(before and not backup.is_symlink() and backup.is_file(),'Backup mismatch: '+CFG)
    with backup.open('rb') as stream:
        original=stream.read(launcher_config.LIMIT+1)
    demand(len(original)<=launcher_config.LIMIT and hashlib.sha256(original).hexdigest()==before,
           'Backup mismatch: '+CFG)
    result=original
    if now!=after:
        if now is None:
            raise launcher_config.ConfigError('file missing during recovery', 'файл отсутствует при восстановлении')
        with target.open('rb') as stream:
            current=stream.read(launcher_config.LIMIT+1)
        if len(current)>launcher_config.LIMIT:
            raise launcher_config.ConfigError('file too large', 'слишком большой файл')
        demand(hashlib.sha256(current).hexdigest()==now,'File changed during recovery: '+target.name)
        snapshot=HOME/'launcher.cfg.applied'
        applied=None
        if not snapshot.is_symlink() and snapshot.is_file():
            with snapshot.open('rb') as stream:
                applied=stream.read(launcher_config.LIMIT+1)
        result=launcher_config.merge(original,after,current,applied=applied)
    expected=hashlib.sha256(result).hexdigest()
    if expected!=now:
        atomic(target,result,expected=now)
    demand(digest(target)==expected,'Restore failed: '+CFG)


def restore(game):
    if not STATE.exists():
        return
    saved,plans=json.loads(STATE.read_text())
    # Older sessions always tracked launcher.cfg, even when it was left unchanged.
    allowed=({DLL,REAL},{DLL,REAL,CFG})
    guarded={fg4.ORIGINAL,fg4.LOADER}
    demand(Path(saved)==game and isinstance(plans,dict) and set(plans) in (*allowed,*(s|guarded for s in allowed)),
           'Backup belongs to a different installation')
    demand(not busy(),'Close the game first and run DoomPascal.exe --restore.')
    if fg4.LOADER in plans:
        demand(plans[fg4.LOADER][0]==fg4.KNOWN_LOADER and plans[fg4.ORIGINAL]==[None,fg4.KNOWN_LOADER],
               'Invalid FSR recovery record.')
    # Finish restoring both DLLs even if the config requires manual attention.
    for name in [fg4.LOADER,fg4.ORIGINAL,DLL,REAL,CFG]:
        if name not in plans:
            continue
        before,after=plans[name]
        if name==CFG and before==after:
            continue
        target=game/name
        demand(not target.is_symlink() and target.resolve().is_relative_to(game.resolve()),'Unexpected link')
        now=digest(target)
        if name==CFG:
            restore_config(target,before,after,now)
            continue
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


# The only converter change between these exact versions hides tool windows.
V1='0be600860a9d19357fa95ee0c32cfa4705f822d6633ffc23447e2d82d6dff801'
V2='65545d78438c8dc2b010a967fb1323403794462f0dc2f839da8083c3fd660000'

def prepare(profile='pascal'):
    tr.select(profile)
    for d in [tr.queue,tr.cache,tr.target,Path('evidence')]:
        d.mkdir(parents=True,exist_ok=True)
    promote.tools=ROOT/'spvtools'
    for tool in ['as','dis','val']:
        demand((promote.tools/f'spirv-{tool}.exe').is_file(),'SPIR-V tools missing')
    tr.known.clear()
    log=tr.logfile
    if log.exists():
        with log.open() as entries:
            for line in entries:
                try:
                    row=json.loads(line)
                    if not isinstance(row,dict) or row.get('validation')!='PASS':
                        continue
                    if row.get('version')==V1 and tr.version==V2:
                        row['version']=V2
                    if row.get('version')==tr.version and 'converted_sha256' in row:
                        tr.known[row['sha256']]=row
                except (ValueError,KeyError,TypeError):
                    continue

def cleanup():
    # Only session traffic in the dedicated v3 queue. Never remove cache or backups.
    if not tr.queue.is_dir() or tr.queue.is_symlink() or tr.queue.is_junction():
        return
    if tr.queue.resolve() != HOME.resolve()/'build/channel-v3':
        return
    for f in tr.queue.iterdir():
        if re.fullmatch(r'\d+-\d+-\d+(?:-ray)?\.(request|output|failed|writing|part)',f.name):
            try:
                if f.is_file() and not f.is_symlink():
                    f.unlink()
            except OSError:
                continue

def serve(launch,notify=lambda *args:None,fast=True,prepared=False):
    if not prepared:
        prepare()
    cleanup()
    started=time.monotonic()
    with preload.session(tr,fast) as (loaded,hits):
        setup=time.monotonic()-started
        notify('preloaded',loaded,round(setup,2))
        try:
            with rtstats.session(tr.queue) as stats:
                return pump(launch,notify,hits,loaded,setup,stats)
        finally:
            if not busy():
                cleanup()

def game_running(child,elapsed):
    if busy():
        return True
    if child is None:
        return False
    if child.poll() is None:
        return True
    if elapsed<3:
        # Allow a client hand-off, but never restore files during this grace period.
        return None
    return False

def off_snapshot(stats,elapsed,loaded,warm,total,cached,errors,pending):
    # A black screen may never produce the regular end-of-session report.
    # Read the log while the driver is running. Never finish the session here.
    try:
        pid,tick=stats.graphics_log()
        if not pid or not tick:return False
        startup={}
        graphics=pipeline_trace.report(pid,tick,startup)
        if not startup or stats.presents():return False
        report=dict(version=gpucheck.VERSION,phase='startup',session_seconds=round(elapsed,3),
                    shader_pass='rt_off_native' if tr.keep_fp16 else 'rt_off',
                    preloaded=loaded,memory_hits=warm,requests=total,file_hits=cached,
                    errors=errors,processed=warm+total,pending_requests=pending,
                    graphics_pipelines=graphics,vulkan_startup=startup)
        atomic(HOME/'evidence/last-session-064-off.json',json.dumps(report,indent=2).encode())
        return True
    except (OSError,ValueError):
        return False

def pump(launch,notify,hits,loaded,setup,stats):
    seen=set(tr.queue.glob('*.request'))
    pending={}
    active=False
    warm=0
    last_change=0.0
    last=0
    start=time.monotonic()
    total=cached=errors=0
    log_sent=False
    next_snapshot=30
    announced=False
    notify('waiting')
    child=launch()
    with futures.ThreadPoolExecutor(5) as pool:
        while True:
            for path in tr.queue.glob('*.request'):
                if path in seen:
                    continue
                if tr.pattern.fullmatch(path.name):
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
                if not row.get('cached'):
                    with tr.logfile.open('a') as log:
                        log.write(json.dumps(row)+'\n')
                total+=1
                cached+=int(bool(row.get('cached')))
                errors+=int(row.get('validation')!='PASS')
                # The DLL now waits only for the response, never the request.
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                last_change=time.monotonic()-start
                notify('running',total+warm,cached+warm,errors)
            now=time.monotonic()
            current=hits()
            if current!=warm:
                warm=current
                last_change=now-start
                notify('running',total+warm,cached+warm,errors)
            if now-last>1:
                last=now
                stats.progress(tr.queue,now-start)
                if not log_sent:
                    pid,tick=stats.graphics_log()
                    if pid and tick:
                        notify('vk_log',pid,tick)
                        log_sent=True
                running=game_running(child,now-start)
                if running is None:
                    active=False
                elif running:
                    if tr.raster and now-start>=next_snapshot and not stats.presents():
                        next_snapshot=now-start+30
                        if off_snapshot(stats,now-start,loaded,warm,total,cached,errors,len(pending)) and not announced:
                            notify('snapshot',str(HOME/'evidence/last-session-064-off.json'))
                            announced=True
                    if not active:
                        notify('running',total+warm,cached+warm,errors)
                    active=True
                elif (active or (tr.raster and stats.graphics_log()[0])) and not pending:
                    report=dict(version=gpucheck.VERSION,preloaded=loaded,preload_seconds=round(setup,3),
                                memory_hits=warm,file_hits=cached,requests=total,errors=errors,
                                processed=warm+total,last_shader_seconds=round(last_change,3),
                                session_seconds=round(now-start,3))
                    report['shader_pass']=('rt_off_native' if tr.keep_fp16 else 'rt_off') if tr.raster else 'base'
                    report['profile']=stats.finish()
                    if child is not None and isinstance(child.poll(),int):
                        report['direct_exit']='0x%08X'%(child.returncode & 0xffffffff)
                    if tr.raster:
                        report['phase']='finished'
                        report['skipped']=stats.off_counts()
                        startup={}
                        graphics=pipeline_trace.report(*stats.graphics_log(),startup=startup)
                        report['graphics_pipelines']=graphics
                        report['vulkan_startup']=startup or {'status':graphics.get('status','unavailable')}
                    elif stats.graphics_log()[0]:
                        devices={}
                        pipeline_trace.report(*stats.graphics_log(),startup=devices)
                        report['device_commands']=devices.get('device_commands',{})
                    payload=json.dumps(report,indent=2).encode()
                    atomic(HOME/'evidence'/('last-session-064-off.json' if tr.raster else 'last-session-064.json'),payload)
                    if tr.raster and not report['profile']['present']:
                        notify('no_frame',str(HOME/'evidence'/'last-session-064-off.json'))
                    if not active and child is not None and isinstance(child.poll(),int) and now-start>3:
                        raise RuntimeError('Direct launch ended early. Check the game client and installation.')
                    notify('summary',warm,cached,total-cached-errors,errors)
                    demand(not errors,'Shader conversion failed. See '+str(tr.logfile))
                    return report['profile']['attached']
                elif not active and child is not None and isinstance(child.poll(),int) and now-start>3:
                    raise RuntimeError('Direct launch ended early. Check the game client and installation.')
                elif now-start>180 and not active:
                    raise RuntimeError('Game not detected within 3 minutes.')
            time.sleep(.008 if pending or now-start<90 else .04)

def launch_flags(no_intro=False,native=False):
    args=FLAGS[:2] if native else FLAGS + ['+r_skipImageDiscards','1']
    return args+(['+com_skipIntroVideo','1'] if no_intro else [])

def native_session(launch,notify,baseline):
    # No shader worker, cache, FIFO override or engine graphics flags.
    tr.queue.mkdir(parents=True,exist_ok=True)
    (HOME/'evidence').mkdir(exist_ok=True)
    name='rt-baseline' if baseline else 'rt-performance'
    with rtstats.session(tr.queue,native=True,baseline=baseline) as stats:
        notify('waiting')
        start=time.monotonic()
        child=launch()
        active=False
        samples=[]
        log_sent=False
        while True:
            if not log_sent:
                pid,tick=stats.graphics_log()
                if pid and tick:
                    notify('vk_log',pid,tick)
                    log_sent=True
            elapsed=time.monotonic()-start
            stats.progress(tr.queue,elapsed)
            samples.append([round(elapsed,3),stats.presents()])
            running=game_running(child,elapsed)
            if running is None:
                active=False
            elif running:
                if not active:notify('running',0,0,0)
                active=True
            elif active:
                summary=stats.finish()
                report=dict(version=gpucheck.VERSION,mode=name,profile=summary,
                            elapsed_seconds_and_present_count=samples)
                if child is not None and isinstance(child.poll(),int):
                    report['direct_exit']='0x%08X'%(child.returncode & 0xffffffff)
                data=json.dumps(report,indent=2).encode()
                atomic(HOME/'evidence'/('064-'+name+'.json'),data)
                atomic(HOME/'evidence/last-session-064.json',data)
                notify('rt_done',summary,baseline)
                return summary['attached']
            elif child is not None and isinstance(child.poll(),int) and elapsed>3:
                raise RuntimeError('Direct launch ended early. Check the game client and installation.')
            elif elapsed>180:
                raise RuntimeError('Game not detected within 3 minutes.')
            time.sleep(1)

def run(action,notify=lambda *args:None,no_intro=False,baseline=False,off=False,
        *,selection=None,mode='auto',confirm=None,fg_guard=False,
        diagnostics=False,cpu_auto=True,polaris=True):
    demand(not fg_guard or off,'FSR guard requires RT Off.')
    demand(not (baseline and off),'Choose one RT mode.')
    # Resolve relative paths before switching to the private shader cache.
    if selection is None and action in ('check','play'):
        selection=locate() if mode=='auto' else installations.find(mode)
    details={}
    def probe():
        return gpucheck.check(ROOT,HOME,off=off,details=details)
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.restype=ctypes.c_void_p
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    ctypes.set_last_error(0)
    lock=k.CreateMutexW(None,False,'Local\\DoomPascalAlpha1')
    duplicate=ctypes.get_last_error()==183
    try:
        demand(lock and not duplicate,'Another launcher is running.')
        HOME.mkdir(parents=True,exist_ok=True)
        os.chdir(HOME)
        if action=='diagnose':
            notify('probing')
            probe()
            return 'candidate'
        notify('checking')
        demand(not busy(),'Close DOOM and the game launcher first.')
        had_session=STATE.exists()
        if action=='check':
            demand(not had_session,'Restore the previous session first.')
        elif had_session:
            # Recover the recorded installation even if the selected folder has changed.
            previous=Path(json.loads(STATE.read_text())[0])
            demand(previous.is_absolute() and previous.is_dir(),'Previous game folder unavailable.')
            restore(previous)
        if action=='restore':
            cleanup()
            return 'restored' if had_session else 'clean'
        demand(action in ('play','check'),'Invalid action')
        client,game=selection
        demand(game is not None,'Game not found. Choose the game folder or use --game-dir.')
        package=client if isinstance(client,xbox.Package) else None
        direct=client is None
        if not direct and not package and action=='play':
            demand('steam.exe' in processes(),'Start Steam first.')
        print(('Xbox / Microsoft Store' if package else 'Direct' if direct else 'Steam')+' | '+str(game),flush=True)
        verified,profile,nvidia=probe()
        demand(not baseline or profile=='native_rt','RT baseline requires a native Ray Query GPU.')
        flags=launch_flags(no_intro,profile=='native_rt')
        extra={}
        if nvidia and not (direct or package) and profile in ('pascal','rt_off') and 'nvidia_version' in details:
            extra['nvidia_version']=details['nvidia_version']
        if direct or package:
            flags=flags[2:]  # remove Steam's -applaunch and AppID
        if package:
            extra['package']=package
            print('xbox_package='+package.full_name,flush=True)
            print('xbox_app='+package.app_id,flush=True)
        if direct:
            installations.validate_direct(game)
            fingerprint=digest(game/installations.EXE)
            demand(fingerprint is not None,'Game executable missing.')
            extra['direct_hash']=fingerprint
        try:
            inspect(game,verified,profile,nvidia,**extra)
            if fg_guard:guard_files(game)
        except PermissionError as exc:
            if package:raise RuntimeError(xbox.BLOCKED) from exc
            raise
        unknown=direct and fingerprint!=EXES[installations.EXE]
        if unknown:
            print('Unverified game build | SHA-256 '+fingerprint,flush=True)
            if action=='play':
                demand(confirm and confirm(game,fingerprint),'Direct launch cancelled.')
        if action=='check':
            if package:return 'xbox_checked'
            print('Command:',subprocess.list2cmdline([str(client or game/installations.EXE),*flags]),flush=True)
            return 'unverified' if unknown else 'compatible'
        if profile=='native_rt':notify('native',baseline)
        else:
            if profile in ('rt_off','rt_off_native'):notify('off')
            prepare(profile)
        demand(not busy(),'Close DOOM and the game launcher first.')
        try:
            try:
                install(game,verified,profile,nvidia,fg_guard=fg_guard,**extra)
            except PermissionError as exc:
                if package:raise RuntimeError(xbox.BLOCKED) from exc
                raise
            def launch():
                if package:
                    xbox.activate(package,flags)
                    return None
                if direct:
                    exe=game/installations.EXE
                    demand(not exe.is_symlink() and digest(exe)==fingerprint,'Game executable changed during setup.')
                    return subprocess.Popen([exe,*flags],cwd=game)
                subprocess.Popen([client,*flags],cwd=client.parent)
            requested='fsr_guard' if fg_guard else 'rt_off' if off else 'auto'
            with rtstats.options(profile,requested,diagnostics or fg_guard,cpu_auto,polaris), (xbox.session() if package else nullcontext()):
                if profile=='native_rt':attached=native_session(launch,notify,baseline)
                else:attached=serve(launch,notify,prepared=True)
                if package and not attached:notify('xbox_inactive')
        finally:
            if STATE.exists():
                notify('restoring')
                restore(game)
        return 'restored'
    finally:
        if lock:
            k.CloseHandle(lock)

if __name__=='__main__':
    print(run('check' if '--check' in sys.argv else 'restore' if '--restore' in sys.argv else 'play'))
