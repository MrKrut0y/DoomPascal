"""Windows x64 AMD/Intel integration with a temporary Vulkan program and no game data."""
from pathlib import Path
import json, os, sys, tempfile, subprocess
root=Path.cwd()
sys.path[:0]=[str(root/'tools'),str(root/'tests')]
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(LOCALAPPDATA=tmp,TMP=tmp,TEMP=tmp)
    from graphics_trace import shaders
    import pascal as p
    p.ROOT=root/'build/payload'
    game=Path(tmp)/'DOOM'
    (game/'base').mkdir(parents=True)
    for name in ['common.resources','core.resources']:
        (game/'base'/name).write_bytes(b'fixture')
    shaders(Path(tmp))
    code=(root/'tests/graphics_probe.cpp').read_text().replace('L"amd.dll"','L"vulkan-1.dll"').replace('puts("PASS:', 'Sleep(3400); puts("PASS:')
    src=Path(tmp)/'probe.cpp'
    src.write_text(code)
    subprocess.run(['g++','-std=c++17','-static','-O1','-Ibuild/Vulkan-Headers-1.4.312/include',src,'-o',game/p.installations.EXE], check=True)
    def files():return {q.relative_to(game):p.digest(q) for q in game.rglob('*') if q.is_file()}
    initial=files()
    opts=dict(selection=(None,game),no_intro=True,off=True)
    try:
        assert p.run('check',**opts)=='unverified'
        try:p.run('play',confirm=lambda *_:False,**opts)
        except RuntimeError as exc:assert 'cancelled' in str(exc)
        else:raise AssertionError('missing cancellation')
        assert initial==files() and not p.STATE.exists()
        assert p.run('play',confirm=lambda *_:True,**opts)=='restored'
        assert initial==files() and not p.STATE.exists()
        report=json.loads(next((p.HOME/'evidence').glob('Freeze-Lab-2-*.txt')).read_text())
        print(report['attached'],report['memory_max'])
        assert report['finished'] and report['attached'] and report['memory_max']['game_ram']>0 and any(row['memory'].get('gpu_capacity',0)>0 for row in report['tail'])
        print('PASS: Direct check, decline, run, Vulkan, memory and clean restore')
    finally:os.chdir(root)
