"""DoomPascal 0.4.0 console launcher for Windows."""
import argparse
import ctypes
import sys
import time

import pascal

RU = (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023) == 25


def text(en, ru):
    return ru if RU else en


MESSAGES = {
    'cancelled': text('Launch cancelled.', 'Запуск отменён.'),
    'candidate': text('GPU meets the initial requirements. Gameplay is unverified.',
                      'Карта прошла предварительную проверку. Совместимость в игре требует теста.'),
    'probing': text('Checking Vulkan and GPUs...', 'Проверка Vulkan и видеокарт...'),
    'checking': text('Checking Steam and game files...', 'Проверка Steam и файлов игры...'),
    'waiting': text('Waiting for Steam to start DOOM...', 'Ожидание запуска DOOM через Steam...'),
    'restoring': text('Restoring original files...', 'Восстановление исходных файлов...'),
    'restored': text('Original files restored and verified.', 'Исходные файлы восстановлены и проверены.'),
    'clean': text('No recovery needed.', 'Восстановление не требуется.'),
    'compatible': text('File checks passed.', 'Файлы прошли проверку.'),
}

ERRORS = {
    'RT Off requires a compatible GPU with Vulkan 1.3.': 'Для RT Off нужна совместимая видеокарта с Vulkan 1.3.',
    'Start Steam first.': 'Сначала запустите Steam.',
    'Another launcher is running.': 'Другой экземпляр лаунчера уже запущен.',
    'Close DOOM and the game launcher first.': 'Сначала закройте DOOM и лаунчер игры.',
    'Close the game first and run DoomPascal.exe --restore.': 'Закройте игру и выполните DoomPascal.exe --restore.',
    'Unverified Vulkan loader version.': 'Версия загрузчика Vulkan не прошла проверку.',
    'RT baseline requires a native Ray Query GPU.': 'Для сравнения нужна видеокарта с поддержкой Ray Query.',
    'No eligible GPU found.': 'Подходящая видеокарта не найдена. Причина указана в строке status.',
    'Missing Vulkan loader exports.': 'В системном загрузчике Vulkan нет необходимых функций.',
    'Vulkan GPU check failed.': 'Не удалось проверить видеокарту через Vulkan.',
    'Restore the previous session first.': 'Сначала выполните DoomPascal.exe --restore.',
    'Steam installation of DOOM The Dark Ages not found.': 'Не удалось найти игру в Steam.',
    'Steam did not start the game within 3 minutes.': 'Steam не запустил игру за 3 минуты.',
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


def choose_rt():
    print(text("Ray tracing mode for this launch\n1  RT Performance (Enter)\n2  RT Off (experimental)\n0  Exit",
               "Режим трассировки для этого запуска\n1  RT Performance (Enter)\n2  RT Off (экспериментальный)\n0  Выход"))
    try:
        while True:
            key=input('> ').strip() or '1'
            if key=='0':return None
            if key in ('1','2'):return key=='2'
            print(text('Enter 1, 2 or 0.', 'Введите 1, 2 или 0.'))
    except (EOFError,KeyboardInterrupt):
        return None


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description=text(
        'Start DOOM through Steam. Checks and recovery are automatic.',
        'Запуск DOOM через Steam с автоматической проверкой и восстановлением.'))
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
    args = parser.parse_args()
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
    if interactive:
        print(text("1  Standard launch (Enter)\n2  Skip intros\n0  Exit",
                   "1  Обычный запуск (Enter)\n2  Запуск без заставок\n0  Выход"))
        try:
            while True:
                key = input('> ').strip() or '1'
                if key == '0':
                    return 0
                if key in ('1', '2'):
                    args.no_intro = key == '2'
                    break
                print(text('Enter 1, 2 or 0.', 'Введите 1, 2 или 0.'))
        except (KeyboardInterrupt, EOFError):
            return 0
    if action == 'play':
        print(text('Keep this console open until the game exits and the original files are restored.',
                   'Не закрывайте консоль до выхода из игры и восстановления файлов.'), flush=True)
    try:
        report(pascal.run(action, report, no_intro=args.no_intro, baseline=args.rt_baseline,
                          off=args.rt_off,choose=choose_rt if interactive else None))
    except (Exception, KeyboardInterrupt) as exc:
        reason = str(exc) or text('Interrupted', 'Выполнение прервано')
        message = ERRORS.get(reason, reason) if RU else reason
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
    raise SystemExit(main())
