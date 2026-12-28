"""Build the explicit layer with the system Vulkan headers and matching registry."""
from pathlib import Path
import os,sys,subprocess
root=Path(__file__).resolve().parent
prefix=Path(os.getenv('VULKAN_PREFIX','/usr')).resolve()
out=Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(root.parent/'tools'))
from device_registry import generate
generate(prefix/'include',prefix/'share/vulkan/registry/vk.xml',out/'features.inc')
subprocess.run(['g++','-std=c++17','-O2','-fPIC','-Wl,-Bsymbolic','-Wl,-z,defs','-fvisibility=hidden',
                '-fvisibility-inlines-hidden','-shared','-s','-Wall','-Wextra','-Wno-missing-field-initializers',
                '-I',prefix/'include','-I',out,root/'layer.cpp','-o',out/'libDoomPascal.so',
                *(['-DDP_FIXTURE'] if '--fixture' in sys.argv else [])],check=True)
(out/'layer.json').write_bytes((root/'layer.json').read_bytes())
