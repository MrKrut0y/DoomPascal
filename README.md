# DOOM The Dark Ages on GTX 1080 Ti

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti. Both tests came back positive.

**Gameplay reached on Windows with the research build.** The tester loaded a campaign level at 1920×1080 output on Low. One screenshot shows 57 FPS and 17.3 ms. Internal render resolution, average FPS and lows are unknown. The tester reports flickering in menus and cutscenes. Steam recorded an access violation (0xC0000005) after 23 min 36 s. The cause is unknown.

> Кто-то запустил DOOM на тесте на беременность. Я запустил DOOM: The Dark Ages на GTX 1080 Ti. Оба теста положительные.

**Русский** — на GTX 1080 Ti загружен уровень кампании. На одном кадре при выводе Full HD и низком пресете видно 57 FPS. Есть мерцание в меню и роликах, зафиксирован аварийный выход. [Переносимая альфа](ALPHA.md) · [Как тестировать и записать видео](TESTING-RU.md) · [Исследовательская сборка](BUILD-RU.md).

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

The first two [Vulkan traces summarized](evidence/pipeline-metrics.json) with [metrics.py](tools/metrics.py) show the same counts in both runs. Each had 349 cached replacements, 37 live replacements, 1,085 successful shader module calls, 1,146 graphics and 424 compute pipeline calls. The deferred RT operation finished successfully. The hooks recorded no swapchain or presentation events. The screenshots establish visible output. Pipeline counts cannot measure FPS.

The research gameplay run (10136) recorded no rejected shaders but ended abnormally. The [portable alpha menu test](evidence/alpha-menu.jpg) (21784) started with an empty cache. All 386 live outputs matched the SHA-256 digests of previously checked conversions. Steam reported exit 0 and the original DLLs and launcher configuration were verified after restoration. Gameplay with this package remains untested. Allow several minutes for the first start and reserve space for local shader data (about 440 MB in this test). Queue files accumulate across launches in this alpha.

## How it works

The local [Vulkan proxy](src/proxy.cpp) adjusts selected feature reports for the launcher and engine. The [translator](tools/translate.py) processes unsupported SPIR-V modules on the same PC. [FP16 promotion](tools/promote.py) widens supported arithmetic to FP32 with layout checks. [Inline ray queries](tools/batch.py) are approximated as misses. The separate RT pipeline remains active. This approximation can break shadows, reflections and visibility. Passing spirv-val does not guarantee correct rendering.

## Before experimenting

The [portable alpha](ALPHA.md) uses a separate proxy with no embedded game modules. It discovers Steam libraries and translates shaders locally on first use. It checks both executables, launcher configuration and Vulkan loader against the tested versions. Unknown files will stop setup. Back up saves before testing. The entire alpha is experimental.

For a developer build use a separate checkout with the Vulkan headers and SPIRV-Tools builds in [BUILD-RU.md](BUILD-RU.md), Python 3.13, PyInstaller 6.16.0, pefile and MinGW x64 including strip. Place a local copy of your verified system Vulkan loader at `originals/vulkan-1_real.dll` for build-time export checks. From the repository root run `python tools/package_alpha.py`. Only the loader digest goes into the package. Run `python tests/portable.py PATH_TO_PRIVATE_RESEARCH_WORKSPACE` to check the installer on temporary copies and compare a cold and cached conversion against a reference sample.

The earlier research scripts are machine-specific. Never distribute their live or replay binaries, which embed game data. Never distribute game executables, shaders, caches or crash dumps.

The research test used an existing [Thanos wrapper](https://github.com/jase212007/Thanos_wrapper) installation as its rollback state. The live test substituted this project's proxy. Never overwrite System32, remove hash checks or test on a valued save. Unsupported modules can cause an intentional exit with code 73. Only the research worker times out after inactivity.

For independent reports include GPU, driver, game build, last visible screen and exit code. Please omit personal details and game files. This project makes no priority claim and is unaffiliated with id Software, Bethesda and NVIDIA.
