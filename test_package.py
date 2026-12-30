import sys,os,subprocess,tempfile,hashlib
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader
sys.path[:0]=['tools','tests']
from launcher_config_test import fixture
exe=Path('dist/DoomPascal-Freeze.exe').resolve()
r=CArchiveReader(str(exe))
for file in ['proxy.dll','proxy.sha256','native.dll','native.sha256','off-native.dll','off-native.sha256','amd.dll','amd.sha256','vkcheck.exe','vk13.txt','loader.sha256','loader-exports.txt','spvtools/spirv-as.exe','spvtools/spirv-dis.exe','spvtools/spirv-val.exe']:
    assert r.extract(file.replace('/','\\'))==Path('build/payload',file).read_bytes()
assert not any(k.endswith('vulkan-1_real.dll') or 'cpu-test' in k for k in r.toc)
assert 'freeze_system' in r.open_embedded_archive('PYZ.pyz').toc
assert 'freeze_activity' in r.open_embedded_archive('PYZ.pyz').toc
assert 'freeze_apis' in r.open_embedded_archive('PYZ.pyz').toc
print('PASS packaged components')
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LOCALAPPDATA']=tmp
    import pascal as p
    p.ROOT=Path('build/payload').resolve()
    p.HOME.mkdir()
    p.busy=lambda:False
    game=Path(tmp)/'fixture'
    (game/p.CFG).parent.mkdir(parents=True)
    (game/p.CFG).write_bytes(fixture())
    for name in p.EXES:
        (game/name).write_bytes(('stub '+name).encode())
        p.EXES[name]=p.digest(game/name)
    original={n:p.digest(game/n) for n in (p.CFG,p.DLL,p.REAL,*p.EXES)}
    p.install(game,verified=p.digest(p.SYSTEM/p.DLL),profile='rt_off',nvidia=True)
    assert p.digest(game/p.DLL)==p.digest(p.ROOT/'amd.dll') and p.digest(game/p.CFG)!=original[p.CFG]
    assert p.digest(game/p.REAL)==p.digest(p.SYSTEM/p.DLL)
    p.restore(game)
    assert original=={n:p.digest(game/n) for n in original} and not p.STATE.exists()
    print('PASS reversible fixture install, no game launched')
    for args in (['--restore'],['--help'],[]):
        res=subprocess.run([exe,*args],input=b'0\n',capture_output=True,timeout=30)
        assert res.returncode==0,(res.stdout,res.stderr)
    print('PASS packaged restore (empty temporary profile), help, cancel')
