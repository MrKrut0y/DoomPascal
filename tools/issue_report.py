"""Local diagnostics. No network client, no free-form log lines or paths in the export."""
import ctypes
import json
from datetime import datetime
import re
import sys
import winreg
import report_files as files

NEW='https://github.com/MrKrut0y/DoomPascal/issues/new'
CARD=re.compile(r'(GPU \d{1,2}) \| ([\w ()+.,®™-]{1,110}) \| PCI ([\da-f]{4}:[\da-f]{4}) \| Vulkan ([\d.]{3,16}) \| driver (\d{1,12})(?: \(([\d.]+)\))?(?: \| integrated)?')
FEATURES=('RT_pipeline','AS','deferred','address','swapchain','ray_query','FP16','mesh_NV','fragment_shading_rate_ext')
SAFE_KEYS=('loader_sha256','probe_exit','probe_gpu','probe_timeout_seconds','loader_signature','loader_signature_type','loader_exports','probe_exit_hex','gpu_count','loader_api','check_error','loader_trust','preflight','status','profile','avx2','probe_stage',
           'probe_reason','vk_result_name','vk_result','instance_error','win32_error','loader_reason',
           'rx5000_fp16','polaris_off','cpu_support','rt_off_available','vram_mib')
SESSION_KEYS=('processed','errors','preloaded','pending_requests','session_seconds','requests','memory_hits',
              'file_hits','present','present_errors','modified','modules','query_sites','attached','failed',
              'successful','started','incomplete_count','rejected','out_of_date','recreated','rx5000_format91',
              'trace_dispatches','rt_stages','tlas','blas','first_present','malformed_lines')
def parse_gpu(text):
    cards={}
    selected=None
    common={}
    current={}
    for line in text.splitlines():
        if line.startswith('GPU '):
            current={}
            m=CARD.fullmatch(line)
            if m:
                cards[m[1]]=current
                current.update(gpu=m[2],pci=m[3],vulkan=m[4],driver=m[6] or m[5])
            continue
        if line.startswith('RT_pipeline='):
            for pair in line.split():
                name,_,flag=pair.partition('=')
                if name in FEATURES and flag in ('0','1'):current[name]=flag
        if line.startswith('fragment_shading_rate_ext=') and line[-2:] in ('=0','=1'):
            current['fragment_shading_rate_ext']=line[-1]
        if line.startswith('selected='):
            selected=line[9:]
        key,_,value=line.partition('=')
        if key=='loader_sha256' and not re.fullmatch('[a-fA-F0-9]{64}',value):continue
        if key in SAFE_KEYS and re.fullmatch(r'[A-Za-z0-9._-]{1,70}',value):
            dest=current if key in ('status','rx5000_fp16','polaris_off','rt_off_available','vram_mib') else common
            dest[key]=value
    gpu=cards.get(selected,{}) if selected else next(iter(cards.values()),{})
    result=dict(common,**gpu)
    if 'pci' in gpu and not gpu['pci'].startswith('10de:'):
        version=display_driver(gpu['pci'])
        if version:
            result['driver_raw']=result['driver']
            result['driver']=version
    return result

def display_driver(pci):
    """Match only the display adapter. Vulkan's raw driver number is vendor-specific."""
    ids=r'PCI\VEN_'+pci.upper().replace(':','&DEV_')
    path=r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
    versions=set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,path) as adapters:
            for i in range(winreg.QueryInfoKey(adapters)[0]):
                try:
                    with winreg.OpenKey(adapters,winreg.EnumKey(adapters,i)) as key:
                        device=winreg.QueryValueEx(key,'MatchingDeviceId')[0]
                        v=winreg.QueryValueEx(key,'DriverVersion')[0]
                        if (str(device).upper()+'&').startswith(ids+'&') and re.fullmatch(r'\d{1,6}(?:\.\d{1,6}){3}',str(v)):
                            versions.add(str(v))
                except OSError:pass
    except OSError:pass
    if len(versions)==1:return versions.pop()

def hardware():
    info={}
    v=sys.getwindowsversion()
    info['windows']=str(11 if v.build>=22000 else v.major)+' build '+str(v.build)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            name=' '.join(winreg.QueryValueEx(k,'ProcessorNameString')[0].split())
            if re.fullmatch(r'[\w ()+.,@®™-]{1,110}',name):info['cpu']=name
    except OSError:pass
    kb=ctypes.c_ulonglong()
    if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)):
        info['ram_gib']=round(kb.value/1048576,1)
    return info

def read_gpu(path):
    try:
        with path.open(encoding='utf8',errors='replace') as f:return parse_gpu(f.read(65536))
    except OSError:return {}

def stamp(path):
    try:
        st=path.stat()
        return (st.st_mtime_ns,st.st_size,st.st_ino)
    except OSError:return None

def numeric(d):
    if not isinstance(d,dict):return {}
    return {k:v for k,v in d.items() if k in SESSION_KEYS and type(v) in (bool,int,float) and 0<=v<10**16}

