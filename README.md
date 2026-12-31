# DoomPascal · AMD Lab 8 for Radeon RX 5000

Windows x64 test build for a crash before the first frame on Radeon RX 5000. We still need players to confirm whether the game reaches the menu on the RX 5500, RX 5700 and RX 5700 XT.

## How to test

1. Close DOOM and other copies of DoomPascal. Back up your saves. Extract the entire ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if needed. Remove any extra `+com_skipIntroVideo 1` you added for earlier tests. This lets option 2 run with startup videos.
3. Open `DoomPascal-RX5000.exe`. Check the detected game folder. Press **5** to select the directory containing `DOOMTheDarkAges.exe` and `base` if necessary. Only confirm a game executable you trust.
4. Press **1** or **Enter**. Stop at the main menu if it appears and exit normally. Keep the console open until it restores the original files.
5. If the game crashes or stays black, keep the JSON and try **2** with the same settings. Two reports are enough. Initial shader processing can take several minutes. If the screen stays black and the counter stops changing for two minutes, close just the game and wait for restoration.

## Modes

All modes use RT Off and native FP16. Lab 8 now adjusts the Vulkan format 91 response for both the launcher and the game. This tests whether the engine loads the functions handled by RT Off. Options 1, 3 and 4 skip startup videos.

| Key | Test |
| --- | --- |
| 1 / Enter | Report an unknown vendor ID and hide four optional AMD extensions |
| 2 | Same as option 1 with startup videos enabled |
| 3 | Hide only the four optional AMD extensions |
| 4 | Serial pipeline creation with the original vendor ID and extension list |
| 5 | Choose game folder |
| 0 | Exit |

Modes 1–3 retain the shading rate and synchronization workarounds from Lab 4. The filter covers GCN shader, explicit vertex parameter, shader trinary min/max and memory overallocation behavior. It leaves explicit device requests untouched. An unknown vendor ID can also cause the game to reject the adapter. If this happens, close the game, wait for restoration and try **3**.

## Report

Attach the new `RX5000-Lab8-*.json` next to the EXE to your GitHub issue. Include the GPU, driver and what appeared on screen. If you had to stop the game, please mention that. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check fails, look there for `gpu-check-rx5000-lab8.txt`.

In the report, `experiment.game_format91` shows the format response the game received. The `first_frame.as_build_sizes` counters show device lookups, resolved lookups and calls to `vkGetAccelerationStructureBuildSizesKHR` before the first frame or a fault. Review the JSON before sharing it. Nothing is uploaded automatically.

If the console closed early, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
