"""DoomPascal 0.6.4 Beta launcher for Windows."""
import subprocess
import argparse
import ctypes
import msvcrt
import os
import updates
import xbox_game as xbox
import sys
import time

from pathlib import Path
import installations
import pascal

RU = (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023) == 25


def text(en, ru):
    return ru if RU else en


MESSAGES = {
    'xbox_checked': text('Xbox package and Vulkan checks passed. Folder write access and gameplay are untested.',
                         'Пакет Xbox и Vulkan проверены. Запись в папку игры и запуск не проверялись.'),
    'xbox_inactive': text('No connection to the Xbox game was recorded. The Vulkan proxy may not have loaded.',
                          'Связь с игрой Xbox не зафиксирована. Возможно, обёртка Vulkan не загрузилась.'),
    'candidate': text('GPU meets the initial requirements. Gameplay is unverified.',
                      'Карта прошла предварительную проверку. Совместимость в игре требует теста.'),
    'probing': text('Checking Vulkan and GPUs...', 'Проверка Vulkan и видеокарт...'),
    'checking': text('Checking game files...', 'Проверка файлов игры...'),
    'waiting': text('Waiting for DOOM...', 'Ожидание запуска DOOM...'),
    'restoring': text('Restoring original files...', 'Восстановление исходных файлов...'),
    'restored': text('Recovery complete. Files verified.', 'Восстановление завершено. Файлы проверены.'),
    'clean': text('No recovery needed.', 'Восстановление не требуется.'),
    'unverified': text('Structure checked. Compatibility with this build is unknown.', 'Структура папки проверена. Совместимость с этой сборкой неизвестна.'),
    'compatible': text('File checks passed.', 'Файлы прошли проверку.'),
}

ERRORS = {
    'Existing FSR backup. Disable the FSR guard.': 'Уже есть резервная копия FSR. Отключите защиту FSR.',
    'Unverified FidelityFX version. Disable the FSR guard.': 'Неизвестная версия FidelityFX. Отключите защиту FSR.',
    'FSR guard requires RT Off.': 'Защита FSR доступна только в режиме RT Off.',
    xbox.MISSING: 'Не найдена соответствующая установка Xbox / Microsoft Store. Войдите в приложение Xbox и проверьте установку DOOM.',
    xbox.CONTENT_MISSING: 'DOOM зарегистрирован, но подтвердить папку игры не удалось. Выберите папку Content (пункт 4) или проверьте установку в Xbox.',
    xbox.CHANGED: 'Пакет Xbox изменился во время подготовки. Перезапустите DoomPascal.',
    xbox.AMBIGUOUS: 'Не удалось однозначно определить приложение DOOM в пакете Xbox.',
    xbox.ID_ERROR: 'Windows не удалось прочитать сведения о зарегистрированном пакете DOOM.',
    xbox.DENIED: 'Не удалось прочитать EXE игры. Для Xbox / Microsoft Store проверьте установку через --xbox --check.',
    xbox.BLOCKED: 'Windows не разрешила доступ к папке игры Xbox или файлам Vulkan. Права доступа не менялись.',
    'Xbox installation detected. Use --xbox.': 'Обнаружена установка Xbox. Используйте --xbox.',
    'RT Off requires a compatible GPU with Vulkan 1.3.': 'Для RT Off нужна совместимая видеокарта с Vulkan 1.3.',
    'Steam installation detected. Use --steam or select another folder with --game-dir.': 'Найдена версия Steam. Используйте --steam или выберите другую папку через --game-dir.',
    'Start Steam first.': 'Сначала запустите Steam.',
    'Another launcher is running.': 'Другой экземпляр лаунчера уже запущен.',
    'Close DOOM and the game launcher first.': 'Сначала закройте DOOM и лаунчер игры.',
    'File changed during recovery: launcher.cfg': 'Во время восстановления launcher.cfg изменился снова. Закройте другие программы, меняющие этот файл.',
    'Backup mismatch: launcherData/base/configs/launcher.cfg': 'Резервная копия launcher.cfg отсутствует или повреждена. Текущий файл сохранён.',
    'Close the game first and run DoomPascal.exe --restore.': 'Закройте игру и выполните DoomPascal.exe --restore.',
    'Unverified Vulkan loader version.': 'Версия загрузчика Vulkan не прошла проверку.',
    'Vulkan loader verification failed. See loader_reason in the report.': 'Загрузчик Vulkan не прошёл проверку. Причина указана в строке loader_reason.',
    'Vulkan loader changed.': 'Загрузчик Vulkan изменился во время проверки. Повторите диагностику.',
    'RT baseline requires a native Ray Query GPU.': 'Для сравнения нужна видеокарта с поддержкой Ray Query.',
    'No eligible GPU found.': 'Подходящая видеокарта не найдена. Причина указана в строке status.',
    'Missing Vulkan loader exports.': 'В системном загрузчике Vulkan нет необходимых функций.',
    'Restore the previous session first.': 'Сначала выполните DoomPascal.exe --restore.',
    'Game not found. Choose the game folder or use --game-dir.': 'Игра не найдена. Выберите папку игры или укажите --game-dir.',
    'Select the DOOM folder containing DOOMTheDarkAges.exe and base.': 'Выберите папку с DOOMTheDarkAges.exe и каталогом base.',
    'Expected a 64-bit Windows game executable.': 'Нужен 64-битный EXE игры для Windows.',
    'Direct launch cancelled.': 'Прямой запуск отменён.',
    'Game executable changed during setup.': 'EXE игры изменился во время подготовки.',
    'Previous game folder unavailable.': 'Папка предыдущей сессии недоступна.',
    'Direct launch ended early. Check the game client and installation.': 'Игра сразу закрылась. Проверьте установку и требования игрового клиента.',
    'Game not detected within 3 minutes.': 'Игра не обнаружена за 3 минуты.',
}


