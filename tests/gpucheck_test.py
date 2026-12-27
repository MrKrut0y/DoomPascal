"""Exercise fail-closed adapter/loader selection without a game or a real driver."""
from pathlib import Path
import contextlib, io, os, subprocess, sys, tempfile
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
    assert run(exports=False,blocked=True)
    path.write_bytes(b'another test fixture')
    assert not run(signature=False,blocked=True)
    assert run()
print('PASS unknown signature, missing functions, mixed output, missing GPU and probe failure')
