"""Generate additional device and RT Off startup wrappers from the pinned registry."""
import re, hashlib, xml.etree.ElementTree as ET
from pathlib import Path

def generate():
    registry=Path('build/Vulkan-Headers-1.4.312/registry/vk.xml')
    assert hashlib.sha256(registry.read_bytes()).hexdigest()=='e7679f67928ad0381e61476bdb5d96472fd750570552153597d34a7231ff5248'
    ex=dict(re.findall(r'^(vk\w+)=([^ ]+) @',Path('build/amd.def').read_text(),re.M))
    previous=set(re.findall(r'^DP_START_\w+\((vk\w+),',Path('build/startup.inc').read_text()+Path('src/startup_frame.inc').read_text(),re.M))
    stubs=set(re.findall(r'^\s*ROUTE\((vk\w+KHR)\);',Path('src/amd.hpp').read_text(),re.M))
    names,rows,exported=[],[],set()
    for c in ET.parse(registry).findall('./commands/command'):
        n=c.findtext('proto/name')
        if c.get('api','vulkan')!='vulkan' or not n or n in previous or n=='vkGetDeviceProcAddr':continue
        if n in stubs:target='lab::'+n
        elif n in ex and c.findtext('param/type') in ('VkDevice','VkQueue','VkCommandBuffer'):
            target=ex[n] if ex[n].startswith('trace_') else n
            exported.add(n)
        else:continue
        kind=c.findtext('proto/type')
        assert kind in ('void','VkResult','VkDeviceAddress','uint64_t','uint32_t','VkDeviceSize')
        params=[p for p in c.findall('param') if p.get('api','vulkan')=='vulkan']
        signature=', '.join(''.join(p.itertext()).strip() for p in params)
        args=', '.join(p.findtext('name') for p in params)
        macro='DP_START_'+kind+'(' if kind in ('void','VkResult') else 'DP_START_value('+kind+','
        rows.append(f'{macro}{n},{target},({signature}),({args}))')
        names.append(n)
    assert len(set(names))==len(names) and set(names)==exported|stubs and len(exported)==83
    assert len(names)+len(previous)<=256
    Path('src/startup_device.inc').write_bytes(('\n'.join(rows)+'\n').encode('ascii'))
    Path('tools/idle_apis.py').write_bytes(('EXTRA=(\n'+''.join(f"    '{n}',\n" for n in names)+')\n').encode('ascii'))
    return exported

if __name__=='__main__':print(len(generate()))
