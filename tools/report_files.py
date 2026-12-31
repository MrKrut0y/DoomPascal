"""Filtered, local-only diagnostic snapshots. Never search TEMP for unrelated logs."""
import ctypes
from datetime import datetime
import io
import json
import re
import tempfile
from pathlib import Path
import zipfile

import pipeline_trace
from pathlib import Path
import lab_runtime as lab

NUMBERS=set("""
processed errors preloaded pending_requests session_seconds requests memory_hits file_hits
preload_seconds last_shader_seconds present present_errors modified modules query_sites attached
failed successful started returned incomplete_count rejected other_results out_of_date recreated
rx5000_format91 trace_dispatches rt_stages tlas blas first_present malformed_lines as_objects
indirect_as skipped fps_limit fifo_active fifo_skipped paced_waits wait_us startup_serial
parallel_resumed truncated more_unresolved pending_count created fallback_returned
default_called other_called advertised fixed id thread batch cache index flags subpass next_type
render_pass specialization_count specialization_bytes converted polygon cull front discard result us stage
""".split())
GROUPS=set("""
profile skipped device_commands graphics_pipelines vulkan_startup shader_conversions
fragment_shading_rate raster calls unresolved
""".split())
ARRAYS={'incomplete','recent','last_nonzero','pending','last_errors','items','stages'}
STRINGS={
    'api':r'vk[A-Za-z0-9_]{2,100}', 'version':r'[0-9.]{3,16}',
    'pci':r'[0-9a-f]{4}:[0-9a-f]{4}', 'direct_exit':r'0x[0-9A-Fa-f]{8}',
    'mode':r'rt-performance|rt-baseline|fifo-keep',
    'shader_pass':r'rt_off_native|rt_off|base',
    'phase':r'finished|startup|waiting|proxy|translation|driver|invalid_stage|rejected_shader',
    'stage':r'|'.join(pipeline_trace.STAGES.values()),
    'status':r'no_graphics_log|log_unavailable|temp_unavailable|unavailable',
    **{k:r'[0-9a-f]{8}' for k in ('source','final','inline')}
}
EVENTS={'preparing','checking','preloaded','waiting','running','snapshot','off','native',
        'no_frame','summary','rt_done','xbox_inactive','restoring','probing','restored','failed'}
ERRORS={
    'Start Steam first.':'steam_not_running',
    'Close DOOM and the game launcher first.':'game_already_running',
    'Another launcher is running.':'launcher_busy',
    'Direct launch cancelled.':'cancelled',
    'No eligible GPU found.':'no_eligible_gpu',
    'Direct launch ended early.':'direct_early_exit',
    'Game not detected within':'game_timeout',
    'Shader conversion failed.':'shader_conversion',
    'Missing Vulkan loader exports.':'missing_exports',
    'Vulkan loader verification failed.':'loader_verification',
    'Unsupported file or Steam update':'unexpected_game_files',
    'launcher.cfg:':'launcher_config',
    'Restore the previous session first.':'restore_required',
    'Game executable changed':'executable_changed'
}

def error_code(exc):
    if isinstance(exc,PermissionError):return 'permission_denied'
    if isinstance(exc,FileNotFoundError):return 'missing_file'
    if isinstance(exc,TimeoutError):return 'timeout'
    if isinstance(exc,OSError):return 'os_error'
    return next((code for prefix,code in ERRORS.items() if str(exc).startswith(prefix)),'launcher_error')


def clean_session(data,depth=0):
    """Retain numeric pipeline diagnostics and known identifiers. Ignore arbitrary strings."""
    if not isinstance(data,dict) or depth>9:return {}
    out={}
    for k,v in data.items():
        if k in NUMBERS and type(v) in (bool,int,float) and -2**63<=v<2**64:
            out[k]=v
        elif k in STRINGS and isinstance(v,str) and re.fullmatch(STRINGS[k],v):
            out[k]=v
        elif k in ('calls','unresolved') and isinstance(v,dict):
            out[k]={n:c for n,c in list(v.items())[:256]
                    if re.fullmatch(STRINGS['api'],n) and type(c) is int and 0<=c<2**63}
        elif k in GROUPS and isinstance(v,dict):
            out[k]=clean_session(v,depth+1)
        elif k in ARRAYS and isinstance(v,list):
            out[k]=[clean_session(r,depth+1) for r in v[-12:] if isinstance(r,dict)]
        elif k=='elapsed_seconds_and_present_count' and isinstance(v,list):
            out[k]=[pair for pair in v[-3600:] if isinstance(pair,list) and len(pair)==2
                    and all(type(n) in (int,float) and 0<=n<2**63 for n in pair)]
    return out


