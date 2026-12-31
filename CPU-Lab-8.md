# DoomPascal CPU Lab 8 · Windows x64

Experimental build based on DoomPascal 0.5.8 for CPUs with AVX but no AVX2. The goal is to reduce CPU overhead during emulation and check whether gameplay and audio stutter improve.

## Testing

1. Close the game and the previous build. Back up your saves and extract the ZIP into a fresh folder outside the game.
2. In that folder, run `.\DoomPascal.exe --cpu-test` in PowerShell. Look for **nine PASS lines**. If a check fails, stop and share the output.
3. Launch `DoomPascal.exe` with the same menu option and settings as Lab 7. Keep the console open until the original files are restored.
4. Load the same save. Stand still for about 15 seconds, then play through the same area, move the camera and fire your weapon. Compare FPS and audio when idle and during movement.
5. After exiting, copy `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-8.json` before the next run. Review it and attach it to your issue along with your observations and the last PASS line.

## Changes and limitations

Lab 8 can handle two FMA3 instructions in one exception even when up to five supported SSE instructions separate them. These include loads, shuffles and multiplication. Stores and branches end the chain.

The `fma_links_across_sse` counter tracks how often the handler reached the next FMA3 across SSE in the same call. It is included in `avoided_fma_exceptions`. Compare `exceptions` and `presents` in `recent_windows` with Lab 7 in the same scene.

The report breaks down cache fills in `decode_cache.fill_results`. The last 120 intervals of roughly one second appear in `recent_windows`. A `game_cpu_cores` value of 1 means the game used one full logical processor on average during that interval. The `foreground` flag indicates whether the game had focus at the end of the interval. Unavailable readings are `null`. The `presents` counter records presentation calls. Loading screens and time spent in the background can also appear as pauses.

Only selected instructions after Vulkan initialization are supported. Crashes, incorrect results and low FPS are possible. The self-test simulates exceptions on capable CPUs. The report may include up to four unrecognized instruction samples of up to 15 bytes each. The launcher does not record audio or send the report automatically.
