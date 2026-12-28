"""Optional update notifications for Linux launches and manual terminal checks."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TOOLS=HERE if (HERE/'updates.py').is_file() else HERE.parent/'tools'
sys.path.insert(0,str(TOOLS))
import updates
sys.path.pop(0)


def home():
    root=os.environ.get('XDG_CONFIG_HOME','')
    return (Path(root) if os.path.isabs(root) else Path.home()/'.config')/'doompascal'


def text(en,ru):
    locale=os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG','')
    return ru if locale.lower().startswith('ru') else en


def start(current):
    # The native profiles exec Proton, which would discard a Python thread.
    # Pass only the mod version. Do not pass Steam's game command or Vulkan overrides.
    try:
        if (home()/updates.DISABLED).exists():
            return
        subprocess.Popen([sys.executable,'-I',str(HERE/'notice.py'),current],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         start_new_session=True,close_fds=True)
    except (OSError,RuntimeError):
        pass


def notify(tag):
    page=updates.release_page(tag)
    title=text('DoomPascal {} is available','Доступна версия DoomPascal {}').format(tag[1:])
    print(title+' — '+page,file=sys.stderr,flush=True)
    tool=shutil.which('notify-send')
    if not tool:
        return
    cmd=[tool,'-a','DoomPascal','-t','15000']
    options=dict(capture_output=True,text=True,timeout=30)
    action='--action=open='+text('Open release','Открыть релиз')
    result=subprocess.run(cmd+[action,title,page],**options)
    if result.returncode:
        # Older libnotify versions may not understand --action.
        subprocess.run(cmd+[title,page],**options)
    elif result.stdout.strip()=='open' and not (home()/updates.DISABLED).exists():
        subprocess.run(['xdg-open',page],timeout=10,stdout=subprocess.DEVNULL)


def command(option,current):
    if option in ('--disable-updates','--enable-updates'):
        enabled=option=='--enable-updates'
        updates.set_enabled(home(),enabled)
        print(text('Update checks enabled.', 'Проверка обновлений включена.') if enabled
              else text('Update checks disabled.', 'Проверка обновлений отключена.'))
        return 0
    if (home()/updates.DISABLED).exists():
        print(text('Checks disabled. Use --enable-updates to enable them.',
                   'Проверка отключена. Для включения используйте --enable-updates.'))
        return 0
    try:
        tag=updates.check(home(),current)
    except Exception:
        print(text('Could not check GitHub releases.', 'Не удалось проверить релизы GitHub.'),file=sys.stderr)
        return 1
    if tag:
        print(text('Update available','Доступно обновление'),tag,updates.release_page(tag))
    else:
        print(text('No newer release found.', 'Новых версий нет.'))
    return 0


if __name__=='__main__':
    try:
        tag=updates.check(home(),sys.argv[1])
        if tag:
            notify(tag)
    except Exception:
        # Network, desktop or browser failures must never interfere with Proton.
        pass
