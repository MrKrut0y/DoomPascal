# DoomPascal 0.6.4 Beta · Windows x64 and 0.6.2 · Linux (Wine/Proton)

[English installation guide](README.md) · [Инструкция на русском](README.ru.md)

For Linux x86-64, see [Steam and Proton](README.md#launching-through-steam-and-proton) or [choose a game folder](README.md#choosing-a-game-folder-on-linux) for direct launch with Wine or umu-run. Each game launch checks for updates in the background. See [Linux notifications and settings](README.md#update-checks-on-linux) for desktop and terminal options. Both launchers check for AVX2 and select a GPU profile. On Windows, selected instructions are emulated on CPUs with AVX but no AVX2 by default. Intel support is experimental. Compatible GTX, RTX, Radeon and Intel Arc cards can opt into RT Off with Vulkan 1.3. Selected Radeon cards on Linux also have a Mesa RADV fallback.

Run `DoomPascal.exe --diagnose` to check GPUs before launching. See the [Windows GPU reports](README.md) for results on the GTX 1650 (4 GB), GTX 1080, GTX 1080 Ti and RTX 3070. Other GPUs and Proton remain experimental.

Steam mode targets build 27066359. It checks the game executables and Vulkan loader before making changes. Only profiles that need to edit `launcher.cfg` check that file. It uses a separate proxy with no bundled game shaders. Tested hardware and gameplay observations are documented in the guides.

Open **DoomPascal.exe**. Start Steam for Steam mode. Click **Browse…** to select a game folder. A registered Steam installation still launches through Steam. Xbox Game Pass and Microsoft Store installations use Windows package activation (experimental). Check the registered game with `DoomPascal.exe --xbox --check`. Other folders use direct launch. The folder choice applies to one launch. DoomPascal searches again each time it opens. Unknown direct builds require confirmation. The game may still require its own client or sign-in. Choose a mode and click **Play**. Keep the window open until the original files are restored. Click **Report a problem…**. Choose **Prepare report and open GitHub** for a new issue or **Save report** for an existing one. Review the archive and attach it manually.

- `DoomPascal.exe --rt-off` selects RT Off for a single launch.
- `DoomPascal.exe --no-intro` starts the game without startup videos.
- `DoomPascal.exe --check` checks local files without starting the game.
- `DoomPascal.exe --restore` recovers interrupted sessions and keeps unrelated edits to `launcher.cfg`. Close DOOM and its launcher first.

During play, the launcher places a proxy and a local copy of the system Vulkan loader beside the game and, in Steam mode only, adjusts `launcher.cfg` for Pascal and RT Off on older NVIDIA cards. It does not edit the system loader or game executables. Backups and shader data remain in `%LOCALAPPDATA%\DoomPascalAlpha1`. Keep them private and retain them until recovery is complete.

The mod is experimental. Back up saves before testing. Unsupported shaders may trigger exit code 73. Each time you open the Windows launcher menu, DoomPascal checks GitHub for releases and pre-releases in the background. Press **U** and Enter when notified to open the release page. No telemetry or automatic installation. Run `DoomPascal.exe --disable-updates` to disable checks or `DoomPascal.exe --enable-updates` to re-enable them.
