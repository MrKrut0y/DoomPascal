from pathlib import Path
import sys,shutil,subprocess,hashlib,pefile,zipfile
sys.path.insert(0,'tools')
import startup_registry
def run(*args):subprocess.run(args,check=True)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
b=Path('build')
core=b/'payload'
hdr=b/'Vulkan-Headers-1.4.312/include'
assert digest(hdr/'vulkan/vulkan_core.h')=='9b03dbd8accfebb05947fa7d80dc186add1987d25b083c68e056b6a937724522'
flags=['g++','-std=c++17','-static','-O2','-s','-I',hdr,'-Wl,--no-insert-timestamp']
defs=['-D'+d+'=1' for d in ['AMD_RASTER','NATIVE_OFF','LAUNCHER_TEST','CAPTURE','PIPELINE_TEST','MESH_CHECK','COLLECT','LIVE','PORTABLE']]
control='--control' in sys.argv
if control:
    defs.remove('-DNATIVE_OFF=1')
    defs.append('-DLAB8_CONTROL=1')
    assert '--probe' not in sys.argv and '--zip' not in sys.argv
lib=core/('amd.dll' if control else 'off-native.dll')
if '--build' in sys.argv or '--probe' in sys.argv:
    probe='--probe' in sys.argv
    import build_fragment
    build_fragment.generate(b,core/'spvtools')
    dst=b/'test-only.dll' if probe else lib
    import re
    frame=set(re.findall(r'^DP_START_\w+\((vk\w+),',Path('src/startup_frame.inc').read_text(),re.M))
    from lab6_apis import APIS
    assert len(frame)==62 and not frame.intersection(startup_registry.COMMANDS)
    assert tuple(re.findall(r'^DP_START_\w+\((vk\w+),',(b/'startup.inc').read_text()+Path('src/startup_frame.inc').read_text(),re.M))==APIS
    import idle_registry
    frame.update(idle_registry.generate())
    exports=(b/'amd.def').read_text()
    for name in frame:
        old=(f'{name}=trace_{name} @' if f'{name}=trace_{name} @' in exports else f'{name}="vulkan-1_real".{name} @')
        assert exports.count(old)==1,name
        exports=exports.replace(old,f'{name}=startup_{name} @')
    frame_def=b/('probe-frame.def' if probe else 'frame.def')
    frame_def.write_text(exports,encoding='ascii')
    run(*flags,*defs,*(['-DRX_LAB_LOCAL_PROBE=1'] if probe else []),'-shared','src/proxy.cpp',frame_def,b/'libreal.a','-o',dst)
    pe=pefile.PE(str(dst))
    ex={s.name.decode():s for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert set(ex)==set((core/'vk13.txt').read_text().splitlines())
    assert all(not ex[n].forwarder for n in startup_registry.COMMANDS|frame)
    for imp in pe.DIRECTORY_ENTRY_IMPORT:
        if imp.dll.lower()==b'vulkan-1_real.dll':assert all(i.name.decode() in ex for i in imp.imports)
    print('Verified',dst,len(ex),'exports',flush=True)
    if not probe:(lib.with_suffix('.sha256')).write_text(digest(dst))
if '--package' in sys.argv:
    assert (lib.with_suffix('.sha256')).read_text()==digest(lib)
    if (b/'test-only.dll').exists():assert digest(lib)!=digest(b/'test-only.dll')
    assets=[lib.name,lib.with_suffix('.sha256').name,'vk13.txt','vkcheck.exe','loader-exports.txt','loader.sha256']+['spvtools/spirv-'+k+'.exe' for k in ('as','val','dis')]
    args=[]
    for f in assets:args+=['--add-data',str(core/f)+';'+str(Path(f).parent)]
    run(sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--noupx','--console',
        '--hide-console','hide-early','--icon','tools/doompascal.ico','--add-data','tools/doompascal.ico;.','--name','GTX-Control' if control else 'DoomPascal-RX5000',*args,
        '--add-data','tools/amd_batch.py;tools','--add-data','tools/promote.py;tools','--add-data','tools/batch.py;tools','tools/gtx_control.py' if control else 'tools/launcher.py')
if '--zip' in sys.argv:
    zipname='DoomPascal-RX5000-AMD-Lab-8.zip'
    with zipfile.ZipFile(zipname,'w',zipfile.ZIP_DEFLATED) as z:
        z.write('dist/DoomPascal-RX5000.exe','DoomPascal-RX5000.exe')
        for n in [Path('README.md'),Path('README.ru.md'),*sorted(Path('licenses').glob('*.txt'))]:z.write(n,n.as_posix())
    with zipfile.ZipFile(zipname) as z:assert not z.testzip() and len(z.namelist())==10
    print(digest(Path(zipname)))
