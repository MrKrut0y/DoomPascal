# DoomPascal · AMD Lab 1 for Radeon RX 5000

[Русский](README.ru.md)

Standalone Windows x64 test build based on 0.6.0. This investigates startup crashes and black screens on the RX 5500 XT, RX 5700, RX 5700 XT and other eligible RX 5000 cards. Gameplay on these cards is unconfirmed.

## How to test

1. Close DOOM and other DoomPascal launchers. Back up your saves. Extract the ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if applicable. Double-click `DoomPascal-RX5000.exe`. Leave the regular mod closed.
3. Check the detected path. Press **5** to select the folder containing `DOOMTheDarkAges.exe` and `base` if necessary. Registered Steam and Xbox installations use their own client. Other installations use direct launch. Confirm an unknown build only if you trust it.
4. Start with **1** or **Enter**. If the game reaches the menu, try loading a level. Note how far you get. The first shader conversion can take several minutes.
5. Wait for the game to close and the launcher to restore the files. Reopen the launcher and try the next mode with the same game settings. If the screen stays black while the shader counter is moving, let it finish. If the game is unresponsive and the counter has stopped, wait at least a minute before ending only the game. Keep the console open until the files are restored.

## Modes

All modes use RT Off and skip startup videos. The pipeline setting applies until the first successful presentation.

| Key | Shader math | Graphics pipeline creation |
| --- | --- | --- |
| 1 or Enter | Promote FP16 to FP32 | Parallel |
| 2 | Native FP16 | Parallel |
| 3 | Promote FP16 to FP32 | Serial |
| 4 | Native FP16 | Serial |

FP16 and FP32 have separate caches. Compare how far the game gets. First launch times can vary while the caches fill.

## What to share

Each run saves a separate `RX5000-Lab1-*.json` beside the EXE. The number after `Lab1-` is the selected mode. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check stops the launch, look there for `gpu-check-rx5000-lab1.txt`.

Review the files, then attach the reports to your issue. Include your GPU, driver version and the result of each mode. If a ray tracing error appears, include a screenshot of the message. Nothing is uploaded automatically.

If the console closed before restoration finished, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
