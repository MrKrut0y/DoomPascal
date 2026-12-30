# DoomPascal · AMD Lab 7 for Radeon RX 5000

Windows x64 diagnostics for startup crashes and black screens on RX 5500 XT, RX 5700 and RX 5700 XT. A fix has yet to be confirmed. The game has yet to reach the menu on these cards in our tests. The public build checks for a compatible RX 5000 GPU.

## How to test

1. Close DOOM and other copies of DoomPascal. Back up your saves. Extract the entire ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if needed. Remove any extra `+com_skipIntroVideo 1` you added for earlier tests. This lets option 2 run with startup videos.
3. Open `DoomPascal-RX5000.exe`. Check the detected game folder. Press **5** to select the directory containing `DOOMTheDarkAges.exe` and `base` if necessary. Only confirm a game executable you trust.
4. Press **1** or **Enter**. Stop at the main menu if it appears and exit normally. Keep the console open until it restores the original files.
5. If the game crashes or stays black, keep the JSON and try **2** with the same settings. Two reports are enough. Initial shader processing can take several minutes. If the screen stays black and the counter stops changing for two minutes, close just the game and wait for restoration.

## Modes

Only the game sees these changes. The launcher, GPU check and driver retain the real adapter identity. All modes use RT Off and native FP16. Options 1, 3 and 4 skip startup videos.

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

Attach the new `RX5000-Lab7-*.json` next to the EXE to your GitHub issue. Include the GPU, driver and what appeared on screen. If you had to stop the game, please mention that. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check fails, look there for `gpu-check-rx5000-lab7.txt`.

Lab 7 tracks 225 Vulkan commands. In `first_frame`, `device_idle_windows` shows up to 32 subsequent calls on the same thread for each of its last eight completed `vkDeviceWaitIdle` calls. If a thread tries to execute code at address zero after such a wait, `fault_after_idle` reports the time since the wait returned.

The `first_frame` section preserves the last 64 tracked Vulkan calls on the thread that tried to execute code at address zero, even if the text log filled up earlier. It also records milestones before the first frame and function availability before and after the mod’s changes. The report includes the game executable’s SHA-256 when available. Only the JSON is needed. Please leave game files out of your report.

The report shows which changes reached the game and the last tracked Vulkan calls on the thread that encountered an access violation. For a possible call to address zero, the mod checks one return address on that thread's stack. If it belongs to a recognized module, the report includes the module label and relative offset. This is a diagnostic clue. No stack contents or absolute addresses are included in the JSON. Review it before sharing. Nothing is uploaded automatically.

If the console closed early, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
