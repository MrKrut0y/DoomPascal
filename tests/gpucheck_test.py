"""Exercise fail-closed adapter/loader selection without a game or a real driver."""
from pathlib import Path
import contextlib, io, json, subprocess, sys, tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import gpucheck as g

with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
    root=Path(d)
    path=root/'vulkan-1.dll'
    path.write_bytes(b'test fixture')
    ref=root/'loader.sha256'
    ref.write_text(g.digest(path))
    def run(status=0,details=b'status=candidate',exports=True,signature=True,blocked=False,nv=False):
        proc=subprocess.CompletedProcess([],status,stdout=details)
        with patch.object(g,'system_dir',return_value=root),patch.object(g,'signed_loader',return_value=signature),\
             patch.object(g,'exports_ok',return_value=exports),patch.object(g.subprocess,'run',return_value=proc) as probe:
            try:
                result=g.check(root,root)
            except RuntimeError:
                assert blocked
            else:
                profile='native_rt' if b'status=rt_performance' in details else 'pascal' if b'status=candidate' in details else 'rt_off'
                assert not blocked and result==(g.digest(path),profile,nv)
            report=(root/'evidence'/g.REPORT).read_text()
            assert str(root) not in report and 'unrelated' not in report
            assert ('preflight=blocked' in report)==blocked
            return probe.called
    assert run(details=b'unrelated\nstatus=candidate')
    assert run(20,b'status=need_ray_tracing_pipeline',blocked=True)
    assert run(0,b'status=rt_performance')
    assert run(0,b'status=candidate\nstatus=rt_performance')
    assert run(20,b'status=rt_performance',blocked=True)
    assert run(0,b'status=native_ray_query',blocked=True)
    assert run(0,b'status=rt_off')
    assert run(0,b'GPU 0 | GTX | PCI 10de:1c82 | test\nstatus=rt_off',nv=True)
    assert run(0,b'GPU 0 | AMD | PCI 1002:67df | test\nstatus=rt_off\nGPU 1 | GTX | PCI 10de:1c82 | test\nstatus=rt_off')
    assert run(0,b'status=rt_off\nstatus=candidate')
    assert run(0,b'status=rt_off\nstatus=rt_performance')
    assert run(0,b'status=rt_off',exports=False,blocked=True)
    assert run(10,blocked=True)
    def report():return (root/'evidence'/g.REPORT).read_text()
    assert 'probe_reason=loader_open_failed' in report()
    for cpu in ('yes','no','unknown'):
        with patch.object(g,'avx2',return_value=cpu):
            assert run(0,b'GPU 0 | Intel Iris Xe | PCI 8086:9a49 | integrated\nstatus=rt_off')
            assert 'avx2='+cpu in report() and 'preflight=candidate' in report()
    assert run(15,b'probe_stage=vkCreateInstance\ninstance_error=-9',blocked=True)
    assert 'probe_stage=vkCreateInstance' in report() and 'VK_ERROR_INCOMPATIBLE_DRIVER' in report()
    assert run(17,b'gpu_count=0',blocked=True)
    assert 'probe_reason=no_vulkan_devices' in report()
    partial=b'probe_gpu=1\nprobe_stage=vkGetPhysicalDeviceFeatures2\nunrelated'
    assert run(0xc0000005,partial,blocked=True)
    assert 'probe_gpu=1' in report() and 'probe_exit_hex=0xC0000005' in report()
    with patch.object(g,'system_dir',return_value=root),patch.object(g.subprocess,'run',
            side_effect=subprocess.TimeoutExpired('probe',25,output=partial)):
        try:g.check(root,root)
        except RuntimeError as e:assert 'timed out' in str(e)
        else:raise AssertionError('timeout allowed')
    assert 'probe_reason=timeout' in report() and 'probe_stage=vkGetPhysicalDeviceFeatures2' in report()
    assert 'unrelated' not in report()
    assert run(exports=False,blocked=True)
    path.write_bytes(b'another test fixture')
    assert not run(signature=False,blocked=True)
    assert run()

    # Keep this independent of the implementation constant to catch transcription errors.
    known='591d4c316a0a39f96792979ce5ebb1bb380f0015c30707ba7ac611b35ae01cfc'
    amd=b'GPU 0 | Radeon RX 470 | PCI 1002:67df | Vulkan 1.3.300\nstatus=rt_off'
    with patch.object(g,'digest',return_value=known):
        assert run(details=amd,signature=False)
        report=(root/'evidence'/g.REPORT).read_text()
        assert 'loader_reference=windows_x64_1.3.300.0' in report
        assert 'profile=rt_off' in report and 'loader_exports=pass' in report
        assert run(details=amd,exports=False,blocked=True)
        assert run(20,b'status=need_vulkan_1_3',blocked=True)

    def response(status='Valid', signer='LunarG, Inc.', kind='Authenticode'):
        raw=json.dumps(dict(status=status,signer=signer,type=kind)).encode()
        return subprocess.CompletedProcess([],0,stdout=raw)

    def verify_case(reply,reason=None,changed=False):
        lines=[]
        other=known[:-1]+'0'
        with patch.object(g,'digest',side_effect=[other,known if changed else other]),\
             patch.object(g.subprocess,'run',side_effect=[reply]) as ps:
            try:
                result=g.verify(root,root,lines)
            except RuntimeError:
                assert reason and 'loader_reason='+reason in lines,lines
                assert 'loader_trust=unverified' in lines
            else:
                assert reason is None and result==other
                assert 'loader_trust=verified_signature' in lines
            assert ps.call_count==1
            assert all('\n' not in line and '\r' not in line for line in lines)
        return lines

    for signer in g.SIGNERS:
        assert 'loader_signer='+signer in verify_case(response(signer=signer))
    assert 'loader_signature_type=Catalog' in verify_case(response(kind='Catalog'))
    verify_case(response('NotSigned','','None'),'unsigned')
    verify_case(response('HashMismatch'),'signature_not_valid')
    verify_case(response('UnknownError','Microsoft Azure Code Sign'),'signature_not_valid')
    verify_case(response(signer='Microsoft Azure Code Sign'),'unrecognized_signer')
    verify_case(response(signer='LunarG, Inc.\nloader_trust=reference'),'unrecognized_signer')
    verify_case(response(), 'file_changed', changed=True)
    verify_case(subprocess.TimeoutExpired('powershell',25),'signature_timeout')
    verify_case(FileNotFoundError(),'signature_check_failed')
    verify_case(subprocess.CalledProcessError(1,'powershell'),'signature_check_failed')
    for raw in (b'',b'{}',b'not json',b'{"status":"Valid","signer":null,"type":1}'):
        verify_case(subprocess.CompletedProcess([],0,stdout=raw),'signature_response_invalid')
    with patch.object(g,'system_dir',return_value=root),\
         patch.object(g.subprocess,'run',side_effect=[response('NotTrusted')]) as ps:
        try:
            g.check(root,root)
        except RuntimeError:
            assert ps.call_count==1
            report=(root/'evidence'/g.REPORT).read_text()
            assert 'loader_signature=NotTrusted' in report and 'loader_reason=signature_not_valid' in report
            assert 'preflight=blocked' in report and 'profile=' not in report
        else:
            raise AssertionError('Untrusted signature reached GPU probe')
print('PASS loader references, signature diagnostics, blocked loaders, GPU selection and exports')