def report(event, *counts):
    if event=='vk_log':return
    if event=='off':
        print(text('RT OFF | Experimental. RT passes are skipped. Lighting may be missing.',
                   'RT OFF | Эксперимент. Проходы трассировки пропускаются. Может отсутствовать освещение.'),flush=True)
        return
    if event=='native':
        print('RT BASELINE' if counts[0] else text('RT PERFORMANCE | Experimental. Lighting and reflections may change.',
              'RT PERFORMANCE | Эксперимент. Возможны изменения освещения и отражений.'),flush=True)
        return
    if event=='rt_done':
        data,baseline=counts
        print(text('Modules / changed / query sites / presents', 'Модули / изменено / запросы / кадры'),
              data['modules'],data['modified'],data['query_sites'],data['present'],flush=True)
        if not baseline and not data['modified']:
            print(text('No shader changes detected.', 'Изменений шейдеров не зафиксировано.'))
        return
    if event == 'preloaded':
        print(text('Preloaded {} verified shaders in {} s.', 'Проверено и загружено в память шейдеров: {} за {} с.').format(*counts),flush=True)
        return
    if event == 'snapshot':
        print(text('Still waiting for the first frame. Startup report saved to',
                   'Ожидание первого кадра. Промежуточный отчёт сохранён в файле'),counts[0],flush=True)
        return
    if event == 'no_frame':
        print(text('No frame was recorded. Vulkan startup report saved to',
                   'Вывод кадров не зафиксирован. Отчёт о запуске Vulkan сохранён в файле'),
              counts[0],flush=True)
        return
    if event == 'summary':
        print(text('\nMemory: {}   Disk: {}   Converted: {}   Errors: {}',
                   '\nИз памяти: {}   С диска: {}   Преобразовано: {}   Ошибок: {}').format(*counts),flush=True)
        return
    if event == 'running':
        total, cached, errors = counts
        if total == 0:
            print(text('DOOM started.', 'DOOM запущен.'), flush=True)
        else:
            fmt = text('Shaders processed: {}   Cache hits: {}   Errors: {}',
                       'Обработано шейдеров: {}   Из кэша: {}   Ошибок: {}')
            print('\r' + fmt.format(total, cached, errors), end='', flush=True)
        return
    print(('\n' if event == 'restoring' else '') + MESSAGES[event], flush=True)


def confirm_build(game, fingerprint):
    if not sys.stdin.isatty():
        return False
    print(text('Unknown build. Only continue if you trust this installation.',
               'Неизвестная сборка. Продолжайте, только если доверяете этой установке.'))
    print(game/installations.EXE)
    try:
        return input(text('Launch this build? [y/N] ', 'Запустить эту сборку? [д/Н] ')).strip().lower() in ('y','yes','д','да')
    except EOFError:
        return False


def choose_folder():
    path=installations.browse(text('Select the folder with DOOMTheDarkAges.exe',
                                   'Выберите папку с DOOMTheDarkAges.exe'))
    if path is None:
        return None
    client,game=installations.selection(path)
    if not game:
        raise RuntimeError('Select the DOOM folder containing DOOMTheDarkAges.exe and base.')
    if not client:
        installations.validate_direct(game)
    return client,game


