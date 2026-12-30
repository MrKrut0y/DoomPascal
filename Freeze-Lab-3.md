# DoomPascal · Freeze Lab 3

Standalone Windows x64 diagnostic build based on 0.6.1. It helps investigate stalls during gameplay and chapter transitions. It does not fix freezes.

## Test a chapter transition

1. Close the game and other DoomPascal sessions. Back up saves. Extract the ZIP into a separate writable folder outside the game directory. Sign in to Steam or Xbox if applicable.
2. Open **DoomPascal-Freeze.exe**. Check the game path. Use **3** to select a different folder. Only run files you trust.
3. Press **1** or **Enter** for RT Off, as in Freeze Lab 2. Try going directly to the next chapter from the end of a level.
4. If the game freezes, keep it in the foreground for 20–30 seconds. If it stays frozen, end only the game in Task Manager. Leave the console open until it restores the original files.
5. If convenient, repeat with **2** using the same save and settings. This uses the standard automatic DoomPascal profile. Some GPUs select RT Off automatically. Both options skip intros.

Attach the **Freeze-Lab-3-*.txt** files next to the EXE to your GitHub issue. Each run creates its own report. Include your GPU, chapters, mode and what was on screen. One report is enough if repeating is difficult. Attach the file to avoid truncation.

The backup folder is %LOCALAPPDATA%\\DoomPascalAlpha1\\evidence. If the console closed early, close the game and run `.\\DoomPascal-Freeze.exe --restore` in PowerShell from the extracted folder.

## Recorded data

After the first frame, eight seconds without a new frame triggers additional diagnostics. Slow loading can also trigger a capture. The report records window state, Vulkan calls including resource cleanup, memory estimates, thread CPU time and process I/O counters. I/O can include cached operations. GPU samples may go stale during a freeze.

Where Windows permits, the monitor checks game thread wait chains. The report includes thread IDs, object types and status codes. Missing chains do not rule out a blocked thread. Object names, window titles, paths and file contents are excluded. Review reports before sharing. Nothing is uploaded automatically.
