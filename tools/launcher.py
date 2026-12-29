"""DoomPascal 0.6.0 console launcher for Windows."""
import argparse
import ctypes
import os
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
    'restored': text('Original files restored and verified.', 'Исходные файлы восстановлены и проверены.'),
    'clean': text('No recovery needed.', 'Восстановление не требуется.'),
    'unverified': text('Structure checked. Compatibility with this build is unknown.', 'Структура папки проверена. Совместимость с этой сборкой неизвестна.'),
    'compatible': text('File checks passed.', 'Файлы прошли проверку.'),
}

ERRORS = {
    'This lab requires a compatible Radeon RX 5000.':'Для этой сборки нужна совместимая видеокарта Radeon RX 5000.',
    xbox.MISSING: 'Не найдена соответствующая установка Xbox / Microsoft Store. Войдите в приложение Xbox и проверьте установку DOOM.',
    xbox.CONTENT_MISSING: 'DOOM зарегистрирован, но подтвердить папку игры не удалось. Выберите папку Content (пункт 5) или проверьте установку в Xbox.',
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


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False,description='RX 5000 AMD Lab 3 | Windows x64 | RT Off')
    actions=parser.add_mutually_exclusive_group()
    for flag in ('diagnose','restore','check'):
        actions.add_argument('--'+flag,action='store_true')
    source=parser.add_mutually_exclusive_group()
    for flag in ('steam','direct','xbox'):
        source.add_argument('--'+flag,action='store_true')
    source.add_argument('--game-dir',type=Path)
    parser.add_argument('--mode',choices=(1,2,3,4),type=int)
    args=parser.parse_args()
    action='diagnose' if args.diagnose else 'restore' if args.restore else 'check' if args.check else 'play'
    print('DoomPascal | RX 5000 AMD Lab 3 | 0.6.0 | RT Off',flush=True)
    if action in ('restore','diagnose') and (args.game_dir or args.direct or args.steam or args.xbox):
        parser.error('Choose a game only for play or --check.')
    options={}
    try:
        if args.game_dir:
            options['selection']=installations.selection(args.game_dir.absolute())
        elif args.direct or args.steam or args.xbox:
            options['mode']='direct' if args.direct else 'xbox' if args.xbox else 'steam'
        if action=='play':
            if not options:
                try:client,game=pascal.locate()
                except (RuntimeError,OSError) as e:
                    print(ERRORS.get(str(e),str(e)) if RU else e)
                    client,game=None,None
                options['selection']=(client,game)
            while True:
                if 'selection' in options:
                    client,game=options['selection']
                    if game:
                        method='Xbox' if isinstance(client,xbox.Package) else 'Steam' if client else text('Direct','Прямой запуск')
                        print(method+' | '+str(game))
                if args.mode is None:
                    print(text('1  Request no optimization for startup pipelines (Enter)\n2  Discard fragments from eight shader pairs (menu only)\n3  Control / parallel\n4  Control / serial\n5  Choose game folder\n0  Exit',
                               '1  Запросить отключение оптимизации конвейеров при запуске (Enter)\n2  Пропустить отрисовку фрагментов восьми пар шейдеров (только меню)\n3  Контроль / параллельно\n4  Контроль / по очереди\n5  Выбрать папку игры\n0  Выход'))
                    try:key=input('> ').strip() or '1'
                    except (EOFError,KeyboardInterrupt):return 0
                    if key=='0':return 0
                    if key=='5':
                        folder=choose_folder()
                        if folder:options={'selection':folder}
                        continue
                    if key not in ('1','2','3','4'):continue
                    number=int(key)
                else:number=args.mode
                if 'selection' in options and not options['selection'][1]:
                    if args.mode is not None:raise RuntimeError('Game not found. Choose the game folder or use --game-dir.')
                    folder=choose_folder()
                    if not folder:continue
                    options['selection']=folder
                options['lab_mode']=number
                print('AMD Lab 3 | #'+str(number)+' | '+'FP16'+' | '+
                      (text('parallel','параллельно') if number<4 else text('serial','по очереди')))
                if number==2:
                    print(text('Some objects may disappear. Stop at the menu.',
                               'Часть объектов может исчезнуть. Завершите тест в меню.'))
                break
            print(text('Leave this window open until the original files are restored.',
                       'Оставьте консоль открытой до восстановления файлов игры.'),flush=True)
            options['confirm']=confirm_build
        report(pascal.run(action,report,no_intro=True,off=True,**options))
    except (Exception, KeyboardInterrupt) as exc:
        reason = str(exc) or text('Interrupted', 'Выполнение прервано')
        message = ERRORS.get(reason, reason) if RU else reason
        if RU:
            message = message.replace('Vulkan check failed: ', 'Сбой проверки Vulkan на этапе ')
            message = message.replace('Vulkan check timed out: ', 'Истекло время проверки Vulkan на этапе ')
        if RU and isinstance(exc, pascal.launcher_config.ConfigError):
            message = 'launcher.cfg: ' + exc.ru
        command = 'DoomPascal-RX5000.exe'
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
    raise SystemExit(main())
