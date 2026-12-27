**English** · [Русский](README.ru.md)

# DOOM: The Dark Ages on a GTX 1080 Ti

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti.

The GTX 1080 Ti delivers **around 66 FPS** at Full HD (1920×1080) on the lowest settings with the Handheld PC preset, TAA, resolution scaling off and frame generation off.

![GTX 1080 Ti gameplay at 1920×1080 with the counter showing 64 FPS](evidence/gameplay.png)

[Gameplay recording · 1080p60, 404 MB](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/releases/download/v0.1.0-alpha.1/DoomPascal-1080Ti-Gameplay.mp4) · [Public releases](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/releases)

## Windows · GPU checks

**DoomPascal 0.4.0 is a pre-release.** Gameplay has been verified on the GTX 1080 Ti. Support for other GPUs and Proton is experimental. [Linux instructions](#linux).

1. Both launch options check your GPU and Vulkan automatically. On compatible RTX and Radeon GPUs you can choose the ray tracing mode.
2. To run diagnostics alone, open PowerShell in the extracted folder and run `.\DoomPascal.exe --diagnose`. This works without Steam or the game. If you see `preflight=candidate`, you can try launching the game. On multi-GPU systems, select the eligible graphics adapter for the game in Windows graphics settings.
3. If you see `preflight=blocked`, check the `status` and `loader_*` lines. Find the report at `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\gpu-check-040.txt`.
4. To report your results, attach that file and include the game build, last visible screen and exact error. If gameplay works, include resolution, settings and FPS. Nothing is uploaded automatically.

### Automatic profile selection

- **Pascal** (`pascal`) runs on the GTX 1080 Ti and other discrete NVIDIA GPUs with a ray tracing pipeline but no Ray Query. It keeps the main pipeline, treats inline queries as misses and promotes FP16 to FP32.
- **RT Performance** (`native_rt`) — GeForce RTX and Radeon cards with Ray Query and FP16 support can run the game with ray tracing enabled. This profile simplifies some ray queries, which may affect lighting, shadows and reflections.
- **RT Off** skips Vulkan ray dispatches and acceleration structure builds and treats inline ray queries as misses. It runs automatically (`rt_off`) on eligible discrete NVIDIA and AMD GPUs without a ray tracing pipeline or Ray Query, including some RX 580, Vega and RX 5000 cards. You can select it manually on compatible RTX and Radeon GPUs (`rt_off_native`). It requires Vulkan 1.3, buffer device address and swapchain support. Lighting errors, black screens and crashes are possible.

If several adapters qualify, the launcher prioritizes RT Performance, then Pascal, then RT Off. Windows keeps its GPU preference. Check the `profile` line in the report. RT Off uses a separate cache and session report, `last-session-off.json`.

## Windows · Install and play

1. Install DOOM: The Dark Ages through Steam. Close the game and its launcher. Back up your saves.
2. Use [**DoomPascal-0.4.0.zip**](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/releases/download/v0.4.0/DoomPascal-0.4.0.zip).
3. Extract the entire archive into a new folder outside the game directory. No manual DLL copying is required.
4. Start Steam normally, without administrator privileges. Double-click **DoomPascal.exe**, enter a mode number and press Enter. It finds the game, checks the files, backs up the files it will change and starts DOOM through Steam.
5. Leave the console open while playing. The first launch can take several minutes.
6. Exit the game normally. Wait for the console to confirm that the original files were restored. Open **DoomPascal.exe** each time.

### Launch modes

| Key | Action |
|---|---|
| 1 or Enter | Standard launch |
| 2 | Skip startup videos |
| 0 | Exit |

**On GeForce RTX and Radeon GPUs with Ray Query, FP16 and Vulkan 1.3**, a second menu appears after the intro selection. Press **1 or Enter** for RT Performance, **2** for RT Off or **0** to exit. The choice applies to this launch only. Other cards keep automatic selection.

**Flickering** may occur in menus and when looking at the sky on some levels. If you notice it, try setting a **75 FPS** cap in the game's NVIDIA Control Panel profile. In our GTX 1080 Ti tests, flickering disappeared at that frame rate.

### Checks, recovery and removal

Open PowerShell in the folder containing `DoomPascal.exe`.

| Command | Purpose |
|---|---|
| `.\DoomPascal.exe --no-intro` | Skip the mod menu and the game's startup videos. |
| `.\DoomPascal.exe --rt-off` | Select RT Off directly. Add `--no-intro` to skip startup videos. |
| `.\DoomPascal.exe --diagnose` | Check GPUs and the Vulkan loader. |
| `.\DoomPascal.exe --check` | Verify game files and the Vulkan loader without launching the game. |
| `.\DoomPascal.exe --restore` | Restore files after an interruption. Close DOOM and its launcher first. |

If a check fails, compare your game and driver versions with the test system below. The launcher preserves unrecognized files. To uninstall, confirm that recovery has finished, then delete the extracted folder. You can also remove `%LOCALAPPDATA%\DoomPascalAlpha1`, which holds local shader data and recovery backups.

## Linux

**Steam and Proton on x86-64 Linux.** Extract the entire `DoomPascal` folder into your home directory. You need Python 3, 64-bit Vulkan and a GPU driver. Pascal and RT Off also require the `spirv-tools` package with SPIR-V 1.6 support. Back up your saves and enable Proton for the game in Steam. Leave the Windows EXE unused.

The launcher checks driver features and selects the first eligible profile.

| Profile | Requirements and behavior |
|---|---|
| `native_rt` · RT Performance | Run with ray tracing enabled on GeForce RTX and Radeon cards that support Ray Query and FP16. |
| `pascal` | Discrete NVIDIA GPUs with a ray tracing pipeline but no Ray Query, including the GTX 1080 Ti. |
| `rt_off` | Discrete NVIDIA and AMD GPUs without a ray tracing pipeline or Ray Query. Vulkan requirements are the same as on Windows. |
| `rt_off_native` | Optional RT Off on compatible RTX and Radeon GPUs with Vulkan 1.3, Ray Query and FP16. |
| `linux_radv` | Selected RX 580, Vega and RX 5000 cards on Mesa RADV can fall back to [Mesa software ray tracing](https://docs.mesa3d.org/drivers/radv.html) if RT Off is unavailable or fails preflight. |

1. Check the driver without starting the game by running `python3 "$HOME/DoomPascal/linux/doompascal.py" --diagnose` in a terminal. Look for `profile=...`.
2. Save your previous Steam launch options. Open DOOM's Properties and enter this single line in Launch Options.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" -- %command%
```

Compatible RTX and Radeon cards default to RT Performance. To select RT Off, replace the Steam launch options with the following line.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" --rt-off -- %command%
```

To skip intros, insert `--no-intro` before `--`. Restore your previous options to disable the mod.

The script sets per-launch variables only. The Pascal and RT Off caches live under `$XDG_CACHE_HOME/doompascal` or `~/.cache/doompascal`. Allow time for shader translation on first launch. Steam must see the mod folder, driver and system tools. Check this especially on Flatpak. On multi-GPU systems use the same adapter in Steam and the terminal.

**Synthetic pipeline compilation was checked on virtual Mesa adapters and software Vulkan. Gameplay under Proton remains unverified.** The game launcher still checks drivers. For reports include the GPU, driver and Proton versions, `profile` line and last error.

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

Allow several minutes for the first start and reserve space for local shader data (about 440 MB in this test). Version 0.4.0 uses a separate queue and removes its temporary files after the game closes.

## How the Pascal profile works

The local [Vulkan proxy](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/src/proxy.cpp) adjusts selected feature reports for the launcher and engine. The [translator](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/translate.py) processes unsupported SPIR-V modules on the same PC. [FP16 promotion](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/promote.py) widens supported arithmetic to FP32 with layout checks. [Inline ray queries](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/tools/batch.py) are approximated as misses. The separate RT pipeline remains active. This approximation can break shadows, reflections and visibility. Passing spirv-val does not guarantee correct rendering.

## Before experimenting

The [portable alpha](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/ALPHA.md) uses a separate proxy with no embedded game modules. It discovers Steam libraries and translates shaders locally on first use. It checks both executables, launcher configuration and Vulkan loader against the tested versions. Unknown files will stop setup. Back up saves before testing. The entire alpha is experimental.

For a developer build use a separate checkout with the Vulkan headers and SPIRV-Tools builds in [BUILD-RU.md](https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti/blob/main/BUILD-RU.md), Python 3.13, PyInstaller 6.16.0, pefile and MinGW x64 including strip. Place a local copy of your verified system Vulkan loader at `originals/vulkan-1_real.dll` for build-time export checks. From the repository root run `python tools/package_alpha.py`. Only the loader digest goes into the package. Run `python tests/portable.py PATH_TO_PRIVATE_RESEARCH_WORKSPACE` to check the installer on temporary copies and compare a cold and cached conversion against a reference sample.

For independent reports include GPU, driver, game build, last visible screen and exit code. Please omit personal details and game files. This project makes no priority claim and is unaffiliated with id Software, Bethesda and NVIDIA.

## Inspiration and credits

I used **GPT Astra 6.3** throughout this project, from researching Vulkan compatibility and writing the code to working through crash logs, testing and documenting the results.

Special thanks to [jase212007](https://github.com/jase212007) for [Thanos Wrapper](https://github.com/jase212007/Thanos_wrapper). Your work on *Indiana Jones and the Great Circle* on the GTX 1050 Ti helped me understand how to intercept Vulkan calls and report GPU features to the engine. I used that knowledge to build a separate Vulkan proxy and SPIR-V translator for DOOM.
