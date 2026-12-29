# DoomPascal CPU Lab 4 · Windows x64

An experimental build based on 0.5.8 for processors with AVX but no AVX2. Lab 4 caches decoded instructions from the main executable. It checks the instruction bytes on reuse and reads the current registers and memory operands every time. The cache lasts for one process. The game executable stays unchanged on disk.

## Testing

1. Close DOOM and any other mod instance. Back up your saves and extract the ZIP to a separate folder outside the game.
2. Open PowerShell there and run `.\DoomPascal.exe --cpu-test`. Look for **five PASS lines** and share the last two. If a test fails, stop and share the console output.
3. Run `DoomPascal.exe`. Use the same menu option and settings as Lab 3 for comparison. For a first test, option **2** skips intros. CPU emulation starts automatically when needed.
4. Note FPS on the same screen and whether the game gets any further. If it freezes, wait about 30 seconds for the next samples. Keep the console open until the original files are restored.
5. Before the next launch, copy `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-4.json`. Review the file and attach it to your report. It is never sent automatically.

## Report

- `decode_cache` shows hit counts and lookup times. A small subset of hits goes through full address validation and decoding for comparison.
- `mean_stage_us` gives mean microseconds per sampled exception for instruction lookup, operand reads, FMA arithmetic and the remainder. Windows dispatch and resume are excluded. Thread scheduling delays can inflate these measurements.
- `top_sampled_fma_forms` lists common FMA forms in sampled calls, including adjacent operations. One exception can handle up to 16 consecutive FMA3 instructions.
- `recent_samples` contains up to 60 snapshots, usually about 10 seconds apart, including available system RAM and presentation counters. The report may include up to four unrecognized instruction samples of up to 15 bytes each.

Coverage is limited to selected AVX2, FMA3, BMI1, BMI2 and MOVBE load instructions after Vulkan setup. Older processors may execute LZCNT as BSR without an exception. Crashes, incorrect results and slowdowns are possible. The self-test uses an exception marker on hardware that supports the instruction. Actual gameplay needs separate testing.
