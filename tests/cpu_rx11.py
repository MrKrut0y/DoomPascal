"""Exercise the RX 5700 + AVX-only launcher path from issue #28 in a temporary game folder."""
import io, json, os, struct, sys, tempfile, zipfile
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
base=Path.cwd()
sys.path.insert(0,str(base/'tools'))
from launcher_config_test import fixture
with tempfile.TemporaryDirectory(dir=base/'build') as tmp, ExitStack() as stack:
    root=Path(tmp)
    stack.enter_context(patch.dict(os.environ,LOCALAPPDATA=tmp,TEMP=tmp,TMP=tmp))
    import pascal as p, gpucheck as g, issue_report, report_files, rtstats
    p.ROOT=base/'build/payload'
    game=root/'Game'
    (game/p.CFG).parent.mkdir(parents=True)
    (game/p.CFG).write_bytes(fixture())
    for name in p.EXES:
        (game/name).write_bytes(name.encode())
        p.EXES[name]=p.digest(game/name)
    def snapshot():
        return {f.relative_to(game):p.digest(f) for f in game.rglob('*') if f.is_file()}
    before=snapshot()
    def probe(_root,lines):
        g.probe_output(b'GPU 0 | AMD Radeon RX 5700 | PCI 1002:731f | Vulkan 1.4.315 | driver 8388961\nRT_pipeline=0 AS=0 deferred=0 address=1 swapchain=1 ray_query=0 FP16=1 mesh_NV=0\nstatus=rt_off\nrx5000_fp16=1\nfragment_shading_rate_ext=0\nvram_mib=8192\n',lines)
        return 0
    def serve(launch,notify,prepared=False):
        assert prepared and p.tr.keep_fp16 and p.tr.raster
        assert p.digest(game/p.DLL)==p.digest(p.ROOT/'off-native.dll')
        with rtstats.session(p.tr.queue) as stats:
            # Simulated CPU status, independent of the laptop's own CPU.
            struct.pack_into('<Q',stats.view,rtstats.LOG_OFFSET+rtstats.LOG_ID.size,3)
            stats.progress(p.tr.queue,1.0)
        data=dict(version=g.VERSION,direct_exit='0xC000001D',profile=dict(present=0),
                  vulkan_startup=dict(device_commands=dict(rx5000_format91=True)))
        p.atomic(p.HOME/'evidence'/'last-session-064-off.json',json.dumps(data).encode())
        return True
    stack.enter_context(patch.object(g,'run_probe',probe))
    stack.enter_context(patch.object(g,'avx2',return_value='no'))
    stack.enter_context(patch.object(p,'processes',return_value={'steam.exe'}))
    stack.enter_context(patch.object(p,'serve',side_effect=serve))
    for mode in (1,2,3):
        opts=dict(no_intro=mode!=1,off=mode==3,diagnostics=True)
        rec=issue_report.Run(p.HOME,g.VERSION,g.REPORT,'Steam',not opts['no_intro'],opts['off'])
        with patch.object(p,"busy",return_value=False):
            try:
                status=p.run('play',selection=(game/'steam.exe',game),**opts)
            finally:os.chdir(base)
        assert status=='restored' and snapshot()==before and not p.STATE.exists()
        result=rec.collect(status)
        assert result['profile']=='rt_off_native' and result['avx2']=='no'
        assert result['rx5000_format91'] and result['game_exit']=='0xC000001D'
        data=report_files.make_archive(issue_report.summary(result),'',result)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            assert json.loads(z.read('cpu.json'))['mode']=='avx_fallback'
            assert 'freeze.json' in z.namelist()
            assert b'RX 5000 format 91 fix: active' in z.read('system.txt')
        print('PASS RX 5700 and AVX-only fixture, mode',mode,'FP16, DLL selection, restore and ZIP')