def menu_key(check):
    if check and check.is_alive():
        # Keep console output on the main thread. A keystroke takes priority
        # over the network, even while the update request is still in flight.
        print('> ',end='',flush=True)
        while check.is_alive() and not msvcrt.kbhit():
            check.join(0.04)
        if not check.tag or msvcrt.kbhit():
            return input('').strip().lower() or '1'
        print('\r',end='')  # Replace the still-empty prompt with the notice.
    if check and check.tag:
        print(text('Update {} available. Press U to open the release page.',
                   'Доступна версия {}. Нажмите U, чтобы открыть страницу релиза.').format(check.tag[1:]),flush=True)
    return input('> ').strip().lower() or '1'


def menu(args,check=None):
    try:
        client,game=pascal.locate()
    except (RuntimeError,OSError) as exc:
        print(ERRORS.get(str(exc),str(exc)) if RU else exc)
        client,game=None,None
    if not game:
        print(text('Game not found. Select the game folder.', 'Игра не найдена. Выберите папку игры.'))
        try:
            client,game=choose_folder() or (None,None)
        except (RuntimeError,OSError) as exc:
            print(ERRORS.get(str(exc),str(exc)) if RU else exc)
    while True:
        if game:
            method='Xbox / Microsoft Store' if isinstance(client,xbox.Package) else 'Steam' if client else text('Direct','Прямой запуск')
            print(method+' | '+str(game))
        print(text("1  Standard launch (Enter)\n2  Skip intros\n3  RT Off without intros\n4  Choose game folder\n0  Exit",
                   "1  Стандартный запуск (Enter)\n2  Запуск без заставок\n3  RT Off без заставок\n4  Выбрать папку игры\n0  Выход"))
        key=menu_key(check)
        if key in ('u','г') and check and check.tag:
            page=updates.release_page(check.tag)
            try:
                os.startfile(page)
            except OSError:
                print(text('Open in a browser: ', 'Откройте в браузере: ')+page)
            continue
        if key=='0':
            return None
        if key not in ('1','2','3','4'):
            continue
        if key=='4' or not game:
            try:
                selected=choose_folder()
                if selected:
                    client,game=selected
            except (RuntimeError,OSError) as exc:
                print(ERRORS.get(str(exc),str(exc)) if RU else exc)
            continue
        args.no_intro=key in ('2','3')
        args.rt_off=key=='3'
        return client,game


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description=text(
        'Start DOOM through Steam, Xbox / Microsoft Store or directly from a game folder.',
        'Запуск DOOM через Steam, Xbox / Microsoft Store или напрямую из папки игры.'))
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--diagnose',action='store_true',
                         help=text('Check Vulkan and GPUs without Steam', 'Проверить Vulkan и видеокарты без Steam'))
    actions.add_argument('--check', action='store_true',
                         help=text('Check files only', 'Только проверить файлы'))
    actions.add_argument('--restore', action='store_true',
                         help=text('Restore files without launching', 'Восстановить файлы без запуска игры'))
    parser.add_argument('--no-intro', action='store_true',
                        help=text('Skip startup videos', 'Пропустить стартовые заставки'))
    rt=parser.add_mutually_exclusive_group()
    rt.add_argument('--rt-off',action='store_true',
                    help=text('Skip Vulkan ray tracing commands', 'Пропускать команды трассировки Vulkan'))
    rt.add_argument('--rt-baseline',action='store_true',
                        help=text('Compare with unchanged native RT shaders','Сравнить с исходными RT-шейдерами'))
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--game-dir',type=Path,metavar='PATH',
                        help=text('Select a game folder for this run','Выбрать папку игры на один запуск'))
    source.add_argument('--direct',action='store_true',help=text('Direct launch outside Steam and Xbox','Прямой запуск вне Steam и Xbox'))
    source.add_argument('--xbox',action='store_true',help=text('Use the registered Xbox / Microsoft Store game','Использовать зарегистрированную версию Xbox / Microsoft Store'))
    source.add_argument('--steam',action='store_true',help=text('Use Steam for this run','Разовый запуск через Steam'))
    actions.add_argument('--disable-updates',action='store_true',
                         help=text('Disable update checks until re-enabled','Отключить проверку обновлений'))
    actions.add_argument('--enable-updates',action='store_true',
                         help=text('Enable update checks in the menu','Включить проверку обновлений в меню'))
    parser.add_argument('--diagnostics',action='store_true',help='Collect extended performance diagnostics')
    parser.add_argument('--no-cpu-fallback',action='store_true')
    parser.add_argument('--no-polaris',action='store_true')
    parser.add_argument('--fsr-guard',action='store_true',help='Experimental FSR guard with --rt-off')
    actions.add_argument('--cpu-test',action='store_true')
    parser.add_argument('--time-reference',type=int)
    args = parser.parse_args()
    if args.cpu_test:
        if len(sys.argv)!=2:parser.error('--cpu-test must be used alone')
        return subprocess.run([str(pascal.ROOT/'cpu-test.exe')],cwd=pascal.ROOT).returncode
    if args.time_reference is not None:
        if not 1<=args.time_reference<=3600:parser.error('Reference must be between 1 and 3600 seconds')
        pascal.rtstats.reference_seconds=args.time_reference
        args.diagnostics=True
    if args.disable_updates or args.enable_updates:
        if len(sys.argv)!=2:
            parser.error('Update settings must be used alone')
        try:
            updates.set_enabled(pascal.HOME,args.enable_updates)
        except OSError as exc:
            print(exc)
            return 1
        print(text('Update checks enabled.', 'Проверка обновлений включена.') if args.enable_updates
              else text('Update checks disabled.', 'Проверка обновлений отключена.'))
        return 0
    if (args.game_dir or args.steam or args.direct or args.xbox) and (args.diagnose or args.restore):
        parser.error('Game folder options require --check or play')
    if args.rt_off and args.restore:parser.error('--rt-off cannot be used with --restore')
    if args.rt_baseline and (args.restore or args.diagnose):
        parser.error('--rt-baseline requires --check or play')
    if args.diagnose and args.no_intro:
        parser.error('--diagnose must be used alone')
    if args.restore and args.no_intro:
        parser.error('--restore must be used alone')
    action = 'diagnose' if args.diagnose else 'check' if args.check else 'restore' if args.restore else 'play'
    print('DoomPascal', pascal.gpucheck.VERSION, '| DOOM: The Dark Ages', flush=True)
    interactive=not sys.argv[1:] and sys.stdin.isatty()
    options={}
    if interactive:
        try:
            check=updates.Check(pascal.HOME,pascal.gpucheck.VERSION)
            check.start()
            selection=menu(args,check)
        except (KeyboardInterrupt, EOFError):
            return 0
        if not selection:
            return 0
        options['selection']=selection
    elif args.direct or args.steam or args.xbox:
        options['mode']='xbox' if args.xbox else 'direct' if args.direct else 'steam'
    if action=='play':
        options.update(fg_guard=args.fsr_guard,diagnostics=args.diagnostics,
                       cpu_auto=not args.no_cpu_fallback,polaris=not args.no_polaris)
        options['confirm']=confirm_build
        print(text('Keep this console open until the game exits and the original files are restored.',
                   'Не закрывайте консоль до выхода из игры и восстановления файлов.'), flush=True)
    try:
        if args.game_dir:
            options['selection']=installations.selection(args.game_dir.absolute())
        report(pascal.run(action, report, no_intro=args.no_intro, baseline=args.rt_baseline,
                          off=args.rt_off, **options))
    except (Exception, KeyboardInterrupt) as exc:
        reason = str(exc) or text('Interrupted', 'Выполнение прервано')
        message = ERRORS.get(reason, reason) if RU else reason
        if RU:
            message = message.replace('Vulkan check failed: ', 'Сбой проверки Vulkan на этапе ')
            message = message.replace('Vulkan check timed out: ', 'Истекло время проверки Vulkan на этапе ')
        if RU and isinstance(exc, pascal.launcher_config.ConfigError):
            message = 'launcher.cfg: ' + exc.ru
        command = 'DoomPascal.exe'
        print('\n' + message.replace('DoomPascal.exe', command), flush=True)
        if pascal.STATE.exists():
            print(text(f'After closing the game, run {command} --restore.',
                       f'После закрытия игры выполните {command} --restore.'))
        if action == 'play' and sys.stdin.isatty():
            try:
                input(text('Press Enter to close.', 'Нажмите Enter для выхода.'))
            except (EOFError, KeyboardInterrupt):
                pass
        return 1
    if action == 'play' and sys.stdout.isatty():
        time.sleep(3)
    return 0


if __name__ == '__main__':
    if len(sys.argv)==1:
        import desktop
        desktop.start(sys.modules[__name__])
    else:
        if sys.argv[1:]==['--console']:sys.argv.pop()
        raise SystemExit(main())
