**English** · [Русский](README.ru.md)

# DoomPascal — DOOM: The Dark Ages

> Someone got DOOM running on a pregnancy test. I got DOOM: The Dark Ages running on a GTX 1080 Ti.

**DoomPascal 0.6.4 Beta** is an experimental Vulkan mod for NVIDIA GeForce, NVIDIA Quadro, AMD Radeon and Intel GPUs. It can run the game on some cards without hardware ray tracing.

**Reports from earlier releases.** I tested the game on the **GTX 1080 Ti**. The game is also confirmed to work on the [**GTX 1080**](https://github.com/MrKrut0y/DoomPascal/issues/1#issuecomment-8128559938), [**GTX 970**](https://github.com/MrKrut0y/DoomPascal/issues/20#issuecomment-8285398553) (CPU Preview 2, audio distortion reported), [**GTX 1060 (6 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/9#issue-7336088484), [**GTX 1650 (4 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/8#issue-7330981135), [**GTX 1660 SUPER**](https://github.com/MrKrut0y/DoomPascal/issues/27), [**GTX 1660 Ti**](https://github.com/MrKrut0y/DoomPascal/issues/34) (Fedora Linux 45), [**RTX 3070**](https://github.com/MrKrut0y/DoomPascal/issues/3#issuecomment-8132603100), [**Quadro P3200**](https://github.com/MrKrut0y/DoomPascal/issues/26), [**Radeon RX 5700**](https://github.com/MrKrut0y/DoomPascal/issues/22#issuecomment-8251648107), [**Radeon RX 5700 XT**](https://github.com/MrKrut0y/DoomPascal/issues/12#issuecomment-8262508923), [**Radeon RX 6300 OEM (2 GB)**](https://github.com/MrKrut0y/DoomPascal/issues/25), and [**Intel Iris Xe**](https://github.com/MrKrut0y/DoomPascal/issues/18#issuecomment-8218548336).

**Want to test your GPU?** [Share your results in Issues](https://github.com/MrKrut0y/DoomPascal/issues/new). Include your GPU, VRAM, driver, OS, mod version and how far you got. If you played a level, add your settings and FPS. Reports from Intel, Radeon and [Linux/Proton](#linux) users are especially welcome.

![GTX 1080 Ti gameplay at 1920×1080 with the counter showing 64 FPS](evidence/gameplay.png)

[Gameplay recording · 1080p60, 404 MB](https://github.com/MrKrut0y/DoomPascal/releases/download/v0.1.0-alpha.1/DoomPascal-1080Ti-Gameplay.mp4) · [GTX 1080 Ti in real combat · 1080p60, 1.9 GB](https://github.com/MrKrut0y/DoomPascal/releases/download/v0.6.3-beta/DoomPascal-GTX-1080-Ti-Real-Combat-1080p60.mp4) · [Public releases](https://github.com/MrKrut0y/DoomPascal/releases)

## What’s new in 0.6.4 Beta for Windows

- After you exit the game, DoomPascal undoes its temporary edits to `launcher.cfg` and keeps changes made by other mods. If it cannot verify the edits, it leaves the file and backup in place.
- F16C emulation and faster FMA emulation from CPU Preview 3 are now built in. Audio may still distort on CPUs with AVX but no AVX2.
- After a crash, **Extended diagnostics** checks the Windows event log or a BugSplat dump from the current session for the exception code and module name. When available, these appear in `system.txt` and `freeze.json`. The ZIP excludes the dump.

If an earlier version stopped while restoring `launcher.cfg`, close the game and its launcher. Open PowerShell in the new version’s folder and run `.\DoomPascal.exe --restore`. Keep the backup until recovery finishes.

The launcher checks your CPU and selected GPU. It selects **CPU fallback** and **Polaris** only when they apply to your hardware. Other systems show these options grayed out. Hover over a setting or click **?** for details, even when the setting is unavailable.

![DoomPascal 0.6.3 Beta before selecting a game folder](evidence/launcher-en.png)

## Windows · Install and play

1. Close the game and its launcher. Back up your saves.
2. Download **DoomPascal-0.6.4-beta.zip** and extract the entire archive into a new folder outside the game directory.
3. Open **DoomPascal.exe** without administrator privileges. For a Steam installation, start Steam first.
4. Check the game folder and launch method at the top of the window. Click **Browse…** to select another folder.
5. Select a mode and click **Play**. The first launch can take several minutes.
6. Keep DoomPascal open until you exit the game and the original files have been restored.

### Launch modes

- **Standard launch** automatically selects a profile for your GPU.
- **Skip intros** uses the same profile and skips the startup videos.
- **RT Off without intros** forces experimental RT Off for one launch. If DoomPascal already selected RT Off, the last two modes work the same way.

Press **1**, **2** or **3** to select a mode and **Enter** to play.

- Enable **Extended diagnostics** before launching to investigate a freeze. If the game hangs, open **Report a problem…** and save the report. After a reboot, open DoomPascal and save any recovered data before starting the game again.
- **FSR guard** is available with **RT Off without intros**. It briefly pauses FSR frame generation during transitions and enables extended diagnostics. Leave it off if you only use FSR upscaling.

**Flickering** may occur in menus and when looking at the sky on some levels. If you notice it, try setting a **75 FPS** cap in the game's NVIDIA Control Panel profile. In our GTX 1080 Ti tests, flickering disappeared at that frame rate.

### Reporting a problem

1. Click **Report a problem…** and review the launch summary.
2. For a new issue, click **Prepare report and open GitHub**. For an existing issue, click **Save report**. Both buttons create `DoomPascal-report.zip` and select it in File Explorer.
3. Review the archive. To upload it to GitHub, drag the ZIP into the issue description or comment box. Uploading starts immediately. Describe what happened and submit your issue or comment.

DoomPascal never sends the report automatically. The report text stays on your PC. Each ZIP is saved in its own folder under `%LOCALAPPDATA%\DoomPascalAlpha1\reports`. It includes a system summary (`system.txt`), GPU checks (`gpu-check.txt`), session statistics (`last-session.json`), filtered Vulkan events (`doom-vk.log`) and launcher stages (`launcher.log`). If the game exits before any of these are available, the corresponding file indicates that the data is missing.

When available, the archive also includes CPU counters (`cpu.json`) and extended freeze diagnostics (`freeze.json`).

For a black screen in RT Off, keep DoomPascal open. If the first frame is missing and a Vulkan log is available, the mod saves a startup snapshot after 30 seconds and refreshes it every 30 seconds. Prepare the ZIP before closing the game.

To check your GPU and Vulkan without launching the game, run `.\DoomPascal.exe --diagnose` in PowerShell. The report is saved to `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\gpu-check-064.txt`. If you see `preflight=blocked`, check `status`, `loader_*`, `probe_stage` and `probe_reason`. On multi-GPU systems, select the desired GPU in Windows graphics settings.

Windows now recognizes a verified x64 build of Vulkan Loader 1.3.300.0 by its SHA-256. For unknown hashes, the report shows the Windows signature status and signer when available. If verification fails, check `loader_reason`. A failure here stops the check before GPU detection. Do not replace the system DLL manually.

### Automatic profile selection

- **Pascal** (`pascal`) runs on the GTX 1080 Ti and other discrete NVIDIA GPUs with a ray tracing pipeline but no Ray Query. It keeps the main pipeline, treats inline queries as misses and promotes FP16 to FP32.
- **RT Performance** (`native_rt`) — GeForce RTX, Radeon and Intel Arc cards with Ray Query and FP16 support can run the game with ray tracing enabled. This profile simplifies some ray queries, which may affect lighting, shadows and reflections.
- **RT Off** skips Vulkan ray dispatches and acceleration structure builds and treats inline ray queries as misses. It runs automatically on compatible AMD, Intel and discrete NVIDIA GPUs without a ray tracing pipeline or Ray Query, including some RX 580, Vega and RX 5000 cards. You can also enable it on compatible GTX cards including the GTX 1080 Ti (`rt_off`), and on RTX, Radeon and Intel Arc cards with Ray Query and FP16 (`rt_off_native`). It requires Vulkan 1.3, buffer device address and swapchain support. Lighting errors, black screens and crashes are possible.

**Radeon RX 5000.** On Windows, DoomPascal automatically applies the [AMD Lab 8](https://github.com/MrKrut0y/DoomPascal/releases/tag/rx5000-amd-lab-8) fix on eligible cards. It addresses one cause of crashes before the first frame. No separate Lab 8 download is needed.

A player completed the first chapter on a [Radeon RX 5700](https://github.com/MrKrut0y/DoomPascal/issues/22#issuecomment-8251648107) with AMD Lab 8 and reported around 60 FPS at 1920×1080, medium settings and FSR Balanced. [Another RX 5700 user](https://github.com/MrKrut0y/DoomPascal/issues/28) still reports a crash at startup.

On RX 5000 cards, RT Off uses native FP16 when the driver supports `shaderFloat16` and `VK_KHR_pipeline_library`. Otherwise it falls back to FP32.

**Polaris · Experimental** applies fixes only to recognized Radeon RX 470, 480, 570 and 580 cards with compatible Vulkan features. Try disabling it if startup fails. Gameplay on these cards is still unconfirmed.

**Intel graphics** are experimental on Windows and Linux (Proton). Compatible Iris Xe and UHD GPUs without ray tracing default to RT Off. Arc GPUs with the required Vulkan features default to RT Performance. [An Intel Iris Xe user confirmed a successful launch](https://github.com/MrKrut0y/DoomPascal/issues/18#issuecomment-8218548336).

**CPU fallback · Auto** emulates selected instructions on Windows CPUs with AVX but no AVX2. The handler stays inactive on AVX2 CPUs. **Run CPU test** checks the emulation without starting the game. A 13/13 PASS does not guarantee that the game will launch or run smoothly.

**AMD integrated graphics** are supported experimentally on Windows and Linux (Proton). The launcher selects RT Performance or RT Off based on Vulkan support. Gameplay on integrated GPUs is unverified.

Compatible discrete GPUs take priority over integrated graphics. Within each group, the launcher prefers RT Performance, then Pascal, then RT Off. Windows keeps its GPU preference. Check the `profile` line in the report. RT Off uses a separate cache and session report, `last-session-064-off.json`.

### Versions and updates on Windows

**Versions & updates** has two channels. **Stable** lists regular releases and **Beta** lists test releases. Select a version and click **Open on GitHub** to download it in your browser. Extract the ZIP to a separate folder.

Both channels are enabled by default. Uncheck **Follow this channel** to opt out of either one. DoomPascal never installs updates automatically.

**Check selected channels at startup** enables background checks. **Check now** also works when automatic checks are off. You can play offline and browse the saved list. Update checks send no hardware details, subscriptions, paths or logs to GitHub.

In PowerShell, run `.\DoomPascal.exe --disable-updates` to turn off automatic checks or `.\DoomPascal.exe --enable-updates` to turn them back on.

### Game folder and direct launch on Windows

On each start, DoomPascal checks Steam libraries first, then the registered Xbox / Microsoft Store package, other installed games, Epic manifests and common game folders on local drives. If the game is missing, click **Browse…** to select its folder.

The selected folder must contain `DOOMTheDarkAges.exe` and the `base` directory. DoomPascal remembers your choice until you close the launcher.

If the selected folder matches the Steam installation, DoomPascal uses Steam just as it does during automatic detection. For Xbox / Microsoft Store, it asks Windows to launch the registered game. For other folders, it launches the EXE directly without calling Steam or editing `launcher.cfg`. The game may still require its own client or sign-in. For unknown builds, check the path and SHA-256 before confirming. Only proceed if you trust the installation. Compatibility with other editions is unverified.

### Xbox Game Pass and Microsoft Store on Windows (experimental)

Sign in to the Xbox app and open DoomPascal. Check for **Xbox / Microsoft Store** at the top of the window. If necessary, click **Browse…**, select the Xbox installation’s `Content` folder, then click **Play**.

Windows can register DOOM on one drive and store the game on another. If the registered path contains no game files, DoomPascal checks `XboxGames` on local drives and matches `MicrosoftGame.config` to the registered package. For a custom library, select the game's `Content` folder with **Browse…**. To check automatic detection without starting the game, run `.\DoomPascal.exe --xbox --check`.

DoomPascal checks the package registered to your Windows account without reading the protected EXE. Windows handles the launch. The game may ignore startup options. The mod still needs to place two temporary Vulkan files in the game folder. If access is denied, leave Windows permissions unchanged and share the error message in Issues. Gameplay on this edition is unconfirmed.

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
| `.\DoomPascal.exe --cpu-test` | Test CPU emulation without launching the game. |
| `.\DoomPascal.exe --diagnostics` | Launch with extended diagnostics. |
| `.\DoomPascal.exe --rt-off --fsr-guard` | Enable the FSR frame generation guard in RT Off. |
| `.\DoomPascal.exe --check` | Verify game files and the Vulkan loader without launching the game. |
| `.\DoomPascal.exe --restore` | Restore files after an interruption. Close DOOM and its launcher first. |

If a check fails, compare your game and driver versions with the test system below. The launcher preserves unrecognized files. To uninstall, confirm that recovery has finished, then delete the extracted folder. You can also remove `%LOCALAPPDATA%\DoomPascalAlpha1`, which holds local shader data and recovery backups.

## Linux

This archive keeps the 0.6.2 Linux build. The new beta features are available on Windows.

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
