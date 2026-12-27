# DoomPascal 0.4.0 · Windows x64 and Linux (Steam/Proton)

[English installation guide](README.md) · [Инструкция на русском](README.ru.md)

For Linux x86-64, see [Steam and Proton](README.md#linux). Both launchers detect the GPU. Compatible GTX, RTX and Radeon cards can opt into RT Off with Vulkan 1.3. Selected Radeon cards on Linux also have a Mesa RADV fallback.

Run `DoomPascal.exe --diagnose` to check GPUs before launching. Only the GTX 1080 Ti has confirmed gameplay. Other qualifying GPUs are experimental.

The portable launcher targets Steam build 27066359. It checks the game executables and Vulkan loader before making changes. Only profiles that need to edit `launcher.cfg` check that file. It uses a separate proxy with no bundled game shaders. Tested hardware and gameplay observations are documented in the guides.

Start Steam and open **DoomPascal.exe**. Press **1** or **Enter** for standard launch, **2** to skip startup videos, **3** for experimental RT Off without startup videos, or **0** to exit. Keep the console open until the original files are restored.

- `DoomPascal.exe --rt-off` selects RT Off for a single launch.
- `DoomPascal.exe --no-intro` starts the game without startup videos.
- `DoomPascal.exe --check` verifies compatibility without starting the game.
- `DoomPascal.exe --restore` restores the original files after an interruption. Close DOOM and its launcher first.

During play, the launcher places a proxy and a local copy of the system Vulkan loader beside the game and adjusts `launcher.cfg` for Pascal and RT Off on older NVIDIA cards. It does not edit the system loader or game executables. Backups and shader data remain in `%LOCALAPPDATA%\DoomPascalAlpha1`. Keep them private and retain them until recovery is complete.

The mod is experimental. Back up saves before testing. Unsupported shaders may trigger exit code 73. No telemetry or automatic downloads.
