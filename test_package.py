from pathlib import Path
import json,hashlib,subprocess,sys,tempfile,os
from unittest.mock import patch
from PyInstaller.archive.readers import CArchiveReader
sys.path[:0]=['tools','tests']
exe=Path('dist/DoomPascal-Polaris.exe').resolve()
archive=CArchiveReader(str(exe))
for name in ['amd.dll','amd.sha256','vkcheck.exe','vk13.txt','tools/promote.py','tools/amd_batch.py','tools/loopcap.py','tools/slim.py','spvtools/spirv-opt.exe','spvtools/spirv-val.exe','spvtools/spirv-as.exe','spvtools/spirv-dis.exe']:
    src=Path(name) if name.startswith('tools/') else Path('build/payload')/name
    assert archive.extract(name.replace('/','\\'))==src.read_bytes(),name
assert not any(s.endswith(('vulkan-1_real.dll','test-only.dll','off-native.dll','proxy.dll')) for s in archive.toc)
assert {'lab6','lab6_apis','idle_apis'}<=set(archive.open_embedded_archive('PYZ.pyz').toc)
print('PASS reviewed release components only')
with tempfile.TemporaryDirectory(dir=Path('build').resolve()) as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp)
    import pascal as p,gpucheck,launcher
    p.ROOT=Path('build/payload').resolve()
    p.HOME.mkdir()
    for pci in ['731e','731f','7340','15e7','67df','6fdf','67ff']:
        def probe(root,lines):
            lines.extend(['GPU 0 | Other | PCI 10de:2484 | Vulkan 1.4.315 | driver 4','status=rt_performance',
                          'rt_off_available=1',f'GPU 1 | RX | PCI 1002:{pci} | Vulkan 1.4.315 | driver 8388961',
                          'status=rt_off','polaris_fp32=1'])
            return 0
        with patch.object(gpucheck,'run_probe',probe):
            if pci not in ('67df','6fdf'):
                try:gpucheck.check(p.ROOT,p.HOME,off=True,lab=True)
                except RuntimeError as e:assert 'RX 470/480/570/580' in str(e)
                else:raise AssertionError(pci)
            else:
                assert gpucheck.check(p.ROOT,p.HOME,off=True,lab=True)[1:] == ('rt_off',False)
    print('PASS RX 470/480/570/580 selection on multi-GPU and refusal for unrelated PCI IDs')
    game=Path(tmp)/'Steam Mock'
    game.mkdir()
    for exe_name in p.EXES:
        (game/exe_name).write_bytes(exe_name.encode())
        p.EXES[exe_name]=p.digest(game/exe_name)
    with patch.object(p,'busy',return_value=False):
        p.install(game,verified=p.digest(p.SYSTEM/p.DLL),profile='rt_off')
        assert p.digest(game/p.DLL)==p.digest(p.ROOT/'amd.dll')
        p.restore(game)
        assert not p.STATE.exists() and set(f.name for f in game.iterdir())==set(p.EXES)
    print('PASS reversible Steam fixture')
    for key in ('','1','2','3','4'):
        with patch.object(sys,'argv',['lab']),patch.object(p,'locate',return_value=(None,game)),patch('builtins.input',side_effect=['5',key]),patch.object(launcher,'choose_folder',return_value=(None,game)),patch.object(p,'run',return_value='restored') as run,patch.object(sys.stdout,'isatty',return_value=False):
            assert launcher.main()==0
            a=run.call_args.kwargs
            assert a['lab_mode']==int(key or 3) and a['off'] and a['no_intro'] and a['selection']==(None,game)
    print('PASS menu, folder choice and mode mapping')
    for args,code in [(['--console'],0),(['--restore'],0),(['--diagnose'],1),(['--mode','7'],2)]:
        ret=subprocess.run([exe,*args],cwd=tmp,capture_output=True,input=b'0\n',timeout=45)
        if args==['--diagnose']:
            # Both real Polaris machines and non-Polaris developer laptops run this check.
            if b'polaris_lab=eligible' in ret.stdout:
                code=0
                assert b'preflight=candidate' in ret.stdout and b'polaris_fp32=1' in ret.stdout
            else:
                assert b'polaris_lab=not_eligible' in ret.stdout and b'preflight=blocked' in ret.stdout
        assert ret.returncode==code,(ret.returncode,ret.stderr[:200],ret.stdout[-300:])
        assert not p.STATE.exists()
        print('PASS packaged EXE',args,ret.returncode)
