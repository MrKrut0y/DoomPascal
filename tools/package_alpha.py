"""Run from a separate Windows source checkout with the pinned Khronos builds."""
import hashlib, shutil, sys, subprocess
from pathlib import Path
def run(*args):
    subprocess.run(args,check=True)
def copy(src,dst):
    shutil.copyfile(src,dst)
def checksum(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

b=Path('build')
run(sys.executable,'tools/build.py','portable')
run(sys.executable,'-m','PyInstaller','--noconfirm','--noupx','--onedir','--name','Pascal',
    '--add-data','tools/promote.py;tools','--add-data','tools/batch.py;tools','tools/pascal.py')
dist=Path('dist/Pascal')
core=dist/'_internal'
copy(b/'portable/vulkan-1.dll',core/'proxy.dll')
(core/'loader.sha256').write_text(checksum(b/'portable/vulkan-1_real.dll'))
(core/'proxy.sha256').write_text(checksum(core/'proxy.dll'))
(core/'spvtools').mkdir(exist_ok=True)
for tool in ('as','val','dis'):
    f=core/f'spvtools/spirv-{tool}.exe'
    copy(b/'spvtools'/f.name,f)
    run('strip',f)
    run(f,'--version')
licenses=dist/'licenses'
licenses.mkdir(exist_ok=True)
for name,path in {
    'Python':Path(sys.base_prefix)/'LICENSE.txt',
    'PyInstaller':next(Path(sys.prefix).glob('Lib/site-packages/pyinstaller-*.dist-info/licenses/COPYING.txt')),
    'SPIRV-Tools':b/'SPIRV-Tools-2025.2/LICENSE',
    'SPIRV-Headers':next(b.glob('SPIRV-Headers-*/LICENSE')),
    'Vulkan-Headers':b/'Vulkan-Headers-1.4.312/LICENSE.md',
    'Apache-2.0':b/'Vulkan-Headers-1.4.312/LICENSES/Apache-2.0.txt',
    'MIT':b/'Vulkan-Headers-1.4.312/LICENSES/MIT.txt'
}.items():
    copy(path,licenses/(name+'.txt'))
for action,arg in [('Play',''),('Restore','--restore'),('Check','--check')]:
    (dist/(action+'.cmd')).write_text('@echo off\n"%~dp0Pascal.exe" '+arg+'\npause\n',encoding='ascii')
copy('ALPHA.md',dist/'README.txt')
for f in dist.rglob('*'):
    assert f.suffix.lower() not in {'.spv','.spvasm','.request','.output','.log','.dmp','.cfg'}
    assert f.name.lower() not in {'vulkan-1_real.dll','vulkan-1.dll','doomtheDarkAges.exe'.lower(),'idtechlauncher.exe'}
assert (core/'proxy.dll').stat().st_size<3000000
shutil.make_archive('DoomPascal-alpha1','zip','dist','Pascal')
print('ZIP SHA256',checksum(Path('DoomPascal-alpha1.zip')))
