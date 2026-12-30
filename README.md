# DoomPascal · AMD Lab 5 for Radeon RX 5000

Experimental Windows x64 build for the startup crash or black screen on RX 5500 XT, RX 5700 and RX 5700 XT. The game has yet to reach the menu on these cards in our tests. The public build checks for a compatible RX 5000 GPU.

## Run one test first

1. Close DOOM and other copies of DoomPascal. Back up your saves. Extract the entire ZIP to a writable folder outside the game directory.
2. Sign in to Steam or Xbox if needed. Remove any extra `+com_skipIntroVideo 1` you added for earlier tests. The launcher already supplies it.
3. Open `DoomPascal-RX5000.exe`. Check the detected game folder. Press **5** to select the directory containing `DOOMTheDarkAges.exe` and `base` if necessary. Only confirm a game executable you trust.
4. Press **1** or **Enter**. Stop at the main menu if it appears and exit normally. Keep the console open until it restores the original files.
5. If the game crashes or stays black, send the JSON from this run. No need to repeat all four tests. Initial shader processing can take several minutes. If the screen stays black and the counter stops changing for two minutes, close just the game and wait for restoration.

## Modes

Lab 5 checks whether the game takes a different startup path when it sees fewer AMD-specific features. Only the game sees these changes. The launcher, GPU check and driver retain the real adapter identity. All modes use RT Off, native FP16 and intro skipping.

| Key | Test |
| --- | --- |
| 1 / Enter | Report an unknown vendor ID and hide four optional AMD extensions |
| 2 | Change only the vendor ID reported to the game |
| 3 | Hide only the four optional AMD extensions |
| 4 | Serial pipeline creation with the original vendor ID and extension list |
| 5 | Choose game folder |
| 0 | Exit |

Modes 1–3 retain the shading rate and synchronization workarounds from Lab 4. The filter covers GCN shader, explicit vertex parameter, shader trinary min/max and memory overallocation behavior. It leaves explicit device requests untouched. An unknown vendor ID can also cause the game to reject the adapter. If this happens, close the game, wait for restoration and try **3**.

## Report

Attach the new `RX5000-Lab5-*.json` next to the EXE to your GitHub issue. Include the GPU, driver and what appeared on screen. If you had to stop the game, please mention that. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. If the GPU check fails, look there for `gpu-check-rx5000-lab5.txt`.

The report shows which changes reached the game and the last tracked Vulkan calls on the thread that encountered an access violation. For a possible call to address zero, the mod checks one return address on that thread's stack. If it belongs to a recognized module, the report includes the module label and relative offset. This is a diagnostic clue. No stack contents or absolute addresses are included in the JSON. Review it before sharing. Nothing is uploaded automatically.

If the console closed early, close the game and run `.\DoomPascal-RX5000.exe --restore` in PowerShell from the extracted folder.