def session(data):
    out=numeric(data)
    for k in ('profile','skipped','vulkan_startup','device_commands','graphics_pipelines'):
        out.update(numeric(data.get(k)))
    startup=data.get('vulkan_startup') or {}
    out.update(numeric(startup.get('device_commands')))
    for row in startup.get('last_errors',[])[-5:]:
        if (re.fullmatch(r'vk[A-Za-z0-9_]{2,64}',str(row.get('api'))) and
            type(row.get('result')) is int and -2**31<=row['result']<0):
            out.setdefault('vk_errors',[]).append([row['api'],row['result']])
    if re.fullmatch(r'0x[0-9A-Fa-f]{8}',str(data.get('direct_exit'))):
        out['game_exit']=data['direct_exit']
    return out

def clean(value,depth=0):
    # Lab-specific counters and compact traces. No file names or arbitrary paths.
    if depth>20:return None
    if isinstance(value,dict):
        return {k:clean(v,depth+1) for k,v in value.items()
                if re.fullmatch(r'[A-Za-z0-9_ .()+:-]{1,112}',k)
                and k.lower() not in ('path','user','username','account','email','command','cmdline','token','environment','folder')}
    if isinstance(value,list):return [clean(v,depth+1) for v in value]
    if isinstance(value,str):
        return value if re.fullmatch(r'[A-Za-z0-9_ +.,()\[\];:=><#%-]{0,512}',value) else None
    if type(value) in (int,float,bool) and -1e25<value<1e25:return value
    return None

class Run:
    def __init__(self,home,version,probe,method,intros,off):
        self.base=home/'evidence'
        self.paths=[self.base/p for p in (probe,'last-session-064-off.json','last-session-064.json','cpu-064.json','freeze-064.json')]
        self.before=list(map(stamp,self.paths))
        self.events=['preparing']
        self.log=None
        self.info=dict(version=version,method=method,skip_intros=not intros,requested_rt_off=off,
                       launched=datetime.now().strftime('%Y-%m-%d %H:%M'))
    def record(self,event,args):
        if event=='vk_log':
            self.log=files.log_id(args)
        elif event in files.EVENTS and self.events[-1]!=event:
            self.events.append(event)
            self.events=self.events[-64:]
    def collect(self,status,fallback=None):
        result=dict(self.info,**hardware(),result=status)
        result['_events']=self.events[:]
        if self.log:result['_log']=self.log
        files_changed=[p if stamp(p)!=old else None for p,old in zip(self.paths,self.before)]
        for key,path in zip(('_cpu','_freeze'),files_changed[3:]):
            if not path or path.is_symlink():continue
            try:
                with path.open('rb') as f:sample=clean(json.loads(f.read(4_000_000)))
                if isinstance(sample,dict):result[key]=sample
            except (OSError,ValueError,TypeError,RecursionError):pass
        if files_changed[0]:
            result.update(read_gpu(files_changed[0]))
            path=files_changed[1] if result.get('profile') in ('rt_off','rt_off_native') else files_changed[2]
            if path:
                try:
                    if path.is_symlink() or path.stat().st_size>4_000_000:return result
                    with path.open('rb') as f:data=files.clean_session(json.loads(f.read(4_000_000)))
                    if data.get('version')==result['version']:
                        result['_session']=data
                        result.update(session(data))
                except (ValueError,TypeError,AttributeError,OSError,RecursionError):pass
        elif fallback:
            result.update(fallback)
        code=result.get('_freeze',{}).get('game_exit')
        if re.fullmatch(r'0x[0-9A-F]{8}',str(code)):
            result.setdefault('game_exit',code)
        return result

def remember(home,data):
    # Store only the filtered snapshot. Never recover an arbitrary previous session log.
    dest=home/'evidence/last-report-064.json'
    try:
        temp=dest.with_suffix('.tmp')
        temp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        temp.replace(dest)
    except OSError:pass

def interrupted(home,version):
    # A reset can end both game and launcher before the final report is saved.
    # Keep only matching samples, never mix the previous game's Vulkan log into them.
    folder=home/'evidence'
    path=folder/'freeze-064.json'
    try:
        old=stamp(folder/'last-report-064.json')
        if path.is_symlink() or (old and path.stat().st_mtime_ns<=old[0]):return None
        with path.open('rb') as f:sample=clean(json.loads(f.read(4_000_000)))
        if sample.get('version')!=version or sample.get('finished') is not False:return None
        start=sample.get('session_start_ns')
        if type(start)!=int or not 0<start<=path.stat().st_mtime_ns:return None
        out=dict(version=version,launched=datetime.fromtimestamp(start/1e9).strftime('%Y-%m-%d %H:%M'),
                 diagnostics=True,result='interrupted',_freeze=sample)
    except (OSError,ValueError,TypeError,AttributeError,RecursionError,OverflowError):return None
    try:
        cpu=folder/'cpu-064.json'
        if not cpu.is_symlink():
            with cpu.open('rb') as f:row=clean(json.loads(f.read(4_000_000)))
            if row.get('session_start_ns')==start:out['_cpu']=row
    except (OSError,ValueError,TypeError,AttributeError,RecursionError):pass
    return out

