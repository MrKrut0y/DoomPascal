# DoomPascal · AMD Lab 4 for Radeon RX 5000

Experimental Windows x64 build for the startup crash or black screen on RX 5500 XT, RX 5700 and RX 5700 XT. The game has yet to reach the menu on these cards in our tests. The public build checks for a compatible RX 5000 GPU.

## Run one test first

1. Close DOOM and other copies of DoomPascal. Back up your saves. Extract the entire ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if needed. Remove any extra `+com_skipIntroVideo 1` you added for earlier tests. The launcher already supplies it.
3. Open `DoomPascal-RX5000.exe`. Check the detected game folder. Press **5** to select the directory containing `DOOMTheDarkAges.exe` and `base` if necessary. Only confirm a game executable you trust.
4. Press **1** or **Enter**. Stop at the main menu if it appears and exit normally. Keep the console open until it restores the original files.
5. If the game crashes or stays black, send the JSON from this run. No need to repeat all four tests. Initial shader processing can take several minutes. If the screen stays black and the counter stops changing for two minutes, close just the game and wait for restoration.

## Modes

All modes use RT Off, native FP16, the Lab 3 launcher fix and intro skipping. The Lab 3 pipeline and fragment experiments are disabled.

| Key | Test |
| --- | --- |
| 1 / Enter | Both workarounds together |
| 2 | Fixed shading rate only |
| 3 | Vulkan 1.3 synchronization only |
| 4 | Serial pipeline creation before the first frame with both workarounds off |
| 5 | Choose game folder |
| 0 | Exit |

When a device lookup for the shading rate command fails and VRS is disabled, the fixed path keeps ordinary shading. The synchronization path can enable supported synchronization2 on a copied Vulkan 1.3 feature list. It uses core commands for missing KHR names only when the feature is enabled and the corresponding core command is available.

## Report

Attach the new `RX5000-Lab4-*.json` next to the EXE to your GitHub issue. Include the GPU, driver and what appeared on screen. If you had to stop the game, please mention that. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check fails, look there for `gpu-check-rx5000-lab4.txt`.

The report distinguishes missing commands, installed workarounds and actual calls. It records whether an execution fault targeted zero and the last tracked Vulkan calls on the affected thread. These clues alone cannot establish the cause. Review the file before sharing. Nothing is uploaded automatically.

If the console closed early, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
