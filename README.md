[English](README.md) · [Русский](README.ru.md)

# DoomPascal · AMD Lab 8 · RX 5000 · Windows x64

Tests a possible fix for crashes before the first frame on Radeon RX 5000. The Vulkan format 91 adjustment applies to both the launcher and the game.

Experimental build. Download this Lab separately and extract it to a new folder outside the game. It runs without the main DoomPascal package. Back up your saves, close other builds and sign in to your game client if required.

## Launch

Open **DoomPascal-RX5000.exe**. Check the game path and use Browse if needed. Select a mode and click Play. Wait for file restoration before closing the launcher.

- **1**  Generic vendor ID and AMD extension filter
- **2**  Same as 1, with startup videos
- **3**  AMD extension filter only
- **4**  Serial control

Start with mode 1. If the screen stays black without progress for two minutes, close only the game. Save the report before the next run. Compare with mode 2. Remove custom intro skip flags first.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The ZIP contains system details, GPU checks and launch diagnostics. It includes a separate Lab file once the test has produced one. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from this folder. Use `.\DoomPascal-RX5000.exe --console` for the console menu.
