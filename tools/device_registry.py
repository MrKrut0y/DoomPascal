"""Build VkDeviceCreateInfo chain metadata from matching Vulkan headers and vk.xml."""
import re
import subprocess
import xml.etree.ElementTree as ET


def generate(include, registry, output):
    # The unprocessed header also contains declarations behind beta/platform guards.
    header = subprocess.check_output([
        'g++', '-std=c++17', '-E', '-P', '-x', 'c++', '-DVK_NO_PROTOTYPES',
        '-I', include, include / 'vulkan/vulkan_core.h'
    ], text=True)
    tags = set(re.findall(r'\bVK_STRUCTURE_TYPE_\w+(?=\s*=)', header))
    structs = set(re.findall(r'\btypedef struct (Vk\w+)\s*\{', header))
    xml = ET.parse(registry)
    # Keep names even for extensions disabled in this build. Never infer sizes
    # for those structs or compile references to unavailable C++ declarations.
    numbers = {}
    for ext in xml.findall('./extensions/extension'):
        for enum in ext.findall('./require/enum[@extends="VkStructureType"]'):
            if 'offset' not in enum.attrib:
                continue
            number = int(enum.get('extnumber', ext.get('number')))
            numbers[enum.get('name')] = 1000000000 + 1000 * (number - 1) + int(enum.get('offset'))

    cases = {}
    unavailable = {}
    for elem in xml.findall('./types/type[@category="struct"]'):
        if 'VkDeviceCreateInfo' not in elem.get('structextends', '').split(','):
            continue
        member = elem.find('member')
        if member is None:
            continue
        tag, name = member.get('values', ''), elem.get('name')
        if tag in tags and name in structs:
            repeat = elem.get('allowduplicate', 'false')
            # Match the RT families filtered from the extension list by lab::drop.
            ray = any(part in tag for part in ('_RAY_TRACING_', '_RAY_QUERY_', '_RAY_POSITION_FETCH_',
                                              '_ACCELERATION_STRUCTURE_', '_MICROMAP_',
                                              '_PIPELINE_LIBRARY_GROUP_HANDLES_'))
            cases[tag] = f'DP_DEVICE({tag},{name},{repeat},{str(ray).lower()})\n'
        elif tag in numbers:
            unavailable[numbers[tag]] = name
    if 'VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES' not in cases:
        raise ValueError('Expected Vulkan 1.2 features in device registry')
    output.write_text(''.join(cases[t] for t in sorted(cases)) +
                      ''.join(f'DP_UNAVAILABLE({i},{n})\n' for i, n in sorted(unavailable.items())))
    print(f'Vulkan device registry: {len(cases)} structures, {len(unavailable)} diagnostic names')
