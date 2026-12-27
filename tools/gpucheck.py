"""Check the real Windows loader and GPUs before changing any game files."""
import ctypes
import hashlib
import os
import subprocess
from pathlib import Path

VERSION='0.4.0'
REPORT='gpu-check-040.txt'

def system_dir():
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
    if not 0<n<len(buf):
        raise RuntimeError('System directory not found.')
    return Path(buf.value)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def signed_loader(system):
    # Fixed path and fixed command. No user-provided arguments or downloaded DLLs.
    cmd=r"""$ErrorActionPreference='Stop'
$p=Join-Path ([Environment]::SystemDirectory) 'vulkan-1.dll'
$s=Get-AuthenticodeSignature -LiteralPath $p
if ($s.Status -ne 'Valid') {exit 1}
$name=$s.SignerCertificate.GetNameInfo('SimpleName',$false)
if ($name -notin @('Microsoft Windows Hardware Compatibility Publisher','LunarG, Inc.','LunarG, Inc','LunarG Inc.')) {exit 2}
exit 0"""
    # PowerShell 7 can export a module path that shadows Windows PowerShell 5.1.
    env=dict(os.environ,PSMODULEPATH=str(system/'WindowsPowerShell/v1.0/Modules'))
    result=subprocess.run([system/'WindowsPowerShell/v1.0/powershell.exe','-NoProfile',
                           '-NonInteractive','-Command',cmd],env=env,timeout=25,capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode==0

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
    if actual==(root/'loader.sha256').read_text().strip():
        log.append('loader_trust=reference')
    else:
        if not signed_loader(system) or digest(loader)!=actual:
            log.append('loader_trust=unverified')
            raise RuntimeError('Unverified Vulkan loader version.')
        log.append('loader_trust=verified_signature')
    return actual

def check(root,home,off=False,choose=None):
    lines=['DoomPascal '+VERSION]
    report=home/'evidence'/REPORT
    ok=False
    try:
        system=system_dir()
        expected=verify(root,system,lines)
        probe=subprocess.run([root/'vkcheck.exe'],cwd=root,capture_output=True,
                             timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
        for line in probe.stdout.decode('ascii','replace').splitlines():
            if line.startswith(('GPU ','loader_api=','RT_pipeline=','status=','rt_off_available=','instance_error=')):
                lines.append(line[:512])
        if probe.returncode not in (0,20):
            lines.append('probe_error='+str(probe.returncode))
            raise RuntimeError('Vulkan GPU check failed.')
        # Prefer the least invasive profile when several adapters qualify.
        profiles={'rt_performance':'native_rt','candidate':'pascal','rt_off':'rt_off'}
        profile=next((p for status,p in profiles.items() if 'status='+status in lines),None)
        if probe.returncode!=0 or not profile:
            raise RuntimeError('No eligible GPU found.')
        card=''
        available=False
        for i,line in enumerate(lines):
            if line.startswith('GPU '):card=line
            if line.startswith('status=') and profiles.get(line[7:])==profile:
                available=profile=='native_rt' and lines[i+1:i+2]==['rt_off_available=1']
                break
        if available and not off and choose is not None:
            off=choose()
            if off is None:
                lines.append('selection=cancelled')
                return expected,None,False
        if off and profile!='rt_off':
            if not available:raise RuntimeError('RT Off requires a compatible GPU with Vulkan 1.3.')
            profile='rt_off_native'
        lines.append('profile='+profile)
        exports=exports_ok(root,system/'vulkan-1.dll',profile)
        lines.append('loader_exports='+('pass' if exports else 'incomplete'))
        if not exports:
            raise RuntimeError('Missing Vulkan loader exports.')
        ok=True
        return expected,profile,'| PCI 10de:' in card
    except (OSError,subprocess.SubprocessError) as e:
        lines.append('check_error='+type(e).__name__)
        raise RuntimeError('Vulkan GPU check failed.') from e
    finally:
        lines.append('preflight='+('cancelled' if 'selection=cancelled' in lines else 'candidate' if ok else 'blocked'))
        print('\n'.join(lines),flush=True)
        report.parent.mkdir(exist_ok=True,parents=True)
        temp=report.with_suffix('.tmp')
        temp.write_text('\n'.join(lines)+'\n',encoding='utf8')
        temp.replace(report)
        print(report,flush=True)
