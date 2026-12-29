# DoomPascal Freeze Lab 1

**Windows x64 • Steam build 27066359 • GeForce GTX 1080**

This diagnostic build is based on DoomPascal 0.5.8. It runs RT Off without intro videos and records 64 Vulkan entry points to help investigate random freezes. It does not fix the freeze. A simulated stall passed testing. Gameplay on the affected GTX 1080 is still unverified.

## Test

1. Back up your saves. Exit the game and the regular DoomPascal launcher. Keep Steam open.
2. Extract the ZIP to a new writable folder outside the game. Run `DoomPascal-Freeze.exe` without administrator privileges and press Enter. Leave its console open. You do not need `Freeze.cmd`.
3. Use the same settings that triggered the freeze. If the image stops, wait 20–30 seconds before switching windows if possible. Note how long you played and whether the game recovered.
4. If it stays frozen, end only `DOOMTheDarkAges.exe` in Task Manager. Wait for the launcher to restore the original files. If the game runs normally, exit it as usual.
5. Review the latest `Freeze-21-*.txt` next to the launcher. The console shows its path. The fallback location is `%LOCALAPPDATA%\DoomPascalAlpha1\evidence`. Share just that TXT and the approximate time of the freeze. No full logs, shader caches or dumps are needed.

If you closed the launcher before restoration, close the game and run `.\DoomPascal-Freeze.exe --restore` in PowerShell from the extracted folder.

## Reading the report

The launcher samples counters about once per second and saves a rolling report about every five seconds. It retains the last 75 samples and up to six snapshots of periods when the present count did not change for eight seconds. The file includes Vulkan function names, local thread IDs, elapsed times and result codes. Nothing is sent automatically.

Loading screens and minimizing the game can also pause the counter. A call that is still active in a snapshot is a clue. It does not prove the call caused the freeze.
