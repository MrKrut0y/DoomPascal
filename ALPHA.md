# DoomPascal 0.4.0 · Windows x64 and Linux (Steam/Proton)

[English installation guide](README.md) · [Инструкция на русском](README.ru.md)

For Linux x86-64, see [Steam and Proton](README.md#linux). Both launchers detect the GPU. Compatible RTX and Radeon cards default to RT Performance and can opt into RT Off with Vulkan 1.3. Selected Radeon cards on Linux also have a Mesa RADV fallback.

Both launch modes check your GPU automatically. Run `DoomPascal.exe --diagnose` to check GPUs before launching. Only the GTX 1080 Ti has confirmed gameplay. Other qualifying GPUs are experimental.

The portable launcher targets Steam build 27066359. It checks the game executables, launcher configuration and Vulkan loader before making changes. It uses a separate proxy with no bundled game shaders. Tested hardware and gameplay observations are documented in the guides.

Start Steam and open **DoomPascal.exe**. Press **1** or **Enter** for a normal launch, **2** to skip startup videos, or **0** to exit. When the RT mode prompt appears, press **1** or **Enter** for RT Performance, **2** for RT Off, or **0** to exit. Keep the console open until the original files are restored.

- `DoomPascal.exe --rt-off` selects RT Off for a single launch.
- `DoomPascal.exe --no-intro` starts the game without startup videos.
- `DoomPascal.exe --check` verifies compatibility without starting the game.
- `DoomPascal.exe --restore` restores the original files after an interruption. Close DOOM and its launcher first.

During play, the launcher places a proxy and a local copy of the system Vulkan loader beside the game and adjusts `launcher.cfg` for Pascal and automatic RT Off on older NVIDIA cards. It does not edit the system loader or game executables. Backups and shader data remain in `%LOCALAPPDATA%\DoomPascalAlpha1`. Keep them private and retain them until recovery is complete.

The mod is experimental. Back up saves before testing. Unsupported shaders may trigger exit code 73. No telemetry or automatic downloads.
