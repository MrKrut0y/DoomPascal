"""Build the explicit layer with the system Vulkan headers and matching registry."""
from pathlib import Path
import os,sys,subprocess,re,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parent
prefix=Path(os.getenv('VULKAN_PREFIX','/usr')).resolve()
out=Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True,parents=True)
# Match the layer's actual declarations. Some sType values in the raw header
# are guarded by VK_ENABLE_BETA_EXTENSIONS even when their structs are visible.
known=subprocess.check_output(['g++','-std=c++17','-E','-P','-x','c++','-DVK_NO_PROTOTYPES',
    '-I',prefix/'include',prefix/'include/vulkan/vulkan_core.h'],text=True)
tags=set(re.findall(r'\bVK_STRUCTURE_TYPE_\w+(?=\s*=)',known))
cases={}
for elem in ET.parse(prefix/'share/vulkan/registry/vk.xml').findall('./types/type'):
    name=elem.get('name','')
    if elem.get('category')!='struct' or 'VkDeviceCreateInfo' not in elem.get('structextends',''):continue
    if 'typedef struct '+name+' {' not in known:continue
    member=elem.find('member')
    if member is None:continue
    tag=member.get('values','')
    if tag in tags:cases[tag]=name
assert 'VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES' in cases
(out/'features.inc').write_text(''.join(f'case {t}:return sizeof({n});\n' for t,n in sorted(cases.items())))
subprocess.run(['g++','-std=c++17','-O2','-fPIC','-Wl,-Bsymbolic','-Wl,-z,defs','-fvisibility=hidden',
                '-fvisibility-inlines-hidden','-shared','-s','-Wall','-Wextra','-Wno-missing-field-initializers',
                '-I',prefix/'include','-I',out,root/'layer.cpp','-o',out/'libDoomPascal.so',
                *(['-DDP_FIXTURE'] if '--fixture' in sys.argv else [])],check=True)
(out/'layer.json').write_bytes((root/'layer.json').read_bytes())
