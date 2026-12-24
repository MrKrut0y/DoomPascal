# DOOM The Dark Ages on GTX 1080 Ti

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti. Both tests came back positive.

**Main menu and graphics settings confirmed on Windows.** This experimental Vulkan compatibility project reached the menu twice on one Pascal machine. The second run was visually verified and exited normally after 5 min 27 s. Campaign loading, in-game lighting, performance and long-term stability remain untested.

> Кто-то запустил DOOM на тесте на беременность. Я запустил DOOM: The Dark Ages на GTX 1080 Ti. Оба теста положительные.

**Русский** — на GTX 1080 Ti подтверждены главное меню и настройки изображения. Два запуска на одном ПК, оба завершились штатно. Кампанию не проверяли. Опубликованы исходники для исследования. Для сборки нужны собственные локальные данные. [Инструкция и ограничения](BUILD-RU.md).

![Main menu, left portion of the game window](evidence/menu-proof.jpg)

## Inspiration and credits

I used **GPT Astra 6.3** throughout this project, from researching Vulkan compatibility and writing the code to working through crash logs, testing and documenting the results.

Special thanks to [jase212007](https://github.com/jase212007) for [Thanos Wrapper](https://github.com/jase212007/Thanos_wrapper). Seeing *Indiana Jones and the Great Circle* get a shot on a GTX 1050 Ti made me wonder what my 1080 Ti could do. I studied how Thanos intercepts Vulkan calls and reports GPU features. That gave me a starting point for a separate DOOM proxy and SPIR-V translator.

## What was tested

| Component | Test system |
|---|---|
| GPU | NVIDIA GeForce GTX 1080 Ti, GP102, PCI 10de:1b06 |
| System | Windows 10 x64 build 19045, NVIDIA 582.78 |
| Game | Steam AppID 3017860, build 27066359 |
| Display setting | [1920 × 1080 fullscreen](evidence/settings.jpg), dynamic scaling available |
| Local live DLL SHA-256 | 67D04599387529CBC47887CA52F1B261C2F66816301A83375DA7B75744BD81ED |

On 24 December 2026, Steam tracked the first game process (20244) for 234 seconds and the repeat (4024) for 327 seconds. Both returned exit code 0. The first menu observation was reported by the tester. The screenshots came from the repeat. The menu image omits the account name.

[Two Vulkan traces summarized](evidence/pipeline-metrics.json) with [metrics.py](tools/metrics.py) show the same counts in both runs. Each had 349 cached replacements, 37 live replacements, 1,085 successful shader module calls, 1,146 graphics and 424 compute pipeline calls. The deferred RT operation finished successfully. The hooks recorded no swapchain or presentation events. The screenshots establish visible output. Pipeline counts cannot measure FPS.

## How it works

The local [Vulkan proxy](src/proxy.cpp) adjusts selected feature reports for the launcher and engine. The [translator](tools/translate.py) processes unsupported SPIR-V modules on the same PC. [FP16 promotion](tools/promote.py) widens supported arithmetic to FP32 with layout checks. [Inline ray queries](tools/batch.py) are approximated as misses. The separate RT pipeline remains active. This approximation can break shadows, reflections and visibility. Passing spirv-val does not guarantee correct rendering.

## Before experimenting

This is a source snapshot, with machine-specific scripts and no installer. A fresh clone cannot run the game by itself. Use your own Steam install and locally generated shader data. No game executables, shaders, caches, third-party wrappers, crash dumps or compiled DLLs are distributed. The local replay and live binaries embed game data. Keep them private.

The test used an existing [Thanos wrapper](https://github.com/jase212007/Thanos_wrapper) installation as its rollback state. The live test substituted this project's proxy. Never overwrite System32, remove hash checks or test on a valued save. Unsupported modules can cause an intentional exit with code 73. The translator times out after inactivity.

For independent reports include GPU, driver, game build, last visible screen and exit code. Please omit personal details and game files. This project makes no priority claim and is unaffiliated with id Software, Bethesda and NVIDIA.