# No unstructured lines, command lines, device handles, filenames or shader entry names.
VK_LINE=re.compile(
    r'startup (?:limit|begin id=\d+ tid=\d+ api=vk\w+|end id=\d+ result=-?\d+)'
    r'|conversion (?:begin|failed|driver|end) tid=\d+ source=[a-f0-9]{8}(?: result=-?\d+)?'
    r'|(?:GIPA|GDPA) vk\w+ available=[01]|device missing vk\w+'
    r'|(?:enable|RT OFF driver extension) VK_\w+|VK_\w+=[01]'
    r'|(?:instance|vkCreateDevice|present|deferred) result=-?\d+'
    r'|(?:graphics|compute|RT) n=\d+ result=-?\d+'
    r'|instance launcher=[01] buildMode=\d+ api=\d+'
    r'|swapchain width=\d+ height=\d+ format=-?\d+ mode=-?\d+ result=-?\d+ original=-?\d+ fifo=\d+'
    r'|vrs device pci=[a-f0-9]{4}:[a-f0-9]{4} advertised=[01] fixed=[01]'
    r'|vrs (?:lookup fixed|call default)=[01]|rx5000 fmt91 adjusted=1 game=[01]'
    r'|fmt91 buffer=[a-f0-9]{8}|channel failed error=\d+ bytes=\d+'
    r'|vkCreateDevice requested|translation failed|capture STOP shader'
    r'|gfx (?:driver|wait) id=\d+ tid=\d+'
    r'|gfx end id=\d+ tid=\d+ phase=(?:driver|invalid_stage|rejected_shader) result=-?\d+ us=-?\d+'
    r'|gfx-mode serial=[01] (?:first_present=1|pci=[a-f0-9]{4})'
    r'|SPV hash=[a-f0-9]{8} bytes=\d+ stage=\d+ RayQuery=\d+ RT=\d+ Float16=\d+ Mesh=\d+'
    r'|RT Off (?:omit|keep) Vk\w+ \(sType=\d+\)'
    r'|RT Off STOP (?:unsupported device feature|chain too long): Vk\w+ \(sType=\d+\)'
    r'|RT Off STOP (?:barrier allocation|unsupported AS compaction)'
)

def log_id(value):
    if isinstance(value,(tuple,list)) and len(value)==2 and all(type(n) is int for n in value):
        if 0<value[0]<2**32 and 0<value[1]<2**64:return list(value)


def log_path(pid, tick):
    if type(pid) is not int or type(tick) is not int or not (0 < pid < 2**32 and 0 < tick < 2**64):
        return None
    root = ctypes.create_unicode_buffer(261)
    if 0 < ctypes.windll.kernel32.GetTempPathW(len(root), root) < len(root):
        return Path(root.value) / f'doom-vk-{pid}-{tick}.log'


def vulkan_log(ref):
    ids=log_id(ref)
    if not ids:return 'No Vulkan log was identified for this launch.\n'
    try:
        path=log_path(*ids)
        if path is None or path.is_symlink() or not path.is_file():raise OSError()
        # Cap work even for long sessions. Preserve startup and the last lines before exit.
        with path.open('rb') as f:
            size=f.seek(0,2)
            f.seek(0)
            cap=2*1024*1024
            if size>2*cap:
                first=f.read(cap).rpartition(b'\n')[0]
                f.seek(-cap,2)
                tail=f.read(cap).partition(b'\n')[2]
                blocks=[first,tail]
            else:blocks=[f.read(2*cap)]
    except OSError:return 'Vulkan log unavailable for this launch.\n'
    rows=['Filtered Vulkan events']
    for i,block in enumerate(blocks):
        if i:rows.append('[middle omitted]')
        for raw in block.splitlines():
            if len(raw)>512 or not raw.isascii():continue
            line=raw.decode('ascii')
            if VK_LINE.fullmatch(line):rows.append(line)
    if len(rows)==1:rows.append('No matching Vulkan events.')
    return '\n'.join(rows)+'\n'


def events(rows):
    if not isinstance(rows,list):return []
    return [s for s in rows[-64:] if isinstance(s,str) and s in EVENTS]


def make_archive(summary,gpu,info):
    timeline=events(info.get('_events'))
    lines=['DoomPascal launcher']
    for k in ('version','launched','method','profile','skip_intros','requested_rt_off'):
        if k in info:lines.append(f'{k}={info[k]}')
    lines.extend('stage='+s for s in timeline)
    for k in ('result','error_code','win32_error','game_exit','probe_reason','check_error'):
        if k in info:lines.append(f'{k}={info[k]}')
    session=clean_session(info.get('_session')) or {'status':'unavailable'}
    parts={
        'system.txt':summary+'\n',
        'gpu-check.txt':gpu or 'GPU diagnostics unavailable.\n',
        'last-session.json':json.dumps(session,indent=2)+'\n',
        'doom-vk.log':vulkan_log(info.get('_log')),
        'launcher.log':'\n'.join(lines)+'\n'
    }
    if isinstance(info.get('_lab'),dict):
        parts[lab.REPORT]=json.dumps(info['_lab'],ensure_ascii=True,indent=2)+'\n'
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in parts.items():z.writestr(name,value.encode('utf8'))
    return buf.getvalue()


def store(home,payload):
    folder=home/'reports'
    folder.mkdir(parents=True,exist_ok=True)
    # A new directory avoids replacing an earlier report or a file open in Explorer.
    dest=Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=folder))
    path=dest/('DoomPascal-'+lab.TAG+'-report.zip')
    with path.open('xb') as f:f.write(payload)
    return path


def reveal(path):
    """Windows Explorer selection without a shell command or clipboard changes."""
    shell=ctypes.windll.shell32
    pidl=ctypes.c_void_p()
    if shell.SHParseDisplayName(ctypes.c_wchar_p(str(path)),None,ctypes.byref(pidl),0,None)!=0:
        raise OSError('Could not locate ZIP')
    try:
        if shell.SHOpenFolderAndSelectItems(pidl,0,None,0)!=0:
            raise OSError('Could not select ZIP')
    finally:
        ctypes.windll.ole32.CoTaskMemFree(pidl)