def previous(home,version):
    recovered=interrupted(home,version)
    if recovered:return recovered
    try:
        with (home/'evidence/last-report-064.json').open('rb') as f:
            data=json.loads(f.read(4_000_000))
        if not isinstance(data,dict) or data.get('version')!=version:return None
        if data.get('method') not in ('Steam','Direct','Xbox'):return None
        if not re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d',str(data.get('launched'))):return None
        out=numeric(data)
        for key in ('_cpu','_freeze'):
            if isinstance(data.get(key),dict):out[key]=clean(data[key])
        for k in ('skip_intros','requested_rt_off','diagnostics','cpu_auto','polaris','fg_guard'):
            if type(data.get(k)) is bool:out[k]=data[k]
        ram=data.get('ram_gib')
        if type(ram) in (int,float) and 0<ram<10**6:out['ram_gib']=ram
        for k in (*SAFE_KEYS,*FEATURES,'error_code','cpu','windows','gpu','driver','driver_raw','version','method','vulkan',
                  'pci','result','game_exit','launched','stage'):
            v=data.get(k)
            if not isinstance(v,str) or not re.fullmatch(r'[\w ()+.,@:®™-]{1,110}',v):continue
            if '@' in v and (k!='cpu' or ' @ ' not in v):continue
            if k=='loader_sha256' and not re.fullmatch('[a-fA-F0-9]{64}',v):continue
            out[k]=v
        if '_session' in data:out['_session']=files.clean_session(data['_session'])
        if '_events' in data:out['_events']=files.events(data['_events'])
        if files.log_id(data.get('_log')):out['_log']=data['_log']
        for row in (data.get('vk_errors') or [])[:5]:
            if (isinstance(row,list) and len(row)==2 and re.fullmatch(r'vk[A-Za-z0-9_]{2,64}',str(row[0]))
                    and type(row[1]) is int and -2**31<=row[1]<0):
                out.setdefault('vk_errors',[]).append(row)
        return out
    except (OSError,ValueError,TypeError,RecursionError):return None

def summary(d):
    rows=[]
    if d.get('result')=='interrupted':rows.append('Recovered partial diagnostics after interruption')
    if d.get('cpu_test'):rows.append('CPU test '+str(d['cpu_test']))
    if d.get('_cpu'):rows.append('CPU mode '+str(d['_cpu'].get('mode','unknown')))
    if d.get('_freeze'):
        loss=d['_freeze'].get('device_lost')
        rows.append('Extended diagnostics enabled')
        fault=d['_freeze'].get('crash')
        if isinstance(fault,dict) and re.fullmatch(r'0x[0-9A-F]{8}',str(fault.get('exception'))):
            detail='Exception '+fault['exception']
            module=fault.get('module')
            if module and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+-]{0,90}\.(?:exe|dll|asi)',str(module),re.I):
                detail+=' in '+module
            if fault.get('source') in ('bugsplat','event1000'):detail+=' ('+fault['source']+')'
            rows.append(detail)
        if isinstance(loss,dict) and loss.get('code')==-4:rows.append('VK_ERROR_DEVICE_LOST '+str(loss.get('first_api','')))
    def line(*fields):
        parts=[f'{label}: {d[k]}' for k,label in fields if k in d]
        if parts:rows.append(' | '.join(parts))
    line(('version','DoomPascal'),('windows','Windows'),('method','Launch'))
    line(('gpu','GPU'),('vram_mib','VRAM MiB'),('driver','Driver'))
    line(('cpu','CPU'),('ram_gib','RAM GiB'),('avx2','AVX2'))
    line(('vulkan','Vulkan'),('loader_api','Loader'),('preflight','Check'))
    line(('profile','Profile'),('skip_intros','Skip intros'),('requested_rt_off','Force RT Off'))
    if d.get('rx5000_format91'):rows.append('RX 5000 format 91 fix: active')
    line(('result','Launcher'),('game_exit','Game exit'),('check_error','Check error'))
    line(('stage','Last stage'),('error_code','Error'))
    if d.get('preflight')=='blocked':line(('status','GPU status'),('loader_trust','Loader verification'))
    line(('probe_stage','Stage'),('probe_reason','Reason'),('loader_reason','Loader error'))
    line(('vk_result_name','Vulkan error'),('vk_result','VkResult'),('win32_error','Windows error'))
    line(('processed','Shaders'),('errors','Errors'),('preloaded','Preloaded'))
    line(('modified','Modified'),('modules','Modules'),('session_seconds','Seconds'))
    line(('successful','Pipelines OK'),('failed','Failed'),('incomplete_count','Pending'))
    line(('present','Present calls'),('present_errors','Present errors'))
    line(('out_of_date','Out of date'),('recreated','Recreated'))
    line(('vk_errors','Vulkan errors'))
    return '\n'.join(rows)

def archive(d):
    keys=('gpu','pci','vulkan','driver','driver_raw',*FEATURES,*SAFE_KEYS)
    gpu=''.join(f'{k}={d[k]}\n' for k in keys if k in d)
    return files.make_archive(summary(d),gpu,d)
