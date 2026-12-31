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
dist=Path('dist')
dist.mkdir(parents=True,exist_ok=True)
core=b/'payload'
core.mkdir(exist_ok=True)
for name,src in [('proxy',b/'portable/vulkan-1.dll'),('native',b/'native.dll')]:
    copy(src,core/(name+'.dll'))
    (core/(name+'.sha256')).write_text(checksum(src))
copy(b/'amd.dll',core/'amd.dll')
copy(b/'off-native.dll',core/'off-native.dll')
(core/'off-native.sha256').write_text(checksum(core/'off-native.dll'))
copy('tools/vk13.txt',core/'vk13.txt')
(core/'amd.sha256').write_text(checksum(core/'amd.dll'))
copy(b/'vkcheck.exe',core/'vkcheck.exe')
copy(b/'real.def',core/'loader-exports.txt')
(core/'loader.sha256').write_text(checksum(b/'portable/vulkan-1_real.dll'))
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
assets=['proxy.dll','proxy.sha256','native.dll','native.sha256','off-native.dll','off-native.sha256','amd.dll','amd.sha256','vk13.txt','vkcheck.exe','loader-exports.txt','loader.sha256']+['spvtools/spirv-'+n+'.exe' for n in ('dis','as','val')]
bundle=[]
for rel in assets:
    bundle+=['--add-data',str(core/rel)+';'+str(Path(rel).parent)]
run(sys.executable,'-m','PyInstaller','--noconfirm','--noupx','--onefile','--console',
        '--hide-console','hide-early','--icon','tools/doompascal.ico','--add-data','tools/doompascal.ico;.',
    '--name','DoomPascal-Freeze','--distpath',dist,'--specpath',str(Path.cwd()),
    '--add-data','tools/amd_batch.py;tools','--add-data','tools/promote.py;tools','--add-data','tools/batch.py;tools',*bundle,'tools/launcher.py')
# Package only the reviewed files, even on a rebuild in a used directory.
from zipfile import ZipFile,ZIP_DEFLATED
archive=Path('DoomPascal-Freeze-Lab-3.zip')
with ZipFile(archive,'w',ZIP_DEFLATED) as z:
    z.write(dist/'DoomPascal-Freeze.exe','DoomPascal-Freeze.exe')
    z.write('README.md')
    z.write('README.ru.md')
    for name in ('Python','PyInstaller','SPIRV-Tools','SPIRV-Headers','Vulkan-Headers','Apache-2.0','MIT'):
        z.write(licenses/(name+'.txt'),'licenses/'+name+'.txt')
print('ZIP SHA256',checksum(archive))
