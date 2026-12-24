"""Extract local build evidence and assess the specific launcher predicate. Run from project root."""
import hashlib, json, mmap, re, struct, zipfile
from pathlib import Path
import pefile

root = Path("originals")
game = Path(r"C:\Program Files (x86)\Steam\steamapps\common\DOOMTheDarkAges")
report = json.loads(next(Path(".").glob("NVIDIA*.json")).read_text(encoding="utf-8-sig"))
ext = {x['extensionName']:x['specVersion'] for x in report['extensions']}
features = {x['name']:x['supported'] for x in report['extended']['devicefeatures2']}
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
manifest = (game.parents[1]/'appmanifest_3017860.acf').read_text()
for k in ['appid','buildid','TargetBuildID','StateFlags']:
    print(k,re.search(f'"{k}"\\s+"(\\d+)"',manifest)[1])
print((root/'candidate.cfg').read_text().strip())
for f in root.glob("*.exe"):
    print(f,digest(f), "matches installed", digest(f)==digest(game/f.name))
    with f.open('rb') as h, mmap.mmap(h.fileno(),0,access=mmap.ACCESS_READ) as data:
        print(re.search(rb'\d{8}-\d{6}-[\w-]+\0+forged\0+\d+\0+release-horde',data)[0].replace(b'\0',b' '))
p=root/'idTechLauncher.exe'
assert digest(p)=='6c71b3d6d010d5a8035bda88e002105ab8c00eea20589f338b12511fccaf71cc'
pe=pefile.PE(str(p),fast_load=True)
required = [pe.get_string_at_rva(q-pe.OPTIONAL_HEADER.ImageBase).decode() for q in struct.unpack('<5Q',pe.get_data(0x1ca69d8,40))]
mesh=pe.get_string_at_rva(0x1ca6f70).decode()
buf=int(dict(report['formats'])[91]['bufferFeatures'])
print(report['properties']['deviceName'],report['properties']['apiVersionText'],len(ext),'extensions')
for k in required+[mesh,'VK_EXT_mesh_shader','VK_NV_ray_tracing','VK_KHR_ray_tracing_maintenance1','VK_KHR_shader_float16_int8']:
    print(k,ext.get(k,'missing'))
for k in ['accelerationStructure','rayTracingPipeline','rayQuery','shaderFloat16','shaderInt8','runtimeDescriptorArray','bufferDeviceAddress','descriptorBindingUniformBufferUpdateAfterBind']:
    print(k,features.get(k,report['core12']['features'].get(k,'not reported')))
print('format 91',hex(buf),'AS vertex',bool(buf & 0x20000000))
th=Path("Thanos_wrapper-main/Thanos_wrapper-main")
source=th/'Thanos-Wrapper source'
for z in th.glob('*.zip'):
    with zipfile.ZipFile(z) as archive:
        mismatches=[]
        for member in archive.infolist():
            if member.is_dir(): continue
            f=z.with_suffix('')/member.filename
            if not f.is_file() or digest(f)!=hashlib.sha256(archive.read(member)).hexdigest():
                mismatches.append(member.filename)
        print(z.name,'entries',len(archive.infolist()),'mismatches',len(mismatches),mismatches[:2])
hooks=(source/'src/vk/VkHooks.cpp').read_text(errors='replace')
added=set(re.findall(r'"(VK_\w+)"',hooks.split('kSpoofExts[] = {',1)[1].split('};',1)[0]))-ext.keys()
for name,delta in [('native',set()),('Thanos direct',added),('launcher experiment',set(required+[mesh])-ext.keys())]:
    available=ext.keys()|delta
    print(name,sorted(delta),'missing',sorted(set(required+[mesh])-available),'predicted result',0 if set(required+[mesh])<=available and buf & 0x20000000 else 8)
