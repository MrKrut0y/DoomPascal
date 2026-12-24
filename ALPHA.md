# DOOM The Dark Ages | GTX 1080 Ti | Alpha 1

Experimental offline compatibility mod for Windows x64 and Steam build 27066359.
Target system: GTX 1080 Ti, NVIDIA 582.78. Other drivers and loaders may fail the preflight check.
The research build reached gameplay. This portable build needs separate testing.
Flickering in menus and cutscenes and a crash were reported with the research build.
No campaign completion or stable performance guarantee. Use a spare save and back up saves.

1. Extract the entire ZIP into a short writable path outside the Steam game directory.
2. Run Steam normally, close DOOM, then double-click Check.cmd. Do not run as administrator.
3. Double-click Play.cmd. Keep the window open. First launch builds a local shader cache.
4. Exit normally and wait for "Original files restored and verified".
5. After interruption close the game and run Restore.cmd from the same folder.

No Python, compiler or separate Thanos installation is required. Unknown DLLs or changed
builds are refused. Do not bypass checks. Keep the backup folder until restoration is verified.
The launcher temporarily places a proxy and a copy of your system Vulkan loader beside the
game, and adjusts launcher.cfg. System32 and game executables are never edited.
Inline ray queries are approximated as misses. Lighting and visibility can be incorrect.
An unsupported shader can cause exit 73. Cache and backups are local in
%LOCALAPPDATA%\DoomPascalAlpha1. Do not share them. Remove this folder only after successful
restore, then remove the extracted package to uninstall. No telemetry or automatic downloads.

Распакуйте ZIP целиком вне папки игры. Запустите Steam без прав администратора.
Закройте игру, выполните Check.cmd, затем Play.cmd. Не закрывайте консоль до выхода.
После прерывания закройте игру и запустите Restore.cmd. Не удаляйте резервные копии до отката.
Возможны мерцание и вылеты. Сохраните резервную копию прогресса и используйте новый слот.

Credits: jase212007 / Thanos Wrapper inspired this project. Built with Khronos SPIRV-Tools
v2025.2, SPIRV-Headers, Vulkan-Headers, Python and PyInstaller. See licenses/.
Source and issue reports: https://github.com/MrKrut0y/doom-dark-ages-gtx-1080-ti
