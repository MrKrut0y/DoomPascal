# DoomPascal 0.2.0 · Windows x64

[English installation guide](README.md) · [Инструкция на русском](README.ru.md)

The portable launcher targets Steam build 27066359. It checks the game executables, launcher configuration and Vulkan loader before making changes. It uses a separate proxy with no bundled game shaders. Tested hardware and gameplay observations are documented in the guides.

Double-click `DoomPascal.exe` with Steam running. The console reports shader processing, cache hits and errors. Keep it open until the game exits and restoration completes.

- `DoomPascal.exe --check` verifies compatibility without starting the game.
- `DoomPascal.exe --restore` restores the original files after an interruption. Close DOOM and its launcher first.

During play, the launcher places a proxy and a local copy of the system Vulkan loader beside the game and temporarily adjusts `launcher.cfg`. It does not edit the system loader or game executables. Backups and shader data remain in `%LOCALAPPDATA%\DoomPascalAlpha1`. Keep them private and retain them until recovery is complete.

The mod is experimental. Back up saves before testing. Unsupported shaders may trigger exit code 73. No telemetry or automatic downloads.
