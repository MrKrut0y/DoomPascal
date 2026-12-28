"""One-shot Linux folder selection for a standalone Windows installation."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

EXE = 'DOOMTheDarkAges.exe'


def choose():
    ru = (os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG', '')).lower().startswith('ru')
    title = 'Выберите папку DOOM: The Dark Ages' if ru else 'Select the DOOM: The Dark Ages folder'
    if os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'):
        for tool, flags in [('zenity', ['--file-selection', '--directory', '--title='+title]),
                            ('kdialog', ['--getexistingdirectory', str(Path.home()), '--title', title])]:
            binary = shutil.which(tool)
            if not binary:
                continue
            try:
                result = subprocess.run([binary, *flags], stdout=subprocess.PIPE, text=True)
            except OSError:
                continue
            if result.returncode in (1, 5, -2, -15):
                return None
            if result.returncode == 0:
                return result.stdout.rstrip('\n') or None
    if not sys.stdin.isatty():
        raise RuntimeError('No folder picker available. Use --game-dir "/path/to/game".')
    try:
        value = input('Папка игры (Enter для отмены): ' if ru else 'Game folder (Enter to cancel): ').strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value or None


def find_game(folder):
    if not folder:
        raise RuntimeError('Specify a game folder.')
    root = Path(folder).expanduser().resolve(strict=True)
    for directory in (root, root/'Content'):
        files = (directory/EXE, directory/'base/common.resources', directory/'base/core.resources')
        if all(p.is_file() and not p.is_symlink() for p in files):
            break
    else:
        raise RuntimeError('Select the folder containing DOOMTheDarkAges.exe and base with common.resources and core.resources.')
    with files[0].open('rb') as f:
        head = f.read(64)
        if len(head) == 64 and head[:2] == b'MZ':
            f.seek(struct.unpack_from('<I', head, 60)[0])
            pe = f.read(26)
            if len(pe) == 26 and pe[:6] == b'PE\0\0\x64\x86' and pe[24:] == b'\x0b\x02':
                flags = struct.unpack_from('<H', pe, 22)[0]
                if flags & 2 and not flags & 0x2000:
                    return files[0].resolve(strict=True)
    raise RuntimeError('Expected a 64-bit Windows game executable.')


def prepare(folder, runner, prefix):
    exe = find_game(folder)
    binary = shutil.which(runner) if runner else shutil.which('wine') or shutil.which('wine64')
    if not binary:
        raise RuntimeError('Runner not found in PATH: '+(runner or 'wine / wine64'))
    overrides = {}
    if prefix is not None:
        if not prefix or not Path(prefix).expanduser().is_dir():
            raise RuntimeError('Select an existing Wine prefix directory.')
        overrides['WINEPREFIX'] = str(Path(prefix).expanduser().resolve(strict=True))
    return [os.path.abspath(binary), str(exe)], exe.parent, overrides
