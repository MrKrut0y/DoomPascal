# CPU Preview 3 · Windows x64

This test build targets crackling or distorted audio reported in [#20](https://github.com/MrKrut0y/DoomPascal/issues/20), [#33](https://github.com/MrKrut0y/DoomPascal/issues/33) and [#35](https://github.com/MrKrut0y/DoomPascal/issues/35). The cause is still under investigation. This build leaves Windows sound settings and thread priorities alone. CPUs with AVX2 keep using the normal hardware path.

## Test in the game

1. Extract the archive into its own folder. Open **DoomPascal.exe** and check for **CPU Preview 3** in the title.
2. Click **Run CPU test**. Expect **13/13 PASS**. This includes a silent numerical test of four decaying signals, including very small values. It cannot check actual playback.
3. Start with low volume. On processors with AVX but no AVX2, leave **CPU fallback · Auto** enabled. Use the same launch mode and settings as before. Listen to menu sounds, speech in a cutscene and a short fight. Stop if the sound becomes uncomfortable.
4. Exit the game and click **Save report**. Attach the ZIP to your issue if you want to share it. Mention where the sound changed and roughly when it started. No audio is recorded.

## Проверка в игре

1. Распакуйте архив в отдельную папку. Откройте **DoomPascal.exe** и проверьте, что в заголовке указано **CPU Preview 3**.
2. Нажмите **Проверить CPU**. Ожидаемый результат — **13/13 PASS**. Тест проверяет вычисления на затухающем сигнале без воспроизведения звука.
3. Начните с низкой громкости. На процессоре с AVX без AVX2 оставьте **Эмуляция CPU · Авто** включённой. Сохраните прежний режим запуска и настройки. Сравните звуки меню, речь в кат-сцене и короткий бой. При резком громком звуке остановите тест.
4. После выхода из игры нажмите **Сохранить отчёт**. Если хотите поделиться результатом, прикрепите ZIP к своему обсуждению и укажите, где и примерно когда появился треск. Программа не записывает звук.

## What changed

The emulator can load 16-byte vectors directly from the active stack or a page already read successfully in the same instruction chain. Each direct load has a Windows exception handler. Cross-page loads keep the checked path. No operand values or page hints survive the chain.

In the report ZIP, `cpu.json` includes `sampled_threads`. The table covers at most 32 thread slots. Counts reflect sampled handler calls, roughly one in 64. `fast_reads` and `checked_reads` refer to FMA chains, including intervening loads. `peak_us` measures sampled handler time, excluding Windows exception dispatch. `audio_name_match` only indicates that the thread description contained an audio keyword. Unnamed threads can also process sound. Thread names and IDs stay out of the report.
