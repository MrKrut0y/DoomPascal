**English** · [Русский](README.ru.md)

# DoomPascal — DOOM: The Dark Ages

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti.

**DoomPascal 0.6.1** is an experimental Vulkan mod for NVIDIA GeForce, NVIDIA Quadro, AMD Radeon and Intel GPUs. It can run the game on some cards without hardware ray tracing.

I tested the game on the **GTX 1080 Ti**. The game is also confirmed to work on the [**GTX 1080**](https://github.com/MrKrut0y/DoomPascal/issues/1#issuecomment-8128559938), [**GTX 1060 (6 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/9#issue-7336088484), [**GTX 1650 (4 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/8#issue-7330981135), [**GTX 1660 SUPER**](https://github.com/MrKrut0y/DoomPascal/issues/27), [**RTX 3070**](https://github.com/MrKrut0y/DoomPascal/issues/3#issuecomment-8132603100), [**Quadro P3200**](https://github.com/MrKrut0y/DoomPascal/issues/26), [**Radeon RX 6300 OEM (2 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/25), and [**Intel Iris Xe**](https://github.com/MrKrut0y/DoomPascal/issues/18#issuecomment-8218548336).

A player has [confirmed that the game runs](https://github.com/MrKrut0y/DoomPascal/issues/8#issue-7330981135) on a GPU with **less than 8 GB of VRAM**.

**Want to test your GPU?** [Share your results in Issues](https://github.com/MrKrut0y/DoomPascal/issues/new). Include your GPU, VRAM, driver, OS, mod version and how far you got. If you played a level, add your settings and FPS. Reports from Intel, Radeon and [Linux/Proton](#linux) users are especially welcome.

![GTX 1080 Ti gameplay at 1920×1080 with the counter showing 64 FPS](evidence/gameplay.png)

[Gameplay recording · 1080p60, 404 MB](https://github.com/MrKrut0y/DoomPascal/releases/download/v0.1.0-alpha.1/DoomPascal-1080Ti-Gameplay.mp4) · [Public releases](https://github.com/MrKrut0y/DoomPascal/releases)

## Windows · GPU checks

1. The launcher automatically checks your GPU and Vulkan on every launch.
2. To run diagnostics alone, open PowerShell in the extracted folder and run `.\DoomPascal.exe --diagnose`. This works without Steam or the game. If you see `preflight=candidate`, you can try launching the game. On multi-GPU systems, select the eligible graphics adapter for the game in Windows graphics settings.
3. If you see `preflight=blocked`, check `status` for each GPU and the `loader_*` lines. If the Vulkan check fails, include `probe_stage`, `probe_reason` and any Vulkan error code in your report. Find the report at `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\gpu-check-061.txt`.
4. To report your results, attach that file and include the game build, last visible screen and exact error. If gameplay works, include resolution, settings and FPS. Reports are never sent automatically.

If RT Off crashes or hangs on a black screen on Windows, also attach `last-session-off.json` from the same folder. If no frame appears within 30 seconds and the Vulkan log is available, DoomPascal saves a startup report and refreshes it every 30 seconds. If the game hangs, copy the report before closing the game.

Windows now recognizes a verified x64 build of Vulkan Loader 1.3.300.0 by its SHA-256. For unknown hashes, the report shows the Windows signature status and signer when available. If verification fails, check `loader_reason`. A failure here stops the check before GPU detection. Do not replace the system DLL manually.

### Automatic profile selection

- **Pascal** (`pascal`) runs on the GTX 1080 Ti and other discrete NVIDIA GPUs with a ray tracing pipeline but no Ray Query. It keeps the main pipeline, treats inline queries as misses and promotes FP16 to FP32.
- **RT Performance** (`native_rt`) — GeForce RTX, Radeon and Intel Arc cards with Ray Query and FP16 support can run the game with ray tracing enabled. This profile simplifies some ray queries, which may affect lighting, shadows and reflections.
- **RT Off** skips Vulkan ray dispatches and acceleration structure builds and treats inline ray queries as misses. It runs automatically on compatible AMD, Intel and discrete NVIDIA GPUs without a ray tracing pipeline or Ray Query, including some RX 580, Vega and RX 5000 cards. You can also enable it on compatible GTX cards including the GTX 1080 Ti (`rt_off`), and on RTX, Radeon and Intel Arc cards with Ray Query and FP16 (`rt_off_native`). It requires Vulkan 1.3, buffer device address and swapchain support. Lighting errors, black screens and crashes are possible.

On Windows, RT Off uses native FP16 on Radeon RX 5000 cards when the driver supports `shaderFloat16` and `VK_KHR_pipeline_library`. Otherwise it keeps the FP32 fallback. On RX 5700 and RX 5700 XT, DoomPascal creates graphics pipelines one call at a time until the first frame. This is an experimental workaround for startup crashes and hangs.

**Intel graphics** are experimental on Windows and Linux (Proton). Compatible Iris Xe and UHD GPUs without ray tracing default to RT Off. Arc GPUs with the required Vulkan features default to RT Performance. Profile selection has been tested with simulated devices. Gameplay on Intel is unverified.

**AVX2 check** runs on Windows and Linux. If you see `avx2=no`, the launcher warns that the game may crash and lets you continue. A value of `unknown` means the check was inconclusive.

**AMD integrated graphics** are supported experimentally on Windows and Linux (Proton). The launcher selects RT Performance or RT Off based on Vulkan support. Gameplay on integrated GPUs is unverified.

Compatible discrete GPUs take priority over integrated graphics. Within each group, the launcher prefers RT Performance, then Pascal, then RT Off. Windows keeps its GPU preference. Check the `profile` line in the report. RT Off uses a separate cache and session report, `last-session-off.json`.

## Windows · Install and play

1. Install DOOM: The Dark Ages. Close the game and its launcher. Back up your saves.
2. Use **DoomPascal-0.6.1.zip**.
3. Extract the entire archive into a new folder outside the game directory. No manual DLL copying is required.
4. Open **DoomPascal.exe** without administrator privileges. Check the folder and launch method above the menu. For a Steam launch, start Steam first. Choose a mode and press Enter.
5. Leave the console open while playing. The first launch can take several minutes.
6. Exit the game normally. Wait for the console to confirm that the original files were restored. Open **DoomPascal.exe** each time.

### Launch modes

| Key | Action |
|---|---|
| 1 or Enter | Standard launch |
| 2 | Skip startup videos |
| 3 | RT Off without startup videos |
| 4 | Choose the game folder |
| 0 | Exit |

Options **1** and **2** select the GPU profile automatically. Option **3** enables experimental RT Off for one launch and skips the startup videos. If your GPU already uses RT Off automatically, **2** and **3** launch the game the same way.

**Flickering** may occur in menus and when looking at the sky on some levels. If you notice it, try setting a **75 FPS** cap in the game's NVIDIA Control Panel profile. In our GTX 1080 Ti tests, flickering disappeared at that frame rate.

### Update checks on Windows

Each time you open the Windows launcher, DoomPascal checks [GitHub releases](https://github.com/MrKrut0y/DoomPascal/releases) in the background, including pre-releases. If an update is available, press **U**, then **Enter**, to open the release page in your browser. DoomPascal never downloads or installs updates automatically.

You can start the game immediately, even if you’re offline or GitHub is unavailable. DoomPascal sends no GPU details, file paths or logs.

To turn off update checks, run `.\DoomPascal.exe --disable-updates` in PowerShell from the mod folder. To turn them back on, run `.\DoomPascal.exe --enable-updates`. The setting persists across launches.

### Game folder and direct launch on Windows

On each start, DoomPascal checks Steam libraries first, then the registered Xbox / Microsoft Store package, other installed games, Epic manifests and common game folders on local drives. If it finds no game, a folder picker opens.

To choose a copy manually, press **4** and select the folder containing `DOOMTheDarkAges.exe` and `base`. Choose **1**, **2** or **3** to play. Your choice applies to this launch only.

If the selected folder matches the Steam installation, DoomPascal uses Steam just as it does during automatic detection. For Xbox / Microsoft Store, it asks Windows to launch the registered game. For other folders, it launches the EXE directly without calling Steam or editing `launcher.cfg`. The game may still require its own client or sign-in. For unknown builds, check the path and SHA-256 before confirming. Only proceed if you trust the installation. Compatibility with other editions is unverified.

### Xbox Game Pass and Microsoft Store on Windows (experimental)

Install the PC game locally and sign in to the Xbox app. Open DoomPascal and look for **Xbox / Microsoft Store** above the menu. If Steam was selected instead, press **4** and choose the Xbox game's `Content` folder. Press **1** to start.

Windows can register DOOM on one drive and store the game on another. If the registered path contains no game files, DoomPascal checks `XboxGames` on local drives and matches `MicrosoftGame.config` to the registered package. For a custom library, select the game's `Content` folder with **4**. To check automatic detection without starting the game, run `.\DoomPascal.exe --xbox --check`.

DoomPascal checks the package registered to your Windows account without reading the protected EXE. Windows handles the launch. The game may ignore startup options. The mod still needs to place two temporary Vulkan files in the game folder. If access is denied, leave Windows permissions unchanged and share the console error in Issues. Gameplay on this edition is unconfirmed.

### Checks, recovery and removal

Open PowerShell in the folder containing `DoomPascal.exe`.

| Command | Purpose |
|---|---|
| `.\DoomPascal.exe --game-dir "D:\Games\DOOM The Dark Ages"` | Choose the folder for one launch. Steam installations still use Steam. |
| `.\DoomPascal.exe --direct` | Launch directly outside Steam and Xbox. |
| `.\DoomPascal.exe --xbox --check` | Check the registered game and Vulkan without starting DOOM or writing to the game folder. |
| `.\DoomPascal.exe --xbox` | Launch the Xbox / Microsoft Store installation even if Steam is also installed. |
| `.\DoomPascal.exe --steam` | Search Steam libraries only and launch through Steam. |
| `.\DoomPascal.exe --no-intro` | Skip the mod menu and the game's startup videos. |
| `.\DoomPascal.exe --rt-off` | Select RT Off directly. Add `--no-intro` to skip startup videos. |
| `.\DoomPascal.exe --diagnose` | Check GPUs and the Vulkan loader. |
| `.\DoomPascal.exe --check` | Verify game files and the Vulkan loader without launching the game. |
| `.\DoomPascal.exe --restore` | Restore files after an interruption. Close DOOM and its launcher first. |

If a check fails, compare your game and driver versions with the test system below. The launcher preserves unrecognized files. To uninstall, confirm that recovery has finished, then delete the extracted folder. You can also remove `%LOCALAPPDATA%\DoomPascalAlpha1`, which holds local shader data and recovery backups.

## Linux

**Linux x86-64.** Extract the entire `DoomPascal` folder into your home directory. You need Python 3, 64-bit Vulkan and a GPU driver. Pascal and RT Off also require the `spirv-tools` package with SPIR-V 1.6 support. Back up your saves. For the Steam version, enable Proton. For a separate installation, see [Choosing a game folder on Linux](#choosing-a-game-folder-on-linux). You can leave DoomPascal.exe unused.

The launcher checks driver features and selects the first eligible profile.

| Profile | Requirements and behavior |
|---|---|
| `native_rt` · RT Performance | Run with ray tracing enabled on GeForce RTX, Radeon and Intel Arc cards that support Ray Query and FP16. |
| `pascal` | Discrete NVIDIA GPUs with a ray tracing pipeline but no Ray Query, including the GTX 1080 Ti. |
| `rt_off` | Optional on compatible GTX cards. Automatic on compatible AMD, Intel and discrete NVIDIA GPUs without a ray tracing pipeline or Ray Query. Vulkan requirements are the same as on Windows. |
| `rt_off_native` | Optional RT Off on compatible RTX, Radeon and Intel Arc GPUs with Vulkan 1.3, Ray Query and FP16. |
| `linux_radv` | Selected RX 580, Vega and RX 5000 cards on Mesa RADV can fall back to [Mesa software ray tracing](https://docs.mesa3d.org/drivers/radv.html) if RT Off is unavailable or fails preflight. |

### Launching through Steam and Proton

1. Check the driver without starting the game by running `python3 "$HOME/DoomPascal/linux/doompascal.py" --diagnose` in a terminal. Look for `profile=...`.
2. Save your previous Steam launch options. Open DOOM's Properties and enter this single line in Launch Options.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" -- %command%
```

To use RT Off without startup videos on compatible GTX, RTX, Radeon and Intel Arc cards, use this Steam launch option.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" --rt-off --no-intro -- %command%
```

The `--no-intro` flag skips startup videos. You can add it before `--` in the standard command or remove it from the RT Off command. Restore your previous options to disable the mod.

The script sets per-launch variables only. The Pascal and RT Off caches live under `$XDG_CACHE_HOME/doompascal` or `~/.cache/doompascal`. Allow time for shader translation on first launch. Steam must see the mod folder, driver and system tools. Check this especially on Flatpak. On multi-GPU systems use the same adapter in Steam and the terminal.

**Synthetic pipeline compilation was checked on virtual Mesa adapters and software Vulkan. Gameplay under Wine and Proton remains unverified.** The game launcher still checks drivers. For reports include the GPU, driver and Proton versions, `profile` line and last error.

### Choosing a game folder on Linux

For the Steam version, use the `%command%` instructions above. If you have a separate installation that runs under Wine, open a terminal and run the following command.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" --choose-folder
```

Select the folder containing `DOOMTheDarkAges.exe` and `base`. If neither Zenity nor KDialog is available, enter the path in the terminal. The selection applies to one launch.

You can also specify the path directly. This example skips the startup videos.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" --game-dir "$HOME/Games/DOOM The Dark Ages" --no-intro
```

DoomPascal uses `wine` or `wine64` by default. To use Proton outside Steam, install [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) and add `--runner umu-run`. If the game already has its own prefix, specify its folder with `--prefix "$HOME/Games/doom-prefix"`.

Add `--rt-off` for experimental RT Off or `--diagnose` to check the folder, runner and Vulkan without starting the game. Any client or sign-in requirements still apply.

### Update checks on Linux

Each time you launch the game through Steam or directly, DoomPascal checks [GitHub releases](https://github.com/MrKrut0y/DoomPascal/releases) in the background, including pre-releases. If an update is available, `notify-send` displays a desktop notification. On desktops that support notification buttons, click **Open release** to open the page in your browser via `xdg-open`. DoomPascal never downloads or installs updates automatically.

If notifications are unavailable, check from a terminal. This command prints a link when a newer release is available.

```sh
python3 "$HOME/DoomPascal/linux/doompascal.py" --check-updates
```

To turn checks off, replace `--check-updates` with `--disable-updates`. Use `--enable-updates` to turn them back on. You can play offline. The `--diagnose` command never contacts GitHub.

## What was tested

The GTX 1080 Ti delivers **around 66 FPS** at Full HD (1920×1080) on the lowest settings with the Handheld PC preset, TAA, resolution scaling off and frame generation off.

| Component | Test system |
|---|---|
| GPU | NVIDIA GeForce GTX 1080 Ti, GP102, PCI 10de:1b06 |
| CPU | AMD Ryzen 5 5600 |
| System | Windows 10 x64 build 19045, NVIDIA 582.78 |
| Game | Steam AppID 3017860, build 27066359 |
| Display setting | [1920 × 1080 fullscreen](https://github.com/MrKrut0y/DoomPascal/blob/main/evidence/settings.jpg), Handheld PC preset, TAA, resolution scaling and frame generation off during the gameplay test |
| Research live DLL SHA-256 | 67D04599387529CBC47887CA52F1B261C2F66816301A83375DA7B75744BD81ED |

The first two [Vulkan traces](https://github.com/MrKrut0y/DoomPascal/blob/main/evidence/pipeline-metrics.json), summarized with [metrics.py](https://github.com/MrKrut0y/DoomPascal/blob/main/tools/metrics.py), show the same counts in both runs. Each had 349 cached replacements, 37 live replacements, 1,085 successful shader module calls, 1,146 graphics and 424 compute pipeline calls. The deferred RT operation finished successfully. The hooks recorded no swapchain or presentation events. The screenshots establish visible output. Pipeline counts cannot measure FPS.

Allow several minutes for the first start and reserve space for local shader data (about 440 MB in this test). DoomPascal uses a separate queue and removes its temporary files after the game closes.

## How the Pascal profile works

The local [Vulkan proxy](https://github.com/MrKrut0y/DoomPascal/blob/main/src/proxy.cpp) adjusts selected feature reports for the launcher and engine. The [translator](https://github.com/MrKrut0y/DoomPascal/blob/main/tools/translate.py) processes unsupported SPIR-V modules on the same PC. [FP16 promotion](https://github.com/MrKrut0y/DoomPascal/blob/main/tools/promote.py) widens supported arithmetic to FP32 with layout checks. [Inline ray queries](https://github.com/MrKrut0y/DoomPascal/blob/main/tools/batch.py) are approximated as misses. The separate RT pipeline remains active. This approximation can break shadows, reflections and visibility. Passing spirv-val does not guarantee correct rendering.

## Before experimenting

The [portable version](ALPHA.md) translates shaders locally. On Windows, DoomPascal checks the Vulkan loader in both modes. Steam mode also verifies both executables and temporarily adjusts `launcher.cfg` for Pascal and RT Off on older NVIDIA cards.

For a developer build use a separate checkout with the Vulkan headers and SPIRV-Tools builds in [BUILD-RU.md](https://github.com/MrKrut0y/DoomPascal/blob/main/BUILD-RU.md), Python 3.13, PyInstaller 6.16.0, pefile and MinGW x64 including strip. Place a local copy of your verified system Vulkan loader at `originals/vulkan-1_real.dll` for build-time export checks. From the repository root run `python tools/package_alpha.py`. Only the loader digest goes into the package. Run `python tests/portable.py PATH_TO_PRIVATE_RESEARCH_WORKSPACE` to check the installer on temporary copies and compare a cold and cached conversion against a reference sample.

For independent reports include GPU, driver, game build, last visible screen and exit code. Please omit personal details and game files. This project makes no priority claim and is unaffiliated with id Software, Bethesda and NVIDIA.

## Inspiration and credits

I used **GPT Astra 6.3** throughout this project, from researching Vulkan compatibility and writing the code to working through crash logs, testing and documenting the results.

Special thanks to [jase212007](https://github.com/jase212007) for [Thanos Wrapper](https://github.com/jase212007/Thanos_wrapper). Your work on *Indiana Jones and the Great Circle* on the GTX 1050 Ti helped me understand how to intercept Vulkan calls and report GPU features to the engine. I used that knowledge to build a separate Vulkan proxy and SPIR-V translator for DOOM.
