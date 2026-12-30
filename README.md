# DoomPascal · AMD Polaris Lab 1

Experimental Windows x64 build for **Radeon RX 470, RX 480, RX 570 and RX 580**. This tests a possible fix for a black screen or crash before the first frame. Reaching the menu on these GPUs is still unconfirmed.

## First test

1. Close the game and other DoomPascal launchers. Back up your saves. Extract the entire ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if needed. Run **`DoomPascal-Polaris.exe`**. You only need this launcher.
3. Check the game path. If needed, press **5** and select the folder containing `DOOMTheDarkAges.exe` and `base`. Only confirm a direct launch if you trust the executable.
4. Press **1** or **Enter**. The first run uses a separate shader cache and can take several minutes. If you reach the main menu, exit normally. If the screen stays black and the counter hasn't moved for two minutes, close just the game.
5. Keep the console open until it restores the original files. Send the new **`Polaris-Lab1-1-*.json`** next to the EXE in your GitHub issue, even if it worked. Tell me what you saw and whether you had to close the game yourself. One run is enough for now.

If the report isn't next to the EXE, look in `%LOCALAPPDATA%\DoomPascalAlpha1\evidence`. If the GPU check fails, send `gpu-check-polaris-lab1.txt` from that folder instead. Review files before sharing. Nothing is uploaded automatically.

## Launch options

All modes use RT Off, skip the intro and convert supported FP16 shader operations to FP32. The two workarounds are adapted from RX 5000 AMD Lab 4.

| Key | Action |
| --- | --- |
| 1 / Enter | Try both workarounds |
| 2 | Keep the normal shading rate when the variable rate command is missing |
| 3 | Use available Vulkan 1.3 synchronization commands for missing KHR names |
| 4 | Test serial graphics pipeline creation before the first frame with both workarounds off |
| 5 | Choose the game folder |
| 0 | Exit |

The GPU check uses the driver model name and AMD PCI device ID (`67df` or `6fdf`). Vulkan 1.3, buffer device address and swapchain support are required. The report records which fallback commands were called, shader conversions and startup faults. The tests used simulated Polaris devices and a separate test DLL on an integrated Radeon. The public build only accepts the listed Polaris models.

If the console closed too soon, close the game and run `.\DoomPascal-Polaris.exe --restore` in PowerShell from the extracted folder.
