**English** · [Русский](README.ru.md)

# DOOM: The Dark Ages on a GTX 1080 Ti

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti.

An earlier gameplay test showed **around 64 FPS at 1080p on the lowest settings** (Handheld PC preset). The screenshot shows 1920×1080 with TAA, resolution scaling off and frame generation off.

![GTX 1080 Ti gameplay at 1920×1080 with the counter showing 64 FPS](evidence/gameplay.png)

[Gameplay recording · 1080p60, 404 MB](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/releases/download/v0.1.0-alpha.1/DoomPascal-1080Ti-Gameplay.mp4) · [Public releases](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/releases)

## What's new in 0.3.0

You can now skip startup videos. On subsequent launches the mod verifies cached shaders and preloads them into memory (up to 192 MiB). It can reuse the 0.2.0 cache. If preloading is unavailable, the mod falls back to the disk cache.

## Install and play · 0.3.0

1. Install DOOM: The Dark Ages through Steam. Close the game and its launcher. Back up your saves.
2. Use **DoomPascal-0.3.0.zip**. No Python installation is required.
3. Extract the entire archive into a new folder outside the game directory. No manual DLL copying is required.
4. Start Steam normally, without administrator privileges. Double-click **DoomPascal.exe**, enter a mode number and press Enter. It finds the game, checks the files, backs up the files it will change and starts DOOM through Steam.
5. Leave the console open while playing. The first launch can take several minutes. The console shows the number of shaders processed, cache hits and errors.
6. Exit the game normally. Wait for the console to confirm that the original files were restored. Open **DoomPascal.exe** each time.

### Launch modes

| Key | Action |
|---|---|
| 1 or Enter | Standard launch |
| 2 | Skip startup videos |
| 0 | Exit |

Both modes use the same shaders. Where Vulkan FIFO is available, your display refresh rate may limit FPS.

**Flickering** may occur in menus and when looking at the sky on some levels. If you notice it, try setting a **75 FPS** cap in the game's NVIDIA Control Panel profile. In our GTX 1080 Ti tests, flickering disappeared at that frame rate.

### Checks, recovery and removal

Open PowerShell in the folder containing `DoomPascal.exe`.

| Command | Purpose |
|---|---|
| `.\DoomPascal.exe --no-intro` | Skip the mod menu and the game's startup videos. |
| `.\DoomPascal.exe --check` | Verify game files and the Vulkan loader without launching the game. |
| `.\DoomPascal.exe --restore` | Restore files after an interruption. Close DOOM and its launcher first. |

If a check fails, compare your game and driver versions with the test system below. The launcher preserves unrecognized files. To uninstall, confirm that recovery has finished, then delete the extracted folder. You can also remove `%LOCALAPPDATA%\DoomPascalAlpha1`, which holds local shader data and recovery backups.

## What was tested

| Component | Test system |
|---|---|
| GPU | NVIDIA GeForce GTX 1080 Ti, GP102, PCI 10de:1b06 |
| CPU | AMD Ryzen 5 5600 |
| System | Windows 10 x64 build 19045, NVIDIA 582.78 |
| Game | Steam AppID 3017860, build 27066359 |
| Display setting | [1920 × 1080 fullscreen](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/evidence/settings.jpg), Handheld PC preset, TAA, resolution scaling and frame generation off during the gameplay test |
| Research live DLL SHA-256 | 67D04599387529CBC47887CA52F1B261C2F66816301A83375DA7B75744BD81ED |

The first two [Vulkan traces](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/evidence/pipeline-metrics.json), summarized with [metrics.py](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/metrics.py), show the same counts in both runs. Each had 349 cached replacements, 37 live replacements, 1,085 successful shader module calls, 1,146 graphics and 424 compute pipeline calls. The deferred RT operation finished successfully. The hooks recorded no swapchain or presentation events. The screenshots establish visible output. Pipeline counts cannot measure FPS.

Allow several minutes for the first start and reserve space for local shader data (about 440 MB in this test). Version 0.3.0 uses a separate queue and removes its temporary files after the game closes.

## How it works

The local [Vulkan proxy](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/src/proxy.cpp) adjusts selected feature reports for the launcher and engine. The [translator](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/translate.py) processes unsupported SPIR-V modules on the same PC. [FP16 promotion](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/promote.py) widens supported arithmetic to FP32 with layout checks. [Inline ray queries](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/batch.py) are approximated as misses. The separate RT pipeline remains active. This approximation can break shadows, reflections and visibility. Passing spirv-val does not guarantee correct rendering.

## Before experimenting

The [portable alpha](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/ALPHA.md) uses a separate proxy with no embedded game modules. It discovers Steam libraries and translates shaders locally on first use. It checks both executables, launcher configuration and Vulkan loader against the tested versions. Unknown files will stop setup. Back up saves before testing. The entire alpha is experimental.

For a developer build use a separate checkout with the Vulkan headers and SPIRV-Tools builds in [BUILD-RU.md](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/BUILD-RU.md), Python 3.13, PyInstaller 6.16.0, pefile and MinGW x64 including strip. Place a local copy of your verified system Vulkan loader at `originals/vulkan-1_real.dll` for build-time export checks. From the repository root run `python tools/package_alpha.py`. Only the loader digest goes into the package. Run `python tests/portable.py PATH_TO_PRIVATE_RESEARCH_WORKSPACE` to check the installer on temporary copies and compare a cold and cached conversion against a reference sample.

The earlier research scripts are machine-specific. Never distribute their live or replay binaries, which embed game data. Never distribute game executables, shaders, caches or crash dumps.

For independent reports include GPU, driver, game build, last visible screen and exit code. Please omit personal details and game files. This project makes no priority claim and is unaffiliated with id Software, Bethesda and NVIDIA.

## Inspiration and credits

I used **GPT Astra 6.3** throughout this project, from researching Vulkan compatibility and writing the code to working through crash logs, testing and documenting the results.

Special thanks to [jase212007](https://github.com/jase212007) for [Thanos Wrapper](https://github.com/jase212007/Thanos_wrapper). Your work on *Indiana Jones and the Great Circle* on the GTX 1050 Ti helped me understand how to intercept Vulkan calls and report GPU features to the engine. I used that knowledge to build a separate Vulkan proxy and SPIR-V translator for DOOM.
