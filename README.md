[English](README.md) · [Русский](README.ru.md)

# DoomPascal · AMD Polaris Lab 3 · Windows x64

An experimental build for **Radeon RX 470, 480, 570 and 580** (PCI 1002:67df or 1002:6fdf). This build targets video memory allocation failures on 4 GB cards. It keeps `VK_AMD_memory_overallocation_behavior` visible to the game when the driver supports it. All modes use RT Off and convert unsupported FP16 operations to FP32.

One RX 580 4 GB ran the game in mode 3 on a modified Lab 2 build. Lab 3 still needs testing on Polaris hardware.

## How to test

1. Extract the archive into a separate folder outside the game directory. This build works on its own. Back up your saves and close any other DoomPascal builds.
2. Open **DoomPascal-Polaris.exe**. Check the game path and use **Browse…** to select a different folder if needed.
3. Keep **mode 3** selected and click **Play**. Shaders are converted again on the first launch, which can take several minutes. Leave DoomPascal open until the game exits and the original files are restored.
4. Save the report. If the game crashes or stays on a black screen, try **mode 1** with the same settings and save a second report. Please mention whether you reached the menu and loaded a level.

## Modes

- **1** — generic vendor ID, three optional AMD extensions filtered, intros skipped.
- **2** — same settings with startup videos enabled.
- **3** — original vendor ID, AMD extension filter enabled, intros skipped.
- **4** — original vendor ID, those three extensions unfiltered, intros skipped. Graphics pipelines are created one at a time.

## Shaders and cache

- Each loop in two variants of one fragment shader is limited to 512 iterations. This may prevent a driver reset but can change the image.
- Two slow-to-compile shaders go through `spirv-opt` v2026.5.
- Graphics and compute pipelines are cached in `%LOCALAPPDATA%\DoomPascalAlpha1\polaris-lab3-cache.bin`. Incompatible driver caches are ignored. Close the game and delete this file to reset the cache.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The `Polaris-Lab3.json` file in the ZIP shows whether the game requested the AMD extension, the number of failed device memory allocations and the first and largest failed request sizes. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal-Polaris.exe --restore` in PowerShell from this folder. Use `.\DoomPascal-Polaris.exe --console` for the console menu.

## Credits

Thanks to [thokis](https://github.com/thokis) for the [patch and RX 580 4 GB results](https://github.com/MrKrut0y/DoomPascal/issues/32). Lab 3 builds on his memory, shader and pipeline cache changes.
