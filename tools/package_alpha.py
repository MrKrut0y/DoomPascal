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
if '--reuse-build' not in sys.argv:run(sys.executable,'tools/build.py','portable')
dist=Path('dist/DoomPascal')
dist.mkdir(parents=True,exist_ok=True)
core=b/'payload'
core.mkdir(exist_ok=True)
copy(b/'portable/vulkan-1.dll',core/'proxy.dll')
copy(b/'amd.dll',core/'amd.dll')
copy(b/'off-native.dll',core/'off-native.dll')
(core/'off-native.sha256').write_text(checksum(core/'off-native.dll'))
copy('tools/vk13.txt',core/'vk13.txt')
(core/'amd.sha256').write_text(checksum(core/'amd.dll'))
copy(b/'native.dll',core/'native.dll')
(core/'native.sha256').write_text(checksum(core/'native.dll'))
copy(b/'vkcheck.exe',core/'vkcheck.exe')
copy(b/'real.def',core/'loader-exports.txt')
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
run('g++','-std=c++17','-march=x86-64','-mno-avx','-O2','-static','-Wall','-Wextra',
    'tests/cpu_test.cpp','-o',core/'cpu-test.exe')
import build_fg4
build_fg4.build(b,core)
(core/'fg4.sha256').write_text(checksum(core/'fg4.dll'))
assets=['fg4.dll','fg4.sha256','cpu-test.exe','off-native.dll','off-native.sha256','amd.dll','amd.sha256','vk13.txt','native.dll','native.sha256','vkcheck.exe','loader-exports.txt','proxy.dll','proxy.sha256','loader.sha256']+['spvtools/spirv-'+n+'.exe' for n in ('dis','as','val')]
bundle=[]
for rel in assets:
    bundle+=['--add-data',str(core/rel)+';'+str(Path(rel).parent)]
assert (core/'proxy.dll').stat().st_size<3000000
run(sys.executable,'-m','PyInstaller','--noconfirm','--noupx','--onefile','--console',
        '--hide-console','hide-early','--icon','tools/doompascal.ico','--add-data','tools/doompascal.ico;.',
    '--name','DoomPascal','--distpath',dist,'--specpath','.',
    '--add-data','tools/amd_batch.py;tools','--add-data','tools/promote.py;tools','--add-data','tools/batch.py;tools',*bundle,'tools/launcher.py')
from zipfile import ZipFile, ZIP_DEFLATED
archive=Path('DoomPascal-0.6.3-beta-cpu-preview-3.zip')
images=['evidence/gameplay.png','evidence/launcher-en.png','evidence/launcher-ru.png']
for name in ['README.md','README.ru.md','ALPHA.md','CPU-PREVIEW.md',*images]:
    (dist/name).parent.mkdir(parents=True,exist_ok=True)
    copy(Path(name),dist/name)
with ZipFile(archive,'w',ZIP_DEFLATED) as z:
    z.write('tools/updates.py','DoomPascal/linux/updates.py')
    for name in ('doompascal.py','worker.py','notice.py','game_folder.py'):
        z.write('linux/'+name,'DoomPascal/linux/'+name)
    for name in ('promote.py','batch.py','amd_batch.py'):
        z.write('tools/'+name,'DoomPascal/linux/translator/'+name)
    z.write('linux/layer.json','DoomPascal/linux/layer/layer.json')
    linux=b/'linux/libDoomPascal.so'
    assert linux.read_bytes()[:6]==b'\x7fELF\x02\x01'
    z.write(linux,'DoomPascal/linux/layer/libDoomPascal.so')
    for name in ['DoomPascal.exe','README.md','README.ru.md','ALPHA.md','CPU-PREVIEW.md',*images]:
        z.write(dist/name,'DoomPascal/'+name)
    for name in ('Python','PyInstaller','SPIRV-Tools','SPIRV-Headers','Vulkan-Headers','Apache-2.0','MIT'):
        z.write(licenses/(name+'.txt'),'DoomPascal/licenses/'+name+'.txt')
print('ZIP SHA256',checksum(archive))
