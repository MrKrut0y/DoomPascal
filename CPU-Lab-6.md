# DoomPascal CPU Lab 6 · Windows x64

Experimental build based on DoomPascal 0.5.8 for CPUs with AVX but no AVX2. The goal is to reduce CPU overhead during emulation and check whether gameplay and audio stutter improve.

## Testing

1. Close the game and the previous build. Back up your saves and extract the ZIP into a fresh folder outside the game.
2. In that folder, run `.\DoomPascal.exe --cpu-test` in PowerShell. Look for **seven PASS lines**. If a check fails, stop and share the output.
3. Launch `DoomPascal.exe` with the same menu option and settings as Lab 5. Keep the console open until the original files are restored.
4. Load the same save. Stand still for about 15 seconds, then play through the same area, move the camera and fire your weapon. Compare FPS and audio when idle and during movement.
5. After exiting, copy `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-6.json` before the next run. Review it and attach it to your issue along with your observations and the last PASS line.

## Changes and limitations

Lab 6 speeds up three XMM VFMADDPS variants and groups more FMA3 and AVX2 sequences within one Windows exception. Difficult rounding cases still use the original calculation.

`avoided_avx2_exceptions` counts additional AVX2 operations handled without a separate exception. `sampled_fma_after_memory_gap` covers a sample of FMA operations only. Neither counter measures FPS.

Only selected instructions after Vulkan initialization are supported. Crashes, incorrect results and low FPS are possible. The self-test simulates exceptions on capable CPUs. The report may include up to four unrecognized instruction samples of up to 15 bytes each. The launcher does not record audio or send the report automatically.
