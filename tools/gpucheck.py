"""Check the real Windows loader and GPUs before changing any game files."""
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VERSION='0.6.0'
REPORT='gpu-check-rx5000-lab7.txt'

# Windows x64 Vulkan Loader 1.3.300.0, Microsoft symbol server:
# https://msdl.microsoft.com/download/symbols/vulkan-1.dll/69054FB915f000/vulkan-1.dll
# Match only this build. Version strings and Azure signing names are not trust anchors.
WINDOWS_LOADER_1_3_300='591d4c316a0a39f96792979ce5ebb1bb380f0015c30707ba7ac611b35ae01cfc'
SIGNERS=('Microsoft Windows Hardware Compatibility Publisher','LunarG, Inc.','LunarG, Inc','LunarG Inc.')

def system_dir():
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
    if not 0<n<len(buf):
        raise RuntimeError('System directory not found.')
    return Path(buf.value)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def signed_loader(system,log):
    # Fixed path and fixed command. No user-provided arguments or downloaded DLLs.
    cmd=r"""$ErrorActionPreference='Stop'
$p=Join-Path ([Environment]::SystemDirectory) 'vulkan-1.dll'
$s=Get-AuthenticodeSignature -LiteralPath $p
$name=''
if ($s.SignerCertificate) {$name=$s.SignerCertificate.GetNameInfo('SimpleName',$false)}
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::Write((ConvertTo-Json -Compress -InputObject @{
    status=[string]$s.Status; type=[string]$s.SignatureType; signer=$name
}))"""
    # PowerShell 7 can export a module path that shadows Windows PowerShell 5.1.
    env=dict(os.environ,PSMODULEPATH=str(system/'WindowsPowerShell/v1.0/Modules'))
    try:
        result=subprocess.run([system/'WindowsPowerShell/v1.0/powershell.exe','-NoProfile',
                               '-NonInteractive','-Command',cmd],env=env,timeout=25,capture_output=True,
                              creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    except subprocess.TimeoutExpired:
        log.append('loader_reason=signature_timeout')
        return False
    except (OSError,subprocess.SubprocessError):
        log.append('loader_reason=signature_check_failed')
        return False
    try:
        info=json.loads(result.stdout.decode('utf-8-sig'))
        status,kind,name=info['status'],info['type'],info['signer']
        if not (isinstance(name,str) and re.fullmatch('[A-Za-z0-9_]{1,48}',status)
                and re.fullmatch('[A-Za-z0-9_]{1,48}',kind)):
            raise ValueError
    except (ValueError,TypeError,KeyError):
        log.append('loader_reason=signature_response_invalid')
        return False
    # Only log a bounded display name, never PowerShell output or local paths.
    display=re.sub(r'[^A-Za-z0-9 .,_()&+-]','?',name[:96])
    log.extend(['loader_signature='+status,'loader_signature_type='+kind,
                'loader_signer='+(display or 'none')])
    if status!='Valid':
        log.append('loader_reason='+('unsigned' if status=='NotSigned' else 'signature_not_valid'))
        return False
    if name not in SIGNERS:
        log.append('loader_reason=unrecognized_signer')
        return False
    return True

def exports_ok(root,path,profile):
    if profile in ('rt_off','rt_off_native'):
        names=(root/'vk13.txt').read_text(encoding='ascii').splitlines()
    else:
        names=(root/'loader-exports.txt').read_text(encoding='ascii').splitlines()[2:]
    if not names or 'vkGetInstanceProcAddr' not in names:
        return False
    dll=ctypes.WinDLL(str(path),winmode=0x800)
    return all(hasattr(dll,n) for n in names)

def verify(root,system,log):
    loader=system/'vulkan-1.dll'
    actual=digest(loader)
    log.append('loader_sha256='+actual)
    if actual==WINDOWS_LOADER_1_3_300:
        log.extend(['loader_trust=reference','loader_reference=windows_x64_1.3.300.0'])
    elif actual==(root/'loader.sha256').read_text().strip():
        log.extend(['loader_trust=reference','loader_reference=build'])
    elif not signed_loader(system,log):
        log.append('loader_trust=unverified')
        raise RuntimeError('Vulkan loader verification failed. See loader_reason in the report.')
    elif digest(loader)!=actual:
        log.extend(['loader_reason=file_changed','loader_trust=unverified'])
        raise RuntimeError('Vulkan loader changed.')
    else:
        log.append('loader_trust=verified_signature')
    return actual

def avx2():
    # PF_AVX2_INSTRUCTIONS_AVAILABLE requires Windows 10 2004 or newer.
    try:
        if sys.getwindowsversion().build>=19041:
            return 'yes' if ctypes.windll.kernel32.IsProcessorFeaturePresent(40) else 'no'
    except (OSError,AttributeError):
        pass
    return 'unknown'

PROBE_ERRORS={
    10:'loader_open_failed',11:'missing_vkGetInstanceProcAddr',12:'missing_vulkan_function',
    13:'loader_version_failed',14:'need_vulkan_1_2',15:'create_instance_failed',
    16:'enumerate_gpus_failed',17:'no_vulkan_devices',20:'no_eligible_gpu',
}
VK_ERRORS={-1:'VK_ERROR_OUT_OF_HOST_MEMORY',-2:'VK_ERROR_OUT_OF_DEVICE_MEMORY',
           -3:'VK_ERROR_INITIALIZATION_FAILED',-4:'VK_ERROR_DEVICE_LOST',
           -6:'VK_ERROR_LAYER_NOT_PRESENT',-7:'VK_ERROR_EXTENSION_NOT_PRESENT',
           -8:'VK_ERROR_FEATURE_NOT_PRESENT',-9:'VK_ERROR_INCOMPATIBLE_DRIVER',5:'VK_INCOMPLETE'}

def probe_output(raw,lines):
    stage='start_vkcheck'
    gpu=None
    for line in (raw or b'').decode('ascii','replace').splitlines():
        if re.fullmatch(r'probe_stage=[A-Za-z0-9_]{1,100}',line):
            stage=line.split('=',1)[1]
        elif re.fullmatch(r'probe_gpu=\d{1,2}',line):
            gpu=line
        elif line.startswith(('GPU ','loader_api=','RT_pipeline=','status=','rt_off_available=',
                              'rx5000_fp16=','device_error=','gpu_count=','win32_error=',
                              'instance_error=','vk_result=')):
            lines.append(line[:512])
            result=re.search(r'(?:instance_error|vk_result|VkResult)=(-?\d{1,11})$',line)
            if result and int(result[1]) in VK_ERRORS:
                lines.append('vk_result_name='+VK_ERRORS[int(result[1])])
    if gpu and stage in ('vkGetPhysicalDeviceProperties','vkEnumerateDeviceExtensionProperties',
                         'vkGetPhysicalDeviceFeatures2'):
        lines.append(gpu)
    return stage

def run_probe(root,lines):
    try:
        probe=subprocess.run([root/'vkcheck.exe'],cwd=root,capture_output=True,
                             timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        stage=probe_output(exc.stdout,lines)
        lines.extend(['probe_stage='+stage,'probe_reason=timeout','probe_timeout_seconds=25'])
        raise RuntimeError('Vulkan check timed out: '+stage) from exc
    stage=probe_output(probe.stdout,lines)
    code=probe.returncode
    if code:
        reason=PROBE_ERRORS.get(code,'probe_terminated')
        if code!=20:lines.append('probe_stage='+stage)
        lines.extend(['probe_error='+str(code),'probe_reason='+reason])
        if code not in PROBE_ERRORS:lines.append('probe_exit_hex=0x%08X'%(code & 0xffffffff))
        if code!=20:raise RuntimeError(f'Vulkan check failed: {stage} ({reason}).')
    return code

def check(root,home,off=False,*,lab=False):
    lines=['DoomPascal '+VERSION,'avx2='+avx2()]
    report=home/'evidence'/REPORT
    ok=False
    stage='system_directory'
    try:
        system=system_dir()
        stage='verify_loader'
        expected=verify(root,system,lines)
        stage='start_vkcheck'
        code=run_probe(root,lines)
        # Keep working discrete configurations ahead of newly eligible iGPUs.
        profiles={'rt_performance':'native_rt','candidate':'pascal','rt_off':'rt_off'}
        choices=[]
        card=''
        for i,line in enumerate(lines):
            if line.startswith('GPU '):card=line
            if not line.startswith('status='):continue
            status=line[7:]
            if status in profiles:
                available=lines[i+1:i+2]==['rt_off_available=1']
                choices.append((card.endswith(' | integrated'),list(profiles).index(status),i,
                                card,profiles[status],available))
        if code!=0 or not choices:
            if not code:lines.append('probe_reason=missing_gpu_status')
            raise RuntimeError('No eligible GPU found.')
        if lab=='gtx-control':
            choices=[c for c in choices if c[4]=='pascal' and c[5] and '| PCI 10de:1b06 |' in c[3]]
            if not choices:raise RuntimeError('Control build requires a compatible GTX 1080 Ti.')
            lines.append('gtx_control=eligible')
        elif lab:
            choices=[c for c in choices if c[4]=='rt_off' and lines[c[2]+1:c[2]+2]==['rx5000_fp16=1']
                    and re.search(r'\| PCI 1002:(?:731e|731f|7340) \|',c[3])]
            if not choices:
                lines.append('rx5000_lab=not_eligible')
                raise RuntimeError('This lab requires a compatible Radeon RX 5000.')
            lines.append('rx5000_lab=eligible')
        _,_,index,card,profile,available=min(choices)
        if card:lines.append('selected='+card.split(' | ',1)[0])
        if (profile=='rt_off' and lines[index+1:index+2]==['rx5000_fp16=1']
                and re.search(r'\| PCI 1002:(?:731e|731f|7340) \|',card)):
            profile='rt_off_native'
        elif off and profile!='rt_off':
            if not available:raise RuntimeError('RT Off requires a compatible GPU with Vulkan 1.3.')
            profile='rt_off_native' if profile=='native_rt' else 'rt_off'
        lines.append('profile='+profile)
        stage='loader_exports'
        exports=exports_ok(root,system/'vulkan-1.dll',profile)
        lines.append('loader_exports='+('pass' if exports else 'incomplete'))
        if not exports:
            raise RuntimeError('Missing Vulkan loader exports.')
        ok=True
        return expected,profile,'| PCI 10de:' in card
    except (OSError,subprocess.SubprocessError) as e:
        lines.append('probe_stage='+stage)
        lines.append('check_error='+type(e).__name__)
        if getattr(e,'winerror',None):lines.append('win32_error='+str(e.winerror))
        raise RuntimeError('Vulkan check failed: '+stage+' ('+type(e).__name__+').') from e
    finally:
        lines.append('preflight='+('candidate' if ok else 'blocked'))
        print('\n'.join(lines),flush=True)
        report.parent.mkdir(exist_ok=True,parents=True)
        temp=report.with_suffix('.tmp')
        temp.write_text('\n'.join(lines)+'\n',encoding='utf8')
        temp.replace(report)
        print(report,flush=True)
        if 'avx2=no' in lines:
            ru=(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023)==25
            print('Внимание! AVX2 недоступен. Игра может вылететь. Проверка AVX2 не блокирует запуск.' if ru else
                  'Warning: AVX2 unavailable. The game may crash. The AVX2 check does not block launch.',flush=True)
