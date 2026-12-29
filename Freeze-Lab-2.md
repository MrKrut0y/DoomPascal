# DoomPascal Freeze Lab 2 · Windows x64

A standalone diagnostic build based on 0.6.0 for investigating long freezes in DOOM: The Dark Ages. It runs RT Off and skips intro videos. This build does not fix freezes.

## Start

1. Close the game and any other DoomPascal launchers. Extract the ZIP into a separate writable folder outside the game directory.
2. For Steam or Xbox, sign in to the game client. Run `DoomPascal-Freeze.exe` as a normal user.
3. Check the path in the console. Press **Enter** to start the detected installation or **2** to select the folder containing `DOOMTheDarkAges.exe` and `base`. Registered Steam and Xbox installations use their clients. Other installations use direct launch. Confirm an unknown build only if you trust it. The game may still require its client.
4. Play as usual. Keep the console open until the game exits and the original files are restored.

## If the game freezes

If possible, stay in the game for 20–30 seconds before switching windows. Note the approximate time and what was happening. If it remains stuck, end only the game and wait for the console to restore the files. If the console also closed, exit the game and run `.\DoomPascal-Freeze.exe --restore` in PowerShell from the extracted folder.

Look for the latest `Freeze-Lab-2-*.txt` beside the executable or in `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\`. The console prints the path. The report updates roughly every five seconds. Review it before sharing. Attach only this file and include the GPU, RAM size, time until the freeze and what was on screen. Mention any window switching, minimizing or recovery. Nothing is uploaded automatically.

## Reading the report

After the first successful frame presentation, gaps of at least eight seconds appear in `pauses`. The report tracks foreground, minimized, background or unknown window state, Vulkan errors and whether presentation resumed. Level loads may also trigger a pause.

Memory figures are in MiB. The report tracks available RAM, game working set and private memory, system commit and limit, page file usage, and device-local GPU usage and budget estimates where available. Integrated graphics may share system memory. Check `gpu_age_ms` for the age of the last GPU sample. It can go stale during a freeze. Window titles are not collected.
