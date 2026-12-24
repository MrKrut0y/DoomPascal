"""DoomPascal 0.2.0 console launcher for Windows."""
import argparse
import ctypes
import sys
import time

import pascal

RU = (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023) == 25


def text(en, ru):
    return ru if RU else en


MESSAGES = {
    'checking': text('Checking Steam and game files...', 'Проверка Steam и файлов игры...'),
    'waiting': text('Waiting for Steam to start DOOM...', 'Ожидание запуска DOOM через Steam...'),
    'restoring': text('Restoring original files...', 'Восстановление исходных файлов...'),
    'restored': text('Original files restored and verified.', 'Исходные файлы восстановлены и проверены.'),
    'clean': text('No recovery needed.', 'Восстановление не требуется.'),
    'compatible': text('File checks passed.', 'Файлы прошли проверку.'),
}

ERRORS = {
    'Start Steam first.': 'Сначала запустите Steam.',
    'Another launcher is running.': 'Другой экземпляр лаунчера уже запущен.',
    'Close DOOM and the game launcher first.': 'Сначала закройте DOOM и лаунчер игры.',
    'Close the game first and run DoomPascal.exe --restore.': 'Закройте игру и выполните DoomPascal.exe --restore.',
    'Unverified Vulkan loader version.': 'Версия загрузчика Vulkan не прошла проверку.',
    'Restore the previous session first.': 'Сначала выполните DoomPascal.exe --restore.',
    'Steam installation of DOOM The Dark Ages not found.': 'Не удалось найти игру в Steam.',
    'Steam did not start the game within 3 minutes.': 'Steam не запустил игру за 3 минуты.',
}


def report(event, *counts):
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


def main():
    parser = argparse.ArgumentParser(description=text(
        'Start DOOM through Steam. Checks and recovery are automatic.',
        'Запуск DOOM через Steam с автоматической проверкой и восстановлением.'))
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--check', action='store_true',
                         help=text('Check files only', 'Только проверить файлы'))
    actions.add_argument('--restore', action='store_true',
                         help=text('Restore files without launching', 'Восстановить файлы без запуска игры'))
    args = parser.parse_args()
    action = 'check' if args.check else 'restore' if args.restore else 'play'
    print('DoomPascal 0.2.0  |  DOOM: The Dark Ages', flush=True)
    if action == 'play':
        print(text('Keep this console open until the game exits.',
                   'Не закрывайте консоль до выхода из игры.'), flush=True)
    try:
        report(pascal.run(action, report))
    except (Exception, KeyboardInterrupt) as exc:
        reason = str(exc) or text('Interrupted', 'Выполнение прервано')
        print('\n' + (ERRORS.get(reason, reason) if RU else reason), flush=True)
        if pascal.STATE.exists():
            print(text('After closing the game, run DoomPascal.exe --restore.',
                       'После закрытия игры выполните DoomPascal.exe --restore.'))
        if not sys.argv[1:] and sys.stdin.isatty():
            try:
                input(text('Press Enter to close.', 'Нажмите Enter для выхода.'))
            except (EOFError, KeyboardInterrupt):
                pass
        return 1
    if not sys.argv[1:] and sys.stdout.isatty():
        time.sleep(3)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
