[English](README.md) · [Русский](README.ru.md)

# DoomPascal · Polaris Lab 1 · Windows x64

Tests startup on Radeon RX 470, 480, 570 and 580 with FP16 to FP32 conversion. Requires Vulkan 1.3, buffer device address and swapchain support.

Experimental build. Download this Lab separately and extract it to a new folder outside the game. It runs without the main DoomPascal package. Back up your saves, close other builds and sign in to your game client if required.

## Launch

Open **DoomPascal-Polaris.exe**. Check the game path and use Browse if needed. Select a mode and click Play. Wait for file restoration before closing the launcher.

- **1**  Fixed shading rate and Vulkan 1.3 sync
- **2**  Fixed shading rate only
- **3**  Vulkan 1.3 sync only
- **4**  Serial control without fixes

Start with mode 1. If the screen stays black without progress for two minutes, close only the game. Save the report before the next run.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The ZIP contains system details, GPU checks and launch diagnostics. It includes a separate Lab file once the test has produced one. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal-Polaris.exe --restore` in PowerShell from this folder. Use `.\DoomPascal-Polaris.exe --console` for the console menu.
