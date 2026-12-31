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
defs=['-D'+d+'=1' for d in ['AMD_RASTER','LAUNCHER_TEST','CAPTURE','PIPELINE_TEST','MESH_CHECK','COLLECT','LIVE','PORTABLE']]
lib=core/'amd.dll'
if '--build' in sys.argv or '--probe' in sys.argv:
    probe='--probe' in sys.argv
    if not probe:run(*flags,'tools/vkcheck.cpp','-o',core/'vkcheck.exe')
    import build_fragment
    build_fragment.generate(b,core/'spvtools')
    dst=b/'test-only.dll' if probe else lib
    run(*flags,*defs,*(['-DRX_LAB_LOCAL_PROBE=1'] if probe else []),'-shared','src/proxy.cpp',b/'amd.def',b/'libreal.a','-o',dst)
    pe=pefile.PE(str(dst))
    ex={s.name.decode():s for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert set(ex)==set((core/'vk13.txt').read_text().splitlines())
    assert all(not ex[n].forwarder for n in startup_registry.COMMANDS)
    for imp in pe.DIRECTORY_ENTRY_IMPORT:
        if imp.dll.lower()==b'vulkan-1_real.dll':assert all(i.name.decode() in ex for i in imp.imports)
    print('Verified',dst,len(ex),'exports',flush=True)
    if not probe:(core/'amd.sha256').write_text(digest(dst))
if '--package' in sys.argv:
    assert (core/'amd.sha256').read_text()==digest(lib)
    if (b/'test-only.dll').exists():assert digest(lib)!=digest(b/'test-only.dll')
    assets=['amd.dll','amd.sha256','vk13.txt','vkcheck.exe','loader-exports.txt','loader.sha256']+['spvtools/spirv-'+k+'.exe' for k in ('as','val','dis')]
    args=[]
    for f in assets:args+=['--add-data',str(core/f)+';'+str(Path(f).parent)]
    run(sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--noupx','--console',
        '--hide-console','hide-early','--icon','tools/doompascal.ico','--add-data','tools/doompascal.ico;.','--name','DoomPascal-Polaris',*args,
        '--add-data','tools/amd_batch.py;tools','--add-data','tools/promote.py;tools','--add-data','tools/batch.py;tools','tools/launcher.py')
if '--zip' in sys.argv:
    zipname='DoomPascal-Polaris-Lab-1.zip'
    with zipfile.ZipFile(zipname,'w',zipfile.ZIP_DEFLATED) as z:
        z.write('dist/DoomPascal-Polaris.exe','DoomPascal-Polaris.exe')
        for n in [Path('README.md'),Path('README.ru.md'),*sorted(Path('licenses').glob('*.txt'))]:z.write(n,n.as_posix())
    with zipfile.ZipFile(zipname) as z:assert not z.testzip() and len(z.namelist())==10
    print(digest(Path(zipname)))
