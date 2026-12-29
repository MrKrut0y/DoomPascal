# DoomPascal · AMD Lab 3 for Radeon RX 5000

[Русский](README.ru.md)

Standalone Windows x64 test build based on 0.6.0. This investigates startup crashes and black screens on the RX 5500 XT, RX 5700, RX 5700 XT and other eligible RX 5000 cards. Gameplay on these cards is unconfirmed.

## How to test

1. Close DOOM and other DoomPascal launchers. Back up your saves. Extract the ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if applicable. Double-click `DoomPascal-RX5000.exe`. Leave the regular mod closed.
3. Check the detected path. Press **5** to select the folder containing `DOOMTheDarkAges.exe` and `base` if necessary. Registered Steam and Xbox installations use their own client. Other installations use direct launch. Confirm an unknown build only if you trust it.
4. Start with **1** or **Enter**. Check whether the main menu appears, then exit. Keep the console open until the original files are restored after every attempt.
5. **RX 5500 XT on Steam** — if you still get the ray tracing warning, stop here and send the report. All four modes apply the same launcher fix.
6. **Crash or black screen after the launcher** — try **2**, then **3** and **4**. Stop at the menu. Some objects may disappear in mode 2.

The first shader conversion can take several minutes. If the game stops responding and the shader count stops increasing, wait at least a minute. If necessary, end only the game and let the launcher restore the original files.

## Modes

Lab 3 adjusts one Vulkan format flag for the game launcher on eligible RX 5000 cards. The engine still receives the driver's original format flags. All modes use RT Off, native FP16 and skip intros.

| Key | Startup test |
| --- | --- |
| 1 or Enter | Ask the driver to skip optimization for a wider set of graphics pipelines during startup. |
| 2 | Use a diagnostic fragment shader that discards fragments for eight shader pairs, including both winding orders. |
| 3 | Control with normal parallel pipeline creation. |
| 4 | Control with graphics pipelines created one at a time until the first frame. |

## What to share

Each run saves a separate `RX5000-Lab3-*.json` beside the EXE. The first number after `Lab3-` identifies the mode. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check stops the launch, look there for `gpu-check-rx5000-lab3.txt`.

Review the reports and attach them to your issue. Include your GPU, driver version and the result of each mode. After a failed launch the tool checks the Windows Application log for an error matching the game process. The report may include the module name, exception code and offset. Nothing is uploaded automatically.

The report records the launcher's format check, pending pipeline calls and startup timing. Before the first frame, a diagnostic observer counts access violations and records the time, thread ID and access type. The game can handle some of these exceptions. A recorded event alone does not identify the cause of a crash. Direct launches also report process lifetime from Windows.

If the console closed before restoration finished, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
