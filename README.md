# DoomPascal · AMD Lab 2 for Radeon RX 5000

[Русский](README.ru.md)

Standalone Windows x64 test build based on 0.6.0. This investigates startup crashes and black screens on the RX 5500 XT, RX 5700, RX 5700 XT and other eligible RX 5000 cards. Gameplay on these cards is unconfirmed.

## How to test

1. Close DOOM and other DoomPascal launchers. Back up your saves. Extract the ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if applicable. Double-click `DoomPascal-RX5000.exe`. Leave the regular mod closed.
3. Check the detected path. Press **5** to select the folder containing `DOOMTheDarkAges.exe` and `base` if necessary. Registered Steam and Xbox installations use their own client. Other installations use direct launch. Confirm an unknown build only if you trust it.
4. Start with **1** or **Enter**. Check whether the main menu appears and exit the game. If the game crashes, wait for file restoration. Keep the console open throughout.
5. Run the launcher again and select **2**. Stop at the main menu. Some objects may disappear. Then try **3** as a control. If you get a crash or a black screen, try **4**.

The first shader conversion can take several minutes. If the game stops responding and the shader count stops increasing, wait at least a minute. If necessary, end only the game and let the launcher restore the original files.

## Modes

One shader pair appeared in unfinished pipeline calls on both the RX 5700 and RX 5700 XT. This build tests whether that pair contributes to the crash. All modes use RT Off, native FP16 and skip intros.

| Key | Experiment |
| --- | --- |
| 1 or Enter | Ask the driver to disable optimization for the selected pipeline. |
| 2 | Temporarily replace its fragment shader with one that discards every fragment. |
| 3 | Control with no changes to the selected pipeline. Pipeline creation runs in parallel as in modes 1 and 2. |
| 4 | Control with serial graphics pipeline creation until the first frame. |

## What to share

Each run saves a separate `RX5000-Lab2-*.json` beside the EXE. The first number after `Lab2-` identifies the mode. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check stops the launch, look there for `gpu-check-rx5000-lab2.txt`.

Review the reports and attach them to your issue. Include your GPU, driver version and the result of each mode. After a failed launch the tool checks the Windows Application log for an error matching the game process. The report may include the module name, exception code and offset. Nothing is uploaded automatically.

If the console closed before restoration finished, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
