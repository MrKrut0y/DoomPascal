[English](README.md) · [Русский](README.ru.md)

# DoomPascal · AMD Polaris Lab 2 · Windows x64

An experimental build for **Radeon RX 470, 480, 570 and 580** (PCI 1002:67df or 1002:6fdf). We're testing whether the AMD Lab 8 fix can prevent a crash before the first frame. In-game results on Polaris are still unconfirmed.

The Vulkan format 91 fix now applies to the game engine even on a direct launch. All modes use RT Off and convert unsupported FP16 operations to FP32. Reports show the launcher and engine format checks separately.

## How to test

1. Extract the archive into a separate folder outside the game directory. This build works on its own. Back up your saves and close any other DoomPascal builds.
2. Open **DoomPascal-Polaris.exe**. Check the game path and use **Browse…** to select a different folder if needed.
3. Select **mode 1** and click **Play**. The first launch may take several minutes. Leave DoomPascal open until the game exits and the original files are restored.
4. Save the report. If the game crashes or stays on a black screen, try **mode 2**. Remove `+com_skipIntroVideo 1` from your Steam launch options for this test if you added it manually.

## Modes

- **1** — generic vendor ID, four optional AMD extensions filtered, intros skipped.
- **2** — same settings with startup videos enabled.
- **3** — original vendor ID, AMD extension filter enabled, intros skipped.
- **4** — original vendor ID, those four extensions unfiltered, intros skipped. Graphics pipelines are created one at a time.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The ZIP contains system details, GPU checks and launch diagnostics. It includes a separate Lab file once the test has produced one. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal-Polaris.exe --restore` in PowerShell from this folder. Use `.\DoomPascal-Polaris.exe --console` for the console menu.
